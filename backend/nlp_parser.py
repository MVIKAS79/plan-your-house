"""Natural Language Processing module for extracting validated HouseRequirements."""
from __future__ import annotations

import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import CONCEPTUAL_DEFAULTS, FT_TO_M, M_TO_FT, get_logger
from .schema import (
    DirectionType,
    HouseKind,
    HouseRequirements,
    PlacementType,
    PlotSpec,
    RoomKind,
    RoomRequirement,
    StylePreferences,
    UnitType,
)

logger = get_logger("nlp_parser", "2d_generation.log")


class PromptValidationError(ValueError):
    """Raised when user input is empty, invalid, or contradictory."""

    def __init__(self, message: str, error_code: str = "INVALID_PROMPT", suggestions: Optional[List[str]] = None):
        super().__init__(message)
        self.error_code = error_code
        self.suggestions = suggestions or []


class UnsupportedRequirementError(PromptValidationError):
    """Raised when the user requests unsupported structural features (e.g. multi-storey)."""


WORD_TO_NUM = {
    "a": 1, "an": 1, "one": 1, "single": 1,
    "two": 2, "double": 2, "couple": 2,
    "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

DIRECTION_MAP = {
    "north": "north", "n": "north",
    "south": "south", "s": "south",
    "east": "east", "e": "east",
    "west": "west", "w": "west",
    "northeast": "northeast", "north-east": "northeast", "north east": "northeast", "ne": "northeast",
    "northwest": "northwest", "north-west": "northwest", "north west": "northwest", "nw": "northwest",
    "southeast": "southeast", "south-east": "southeast", "south east": "southeast", "se": "southeast",
    "southwest": "southwest", "south-west": "southwest", "south west": "southwest", "sw": "southwest",
    "center": "center", "centre": "center", "middle": "center",
}

ROOM_SYNONYMS: List[Tuple[str, RoomKind]] = [
    (r"master\s+bed\s*rooms?|primary\s+bed\s*rooms?|main\s+bed\s*rooms?|master\s+suite", "master_bedroom"),
    (r"bed\s*rooms?|beds?|guest\s*rooms?|kids?\s*rooms?", "bedroom"),
    (r"living\s+cum\s+dining|living\s*rooms?|living\s*area|drawing\s*rooms?|family\s*rooms?|lounge|great\s*room", "living_room"),
    (r"bath\s*rooms?|wash\s*rooms?|toilets?|rest\s*rooms?|baths?|wc", "bathroom"),
    (r"kitchens?|kitchenette|modular\s+kitchen", "kitchen"),
    (r"dining\s*rooms?|dining\s*area|dining\s*hall|dining", "dining_room"),
    (r"balcon(?:y|ies)|verandah?s?|sit[-\s]?out|deck|terrace|patio", "balcony"),
    (r"utilit(?:y|ies)|utility\s*area|laundry\s*(?:room|area)?|wash\s*area", "utility"),
    (r"stor(?:age|e)\s*(?:room|area)?|pantry|walk[-\s]?in\s+closet|closet", "storage"),
    (r"(?:car\s+)?parkings?|garage|carport", "parking"),
    (r"study\s*(?:room)?|home\s+office|office\s*room", "study"),
    (r"foyer|entrance\s+hall|lobby", "foyer"),
]

SOFA_COLORS = ["blue", "navy", "green", "sage", "grey", "gray", "beige", "brown", "tan", "terracotta", "red", "black", "cream", "white"]
WALL_COLORS = ["white", "off-white", "cream", "ivory", "beige", "light grey", "light gray", "grey", "gray", "warm beige", "sage"]
FLOOR_MATERIALS = ["wood", "wooden", "oak", "walnut", "hardwood", "tile", "tiles", "ceramic", "marble", "granite", "concrete"]


def _parse_num_token(tok: str) -> Optional[int]:
    tok = tok.strip().lower()
    if tok.isdigit():
        return int(tok)
    return WORD_TO_NUM.get(tok)


def _to_meters(val: float, unit: UnitType) -> float:
    return val * FT_TO_M if unit == "feet" else val


def _normalize_unit(u: Optional[str], default: UnitType = "feet") -> UnitType:
    if not u:
        return default
    u = u.lower().strip()
    if u in ("m", "meter", "meters", "metre", "metres"):
        return "meters"
    return "feet"


def _detect_ollama_models(base_url: str) -> List[str]:
    try:
        clean_url = base_url.replace("://localhost", "://127.0.0.1").rstrip("/")
        r = requests.get(f"{clean_url}/api/tags", timeout=0.25)
        if r.ok:
            models = r.json().get("models") or []
            return [m.get("name") for m in models if isinstance(m, dict) and m.get("name")]
    except Exception:
        pass
    return []


def check_ai_provider_status() -> Dict[str, Any]:
    """Inspect configured AI provider status accurately without leaking credentials."""
    pref = (os.getenv("AI_PROVIDER") or "auto").strip().lower()
    gemini_key = bool((os.getenv("GEMINI_API_KEY") or "").strip())
    openai_key = bool((os.getenv("OPENAI_API_KEY") or "").strip())
    ollama_url = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip()
    ollama_models: List[str] = []
    ollama_online = False
    try:
        clean_url = ollama_url.replace("://localhost", "://127.0.0.1").rstrip("/")
        r = requests.get(f"{clean_url}/api/tags", timeout=0.2)
        if r.ok:
            ollama_online = True
            models = r.json().get("models") or []
            ollama_models = [m.get("name") for m in models if isinstance(m, dict) and m.get("name")]
    except Exception:
        ollama_online = False

    providers = {
        "local": {"available": True, "label": "Local Rule Engine (Built-in)", "status": "ready"},
        "openai": {"available": openai_key, "label": "ChatGPT (OpenAI)", "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "env_configured": openai_key, "status": "configured" if openai_key else "needs_api_key"},
        "gemini": {"available": gemini_key, "label": "Google Gemini", "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), "env_configured": gemini_key, "status": "configured" if gemini_key else "needs_api_key"},
        "ollama": {"available": ollama_online, "label": "Ollama (Local LLM)", "model": (ollama_models[0] if ollama_models else os.getenv("OLLAMA_MODEL", "llama3.2")), "models": ollama_models, "url": ollama_url, "status": "online" if ollama_online else "offline"},
    }

    if pref == "local":
        return {"provider": "local_nlp_parser", "status": "ready", "available": True, "mode": "deterministic_local", "external_configured": False, "providers": providers}
    if (pref in ("auto", "gemini")) and gemini_key:
        return {"provider": "gemini", "model": providers["gemini"]["model"], "status": "configured", "available": True, "mode": "hybrid_llm_with_local_fallback", "external_configured": True, "providers": providers}
    if (pref in ("auto", "openai")) and openai_key:
        return {"provider": "openai", "model": providers["openai"]["model"], "status": "configured", "available": True, "mode": "hybrid_llm_with_local_fallback", "external_configured": True, "providers": providers}
    if (pref in ("auto", "ollama")) and ollama_online:
        return {"provider": "ollama", "model": providers["ollama"]["model"], "status": "online", "available": True, "mode": "hybrid_llm_with_local_fallback", "external_configured": True, "providers": providers}

    return {"provider": "local_nlp_parser", "status": "ready", "available": True, "mode": "deterministic_local_nlp", "external_configured": False, "providers": providers}


def _detect_floor_count(text: str) -> int:
    low = text.lower()
    if re.search(r"\b(duplex|two[-\s]?stor(?:ey|y)|2[-\s]?stor(?:ey|y)|double[-\s]?stor(?:ey|y)|g\s*\+\s*1|ground\s+(?:and|\+)\s+first)\b", low):
        return 2
    if re.search(r"\b(triplex|three[-\s]?stor(?:ey|y)|3[-\s]?stor(?:ey|y)|g\s*\+\s*2)\b", low):
        return 3
    m = re.search(r"\b(\d+|one|two|three|four|five)\s*(?:floors?|stor(?:ey|ies|y)|levels?)\b", low)
    if m:
        n = _parse_num_token(m.group(1))
        if n and n >= 1:
            return n
    return 1


def _detect_unsupported_features(text: str) -> List[str]:
    low = text.lower()
    unsupported = []
    checks = [
        (r"\bbasement\b|\bcellar\b", "basement level"),
        (r"\belevator\b|\blift\b", "elevator / lift shaft"),
        (r"\bswimming\s*pool\b|\bpool\b", "swimming pool"),
        (r"\bhelipad\b", "helipad"),
        (r"\bmezzanine\b|\battic\b|\bloft\b", "mezzanine / attic level"),
    ]
    for pat, label in checks:
        if re.search(pat, low):
            unsupported.append(label)
    return unsupported


def _room_display_name(kind: RoomKind, idx: int = 1, total: int = 1) -> str:
    base = {
        "living_room": "LIVING ROOM",
        "master_bedroom": "MASTER BEDROOM",
        "bedroom": f"BEDROOM {idx}" if total > 1 else "BEDROOM",
        "bathroom": f"BATHROOM {idx}" if total > 1 else "BATHROOM",
        "kitchen": "KITCHEN",
        "dining_room": "DINING",
        "balcony": f"BALCONY {idx}" if total > 1 else "BALCONY",
        "utility": "UTILITY",
        "storage": "STORAGE",
        "parking": "PARKING",
        "study": "STUDY",
        "foyer": "FOYER",
        "hallway": "HALLWAY",
    }[kind]
    return base


def _extract_unit_hint(text: str) -> UnitType:
    low = text.lower()
    has_m = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:m|meter|meters|metre|metres)\b", low))
    has_ft = bool(re.search(r"(?:\d+(?:\.\d+)?\s*(?:'|ft|feet|foot)\b|sq\.?\s*ft|sqft)", low))
    if has_m and not has_ft:
        return "meters"
    return "feet"


def parse_prompt_local(prompt: str, overrides: Optional[Dict[str, Any]] = None) -> HouseRequirements:
    """Deterministic NLP parser that converts natural language into validated HouseRequirements."""
    raw = (prompt or "").strip()
    if not raw:
        raise PromptValidationError(
            "Please enter a house description in the prompt box before generating.",
            error_code="EMPTY_PROMPT",
            suggestions=[
                "Example: Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a living room, kitchen and balcony."
            ],
        )
    if len(raw) < 6 or not re.search(r"[a-zA-Z]{2,}", raw):
        raise PromptValidationError(
            "The prompt is too short or unclear. Please describe the rooms or house type you want.",
            error_code="INVALID_PROMPT",
        )

    low = raw.lower()
    overrides = overrides or {}
    assumptions: List[str] = []
    conflicts: List[str] = []

    # 1. Floor count & unsupported checks
    floor_count = _detect_floor_count(low)
    if floor_count > 1:
        raise UnsupportedRequirementError(
            f"Your description requests {floor_count} floors/storeys, but the current 2D-to-3D pipeline supports single-storey (1 floor) house layouts only.",
            error_code="UNSUPPORTED_MULTI_STOREY",
            suggestions=[
                "Remove multi-storey/duplex keywords or specify a single-storey layout so the 2D floor plan and 3D house stay consistent."
            ],
        )

    unsupported = _detect_unsupported_features(low)

    default_unit: UnitType = _extract_unit_hint(low)
    ovr_unit = overrides.get("unit") or overrides.get("units")
    if ovr_unit in ("feet", "meters") and ovr_unit != default_unit:
        if re.search(r"\b(feet|foot|ft|meters?|metres?|m)\b", low):
            conflicts.append(f"Measurement unit overridden from prompt ('{default_unit}') to '{ovr_unit}'.")
        default_unit = ovr_unit

    # 2. Extract room-specific dimensions & remove those spans before scanning plot dims
    room_alt = "|".join(p for p, _ in ROOM_SYNONYMS)
    dim_pat = r"(?:(\d+|one|two|three|four|five)\s+)?(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?\s*(?:x|×|\*|by)\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?"

    def _identify_room_kind(chunk: str) -> Optional[RoomKind]:
        for pat, rkind in ROOM_SYNONYMS:
            if re.search(pat, chunk, re.I):
                return rkind
        return None

    room_dim_specs: Dict[RoomKind, List[Tuple[Optional[int], float, float, UnitType]]] = {}
    consumed_spans: List[Tuple[int, int]] = []

    # Pattern A: "<count>? <W>x<L> <unit>? <room>"
    pat_dim_before = re.compile(rf"{dim_pat}\s+(?:sized\s+|size\s+)?(?:{room_alt})\b", re.I)
    for m in pat_dim_before.finditer(low):
        cnt = _parse_num_token(m.group(1)) if m.group(1) else None
        w_val, l_val = float(m.group(2)), float(m.group(3))
        span_txt = m.group(0)
        u = _normalize_unit("meters" if re.search(r"\d\s*(?:m|meters?|metres?)\b", span_txt) else ("feet" if re.search(r"(?:'|ft|feet|foot)", span_txt) else default_unit), default_unit)
        rk = _identify_room_kind(span_txt)
        if rk:
            room_dim_specs.setdefault(rk, []).append((cnt, w_val, l_val, u))
            consumed_spans.append(m.span())

    # Pattern B: "<room> (of|sized|:)? <W>x<L> <unit>?"
    pat_dim_after = re.compile(rf"\b(?:{room_alt})\b(?:\s+(?:of|with|size|sized|measuring|about|around|:))?\s*\(?\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?\s*(?:x|×|\*|by)\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?\s*\)?", re.I)
    for m in pat_dim_after.finditer(low):
        # Skip if already overlapping a consumed span
        if any(not (m.end() <= s or m.start() >= e) for s, e in consumed_spans):
            continue
        w_val, l_val = float(m.group(1)), float(m.group(2))
        span_txt = m.group(0)
        u = _normalize_unit("meters" if re.search(r"\d\s*(?:m|meters?|metres?)\b", span_txt) else ("feet" if re.search(r"(?:'|ft|feet|foot)", span_txt) else default_unit), default_unit)
        rk = _identify_room_kind(span_txt)
        if rk:
            room_dim_specs.setdefault(rk, []).append((None, w_val, l_val, u))
            consumed_spans.append(m.span())

    # Build residual text without room-dimension spans for plot extraction
    chars = list(low)
    for s, e in consumed_spans:
        for idx in range(s, e):
            chars[idx] = " "
    residual = "".join(chars)

    # 3. Extract plot dimensions
    plot_w: Optional[float] = None
    plot_l: Optional[float] = None
    plot_unit: UnitType = default_unit

    plot_m = re.search(
        r"(?:plot|site|land|lot|house)?\s*(?:of|size|measuring|on\s+a)?\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?\s*(?:x|×|\*|by)\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot|m|meters?|metres?)?(?:\s*(?:plot|site|land|lot))?",
        residual,
        re.I,
    )
    if plot_m:
        plot_w = float(plot_m.group(1))
        plot_l = float(plot_m.group(2))
        stxt = plot_m.group(0)
        if re.search(r"\d\s*(?:m|meters?|metres?)\b", stxt) and not re.search(r"(?:'|ft|feet|foot)", stxt):
            plot_unit = "meters"
        elif re.search(r"(?:'|ft|feet|foot)", stxt):
            plot_unit = "feet"
    else:
        area_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft|square\s*feet|sq\.?\s*m|sqm|square\s*meters?)", residual, re.I)
        if area_m:
            area_val = float(area_m.group(1))
            if "m" in area_m.group(0).lower() and "ft" not in area_m.group(0).lower():
                plot_unit = "meters"
            else:
                plot_unit = "feet"
            plot_w = round(math.sqrt(area_val * 0.75), 1)
            plot_l = round(area_val / plot_w, 1)
            assumptions.append(f"Converted total plot area {area_val:g} sq {plot_unit} into {plot_w} × {plot_l} {plot_unit} plot.")

    # 4. House type detection
    prompt_house_type: Optional[HouseKind] = None
    bhk_m = re.search(r"\b([1-6])\s*bhk\b", low)
    if bhk_m:
        n_bhk = int(bhk_m.group(1))
        prompt_house_type = f"{min(4, max(1, n_bhk))}BHK" if n_bhk <= 4 else "custom"  # type: ignore

    # 5. Extract room counts from prompt
    num_pat = r"(?:\d+|a|an|one|single|two|double|three|four|five|six|seven|eight|nine|ten)"
    room_counts: Dict[RoomKind, int] = {}

    for pat, rk in ROOM_SYNONYMS:
        cnt_matches = re.findall(rf"\b({num_pat})\s+(?:\d+(?:\.\d+)?\s*(?:'|ft|feet|foot|m|meters?)?\s*(?:x|×|\*|by)\s*\d+(?:\.\d+)?\s*(?:'|ft|feet|foot|m|meters?)?\s+)?(?:spacious\s+|large\s+|big\s+|small\s+|compact\s+|separate\s+|attached\s+|modern\s+|open\s+)?(?:{pat})\b", low, re.I)
        for tok in cnt_matches:
            n = _parse_num_token(tok)
            if n:
                if rk in ("bedroom", "bathroom", "balcony"):
                    room_counts[rk] = max(room_counts.get(rk, 0), n)
                else:
                    room_counts[rk] = max(room_counts.get(rk, 0), n)
        if re.search(rf"\b(?:{pat})\b", low, re.I) and rk not in room_counts:
            room_counts[rk] = 1

    # Incorporate counts from explicit room_dim_specs (e.g. "two 10x12 feet bedrooms")
    for rk, specs in room_dim_specs.items():
        explicit_sum = sum(c or 1 for c, _, _, _ in specs)
        room_counts[rk] = max(room_counts.get(rk, 0), explicit_sum)

    # Reconcile BHK vs explicit bedroom count vs master_bedroom
    if prompt_house_type is None:
        total_beds = room_counts.get("master_bedroom", 0) + room_counts.get("bedroom", 0)
        if total_beds == 1:
            prompt_house_type = "1BHK"
        elif total_beds == 2:
            prompt_house_type = "2BHK"
        elif total_beds == 3:
            prompt_house_type = "3BHK"
        elif total_beds == 4:
            prompt_house_type = "4BHK"
        elif total_beds > 4:
            prompt_house_type = "custom"
        else:
            prompt_house_type = "2BHK"
            assumptions.append("No house type or bedroom count explicitly stated; assumed 2BHK conceptual defaults.")

    # Apply sidebar house_type override if explicit
    ovr_ht = overrides.get("house_type")
    house_type: HouseKind = prompt_house_type
    if ovr_ht and ovr_ht != "auto":
        if ovr_ht != prompt_house_type and bhk_m:
            conflicts.append(f"House type overridden from prompt ('{prompt_house_type}') to sidebar selection ('{ovr_ht}').")
        house_type = ovr_ht  # type: ignore
        # Update bedroom count when user explicitly changes house_type dropdown
        if ovr_ht in ("1BHK", "2BHK", "3BHK", "4BHK") and ovr_ht != prompt_house_type:
            target_beds = int(ovr_ht[0])
            if target_beds == 1:
                room_counts.pop("bedroom", None)
                room_counts["master_bedroom"] = 1
            else:
                room_counts["master_bedroom"] = 1
                room_counts["bedroom"] = target_beds - 1

    # Ensure BHK bedroom / bath / living / kitchen defaults if omitted
    bhk_target_beds = int(house_type[0]) if house_type in ("1BHK", "2BHK", "3BHK", "4BHK") else 0
    has_master_dim = "master_bedroom" in room_dim_specs
    has_bed_dim = "bedroom" in room_dim_specs
    total_parsed_beds = room_counts.get("master_bedroom", 0) + room_counts.get("bedroom", 0)

    if bhk_target_beds > 0:
        if total_parsed_beds == 0:
            if bhk_target_beds == 1:
                room_counts["master_bedroom"] = 1
            else:
                room_counts["master_bedroom"] = 1
                room_counts["bedroom"] = bhk_target_beds - 1
            assumptions.append(f"Included {bhk_target_beds} bedroom(s) matching {house_type}.")
        elif room_counts.get("master_bedroom", 0) == 0 and room_counts.get("bedroom", 0) == bhk_target_beds and not has_bed_dim:
            # Promote 1 bedroom to Master Bedroom for better architectural hierarchy
            room_counts["master_bedroom"] = 1
            if bhk_target_beds > 1:
                room_counts["bedroom"] = bhk_target_beds - 1
            else:
                room_counts.pop("bedroom", None)
        elif room_counts.get("master_bedroom", 0) == 1 and room_counts.get("bedroom", 0) == bhk_target_beds and not has_bed_dim and not has_master_dim:
            # e.g. "2BHK house with master bedroom in SW" also matched "2 bedrooms"? Check if explicit "two bedrooms" wasn't written
            if not re.search(rf"\b(?:{num_pat})\s+bed\s*rooms?\b", low):
                room_counts["bedroom"] = max(0, bhk_target_beds - 1)
                if room_counts["bedroom"] == 0:
                    room_counts.pop("bedroom", None)
        elif room_counts.get("master_bedroom", 0) == 1 and room_counts.get("bedroom", 0) == 0 and bhk_target_beds > 1:
            room_counts["bedroom"] = bhk_target_beds - 1
            assumptions.append(f"Added {bhk_target_beds - 1} standard bedroom(s) alongside Master Bedroom to satisfy {house_type}.")
        elif room_counts.get("master_bedroom", 0) == 0 and total_parsed_beds < bhk_target_beds:
            # Reconcile when prompt wrote e.g. '2BHK house with one bedroom'
            room_counts["master_bedroom"] = 1
            room_counts["bedroom"] = max(0, bhk_target_beds - 1)
            if room_counts["bedroom"] == 0:
                room_counts.pop("bedroom", None)
            conflicts.append(
                f"Prompt combined '{house_type}' with '{total_parsed_beds} bedroom(s)'; generated {bhk_target_beds} bedrooms (Master Bedroom + {bhk_target_beds - 1} Bedroom) for {house_type}. Choose House Type = 1BHK or Custom if you want only 1 bedroom."
            )

    if "living_room" not in room_counts:
        room_counts["living_room"] = 1
        assumptions.append("Included Living Room as a core residential room.")
    if "kitchen" not in room_counts:
        room_counts["kitchen"] = 1
        assumptions.append("Included Kitchen as a core residential room.")
    if "bathroom" not in room_counts:
        default_baths = 1 if house_type == "1BHK" else (2 if house_type in ("2BHK", "3BHK") else 3)
        room_counts["bathroom"] = default_baths
        assumptions.append(f"Assumed {default_baths} bathroom(s) for {house_type}.")

    # Apply plot dimension overrides or defaults
    ovr_pw = overrides.get("plot_width")
    ovr_pl = overrides.get("plot_length")
    if ovr_pw is not None and ovr_pl is not None:
        try:
            ow = float(ovr_pw)
            ol = float(ovr_pl)
            if ow > 0 and ol > 0:
                if plot_w is not None and (abs(ow - plot_w) > 0.2 or abs(ol - plot_l) > 0.2):
                    conflicts.append(
                        f"Plot size overridden from prompt ({plot_w:g}×{plot_l:g} {plot_unit}) to sidebar ({ow:g}×{ol:g} {default_unit})."
                    )
                plot_w, plot_l, plot_unit = ow, ol, default_unit
        except (TypeError, ValueError):
            pass

    if plot_w is None or plot_l is None:
        dw, dl = CONCEPTUAL_DEFAULTS["default_plot_ft"].get(house_type, (30.0, 40.0))
        if default_unit == "meters":
            plot_w = round(dw * FT_TO_M, 1)
            plot_l = round(dl * FT_TO_M, 1)
        else:
            plot_w, plot_l = dw, dl
        plot_unit = default_unit
        assumptions.append(f"No plot dimensions specified; assumed {plot_w:g} × {plot_l:g} {plot_unit} plot for {house_type}.")

    if plot_w <= 0 or plot_l <= 0:
        raise PromptValidationError("Plot width and length must be positive numbers.", error_code="INVALID_PLOT_DIMENSIONS")

    plot_w_m = _to_meters(plot_w, plot_unit)
    plot_l_m = _to_meters(plot_l, plot_unit)
    if plot_w_m < 3.5 or plot_l_m < 3.5:
        raise PromptValidationError(
            f"Plot dimensions ({plot_w:g} × {plot_l:g} {plot_unit}) are too small for a habitable single-storey house.",
            error_code="INVALID_PLOT_DIMENSIONS",
        )
    if plot_w_m > 120 or plot_l_m > 120:
        raise PromptValidationError(
            f"Plot dimensions ({plot_w:g} × {plot_l:g} {plot_unit}) exceed maximum supported conceptual single-house bounds.",
            error_code="INVALID_PLOT_DIMENSIONS",
        )

    plot_area_sqm = round(plot_w_m * plot_l_m, 2)
    plot_area_sqft = round(plot_area_sqm * (M_TO_FT ** 2), 1)
    plot_spec = PlotSpec(
        width=round(plot_w, 2),
        length=round(plot_l, 2),
        unit=plot_unit,
        width_m=round(plot_w_m, 3),
        length_m=round(plot_l_m, 3),
        area_sqft=plot_area_sqft,
        area_sqm=plot_area_sqm,
    )

    # 6. Entrance direction
    prompt_dir: Optional[DirectionType] = None
    dir_patterns = [
        r"(north|south|east|west)[-\s]+facing\s+(?:house|plot|entrance|door|entry|home)",
        r"(?:entrance|entry|main\s+door|front\s+door|front|house|plot)\s+(?:is\s+)?(?:facing|on\s+the|in\s+the|from\s+the|towards)\s+(north|south|east|west)",
        r"(?<!balcony\s)(?<!kitchen\s)(?<!bedroom\s)(?<!room\s)\b(north|south|east|west)[-\s]+facing\b",
    ]
    for dp in dir_patterns:
        dm = re.search(dp, low)
        if dm:
            prompt_dir = dm.group(1).lower()  # type: ignore
            break

    ovr_dir = overrides.get("entrance_direction")
    if ovr_dir and ovr_dir != "auto":
        if prompt_dir and ovr_dir != prompt_dir:
            conflicts.append(f"Entrance direction overridden from prompt ('{prompt_dir}') to sidebar ('{ovr_dir}').")
        entrance_dir: DirectionType = ovr_dir  # type: ignore
    elif prompt_dir:
        entrance_dir = prompt_dir
    else:
        entrance_dir = "east"
        assumptions.append("No entrance direction specified; defaulted to East-facing entrance.")

    # 7. Room placement preferences
    room_placements: Dict[RoomKind, PlacementType] = {}
    dir_word_pat = r"north[-\s]?east|north[-\s]?west|south[-\s]?east|south[-\s]?west|northeast|northwest|southeast|southwest|north|south|east|west|center|centre|near\s+(?:the\s+)?entrance"
    placement_text = low
    for pat, rk in ROOM_SYNONYMS:
        pm = re.search(rf"(?:{pat})\s+(?:in\s+the\s+|on\s+the\s+|at\s+the\s+|facing\s+|towards\s+|placed\s+in\s+|located\s+in\s+)?({dir_word_pat})", placement_text, re.I)
        if pm:
            raw_p = re.sub(r"\s+", " ", pm.group(1).lower().strip())
            if "entrance" in raw_p:
                room_placements[rk] = "near_entrance"
            elif raw_p in DIRECTION_MAP:
                room_placements[rk] = DIRECTION_MAP[raw_p]  # type: ignore
            # Mask matched span so broader synonyms (e.g. 'bedroom' inside 'master bedroom') don't steal it
            s_i, e_i = pm.span()
            placement_text = placement_text[:s_i] + (" " * (e_i - s_i)) + placement_text[e_i:]

    # 8. Build RoomRequirement list preserving explicit dimensions
    ordered_kinds: List[RoomKind] = [
        "living_room", "dining_room", "kitchen", "master_bedroom", "bedroom",
        "bathroom", "balcony", "utility", "storage", "study", "foyer", "parking",
    ]
    rooms: List[RoomRequirement] = []
    for rk in ordered_kinds:
        cnt = room_counts.get(rk, 0)
        if cnt <= 0:
            continue
        specs = room_dim_specs.get(rk, [])
        if specs:
            # Expand individual specifications if different sizes or explicit counts
            assigned = 0
            for c_spec, rw, rl, ru in specs:
                n_rep = c_spec or 1
                rw_m = round(_to_meters(rw, ru), 3)
                rl_m = round(_to_meters(rl, ru), 3)
                rooms.append(
                    RoomRequirement(
                        type=rk,
                        label=_room_display_name(rk, assigned + 1, cnt),
                        count=n_rep,
                        preferred_width=rw,
                        preferred_length=rl,
                        preferred_unit=ru,
                        preferred_width_m=rw_m,
                        preferred_length_m=rl_m,
                        dimensions_explicit=True,
                        placement=room_placements.get(rk),
                    )
                )
                assigned += n_rep
            if assigned < cnt:
                rooms.append(
                    RoomRequirement(
                        type=rk,
                        label=_room_display_name(rk, assigned + 1, cnt),
                        count=cnt - assigned,
                        placement=room_placements.get(rk),
                    )
                )
        else:
            rooms.append(
                RoomRequirement(
                    type=rk,
                    label=_room_display_name(rk, 1, cnt),
                    count=cnt,
                    placement=room_placements.get(rk),
                )
            )

    # 9. Style & visual preferences
    style = StylePreferences()
    for wc in WALL_COLORS:
        if re.search(rf"\b{re.escape(wc)}\s+walls?\b", low):
            style.wall_color = wc.replace("gray", "grey").replace(" ", "_")
            break
    for fm in FLOOR_MATERIALS:
        if re.search(rf"\b{re.escape(fm)}\s+(?:floor(?:ing)?|floors)\b", low):
            style.floor_material = "wood" if fm in ("wooden", "hardwood") else ("tile" if fm in ("tiles", "ceramic") else fm)
            break
    for sc in SOFA_COLORS:
        if re.search(rf"\b{re.escape(sc)}\s+(?:sofa|couch|sectional)\b", low):
            style.sofa_color = sc.replace("gray", "grey")
            break
    for cc in ["grey", "gray", "white", "wood", "black", "beige"]:
        if re.search(rf"\b{re.escape(cc)}\s+(?:kitchen\s+)?cabinets?\b", low):
            style.cabinet_color = cc.replace("gray", "grey")
            break
    for ist in ["modern", "minimalist", "contemporary", "traditional", "scandinavian"]:
        if re.search(rf"\b{ist}\b", low):
            style.interior = ist
            break

    # Apply sidebar style overrides
    if overrides.get("floorplan_style") in ("architectural_bw", "architectural_warm", "blueprint", "color_coded"):
        style.floorplan = overrides["floorplan_style"]
        if style.floorplan == "color_coded":
            style.color_mode = "color_coded"
    if overrides.get("color_mode") in ("neutral", "color_coded"):
        style.color_mode = overrides["color_mode"]
    if "show_furniture" in overrides and isinstance(overrides["show_furniture"], bool):
        style.show_furniture = overrides["show_furniture"]
    if overrides.get("wall_color") and overrides["wall_color"] != "auto":
        style.wall_color = str(overrides["wall_color"])
    if overrides.get("floor_material") and overrides["floor_material"] != "auto":
        style.floor_material = str(overrides["floor_material"])
    ovr_int = overrides.get("interior_style") or overrides.get("interior")
    if ovr_int and ovr_int != "auto":
        style.interior = str(ovr_int)
    if overrides.get("sofa_color") and overrides["sofa_color"] != "auto":
        style.sofa_color = str(overrides["sofa_color"])
    if overrides.get("cabinet_color") and overrides["cabinet_color"] != "auto":
        style.cabinet_color = str(overrides["cabinet_color"])

    return HouseRequirements(
        prompt=raw,
        house_type=house_type,
        floor_count=floor_count,
        plot=plot_spec,
        entrance_direction=entrance_dir,
        rooms=rooms,
        style=style,
        assumptions=assumptions,
        conflicts=conflicts,
        unsupported_features=unsupported,
        provider_used="local_nlp_parser",
    )


def _call_external_llm(
    prompt: str,
    provider_pref: Optional[str] = None,
    model_override: Optional[str] = None,
    api_key_override: Optional[str] = None,
    ollama_url_override: Optional[str] = None,
) -> Tuple[str, str]:
    """Call selected LLM extractor (Gemini, OpenAI ChatGPT, or Ollama) cleanly without logging secrets."""
    pref = (provider_pref or os.getenv("AI_PROVIDER") or "auto").strip().lower()
    gemini_key = (api_key_override if pref == "gemini" and api_key_override else os.getenv("GEMINI_API_KEY") or "").strip()
    openai_key = (api_key_override if pref == "openai" and api_key_override else os.getenv("OPENAI_API_KEY") or "").strip()
    ollama_url = (ollama_url_override or os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434").strip()

    system_instruction = (
        "You are an expert residential architect & NLP parser. "
        "Extract structured single-storey house requirements from the user prompt as strict JSON with keys: "
        "house_type ('1BHK'|'2BHK'|'3BHK'|'4BHK'|'custom'), "
        "floor_count (integer, default 1), "
        "plot ({width: number, length: number, unit: 'feet'|'meters'}), "
        "entrance_direction ('north'|'south'|'east'|'west'), "
        "rooms (list of {type: 'living_room'|'master_bedroom'|'bedroom'|'bathroom'|'kitchen'|'dining_room'|'balcony'|'utility'|'storage'|'parking'|'study'|'foyer', count: int, preferred_width?: number, preferred_length?: number, unit?: 'feet'|'meters', placement?: 'north'|'south'|'east'|'west'|'northeast'|'northwest'|'southeast'|'southwest'|'center'|'near_entrance'}), "
        "style ({interior, wall_color, floor_material, sofa_color, cabinet_color}). "
        "Return strict JSON only with no markdown fences."
    )

    if (pref in ("auto", "gemini")) and gemini_key:
        model = (model_override or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")).strip()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        resp = requests.post(
            url,
            params={"key": gemini_key},
            json={
                "contents": [{"parts": [{"text": f"{system_instruction}\n\nUser Prompt: {prompt}"}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        txt = data["candidates"][0]["content"]["parts"][0]["text"]
        return txt, f"gemini:{model}"

    if (pref in ("auto", "openai")) and openai_key:
        model = (model_override or os.getenv("OPENAI_MODEL", "gpt-4o-mini")).strip()
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [{"role": "system", "content": system_instruction}, {"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
            },
            timeout=20,
        )
        resp.raise_for_status()
        txt = resp.json()["choices"][0]["message"]["content"]
        return txt, f"openai:{model}"

    if (pref in ("auto", "ollama")) and ollama_url:
        model = (model_override or os.getenv("OLLAMA_MODEL", "llama3.2")).strip()
        resp = requests.post(
            f"{ollama_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "system", "content": system_instruction}, {"role": "user", "content": prompt}],
                "format": "json",
                "stream": False,
            },
            timeout=25,
        )
        resp.raise_for_status()
        txt = resp.json()["message"]["content"]
        return txt, f"ollama:{model}"

    if pref in ("gemini", "openai") and not (gemini_key if pref == "gemini" else openai_key):
        raise ValueError(f"missing_api_key:{pref}")
    raise RuntimeError(f"provider_unavailable:{pref}")


def _merge_llm_requirements(
    base_req: HouseRequirements,
    parsed: Dict[str, Any],
    overrides: Dict[str, Any],
) -> HouseRequirements:
    """Safely merge verified LLM JSON structure onto deterministic HouseRequirements while honoring UI overrides."""
    valid_types = {
        "living_room", "master_bedroom", "bedroom", "bathroom", "kitchen",
        "dining_room", "balcony", "utility", "storage", "parking", "study", "foyer",
    }
    valid_places = {
        "north", "south", "east", "west", "northeast", "northwest",
        "southeast", "southwest", "center", "near_entrance",
    }

    if isinstance(parsed.get("entrance_direction"), str):
        ed = parsed["entrance_direction"].lower().strip()
        if ed in ("north", "south", "east", "west") and (overrides.get("entrance_direction") in (None, "", "auto")):
            base_req.entrance_direction = ed  # type: ignore

    if isinstance(parsed.get("style"), dict):
        st = parsed["style"]
        if isinstance(st.get("sofa_color"), str) and st["sofa_color"].strip():
            base_req.style.sofa_color = base_req.style.sofa_color or st["sofa_color"].strip().lower()
        if isinstance(st.get("cabinet_color"), str) and st["cabinet_color"].strip():
            base_req.style.cabinet_color = base_req.style.cabinet_color or st["cabinet_color"].strip().lower()
        if isinstance(st.get("wall_color"), str) and st["wall_color"].strip() and (overrides.get("wall_color") in (None, "", "auto")):
            base_req.style.wall_color = st["wall_color"].strip().lower()
        if isinstance(st.get("floor_material"), str) and st["floor_material"].strip() and (overrides.get("floor_material") in (None, "", "auto")):
            base_req.style.floor_material = st["floor_material"].strip().lower()

    llm_rooms = parsed.get("rooms")
    if isinstance(llm_rooms, list) and llm_rooms:
        existing_by_type: Dict[str, RoomRequirement] = {r.type: r for r in base_req.rooms}
        for item in llm_rooms:
            if not isinstance(item, dict):
                continue
            rt = str(item.get("type") or "").strip().lower()
            if rt not in valid_types:
                continue
            pl = item.get("placement")
            if isinstance(pl, str) and pl.lower().strip() in valid_places and rt in existing_by_type:
                if existing_by_type[rt].placement is None:
                    existing_by_type[rt].placement = pl.lower().strip()  # type: ignore
            if rt not in existing_by_type and len(base_req.rooms) < 14:
                cnt = max(1, min(6, int(item.get("count") or 1)))
                rw = item.get("preferred_width")
                rl = item.get("preferred_length")
                ru = _normalize_unit(item.get("unit"), base_req.plot.unit)
                has_dim = isinstance(rw, (int, float)) and isinstance(rl, (int, float)) and rw > 0 and rl > 0
                base_req.rooms.append(
                    RoomRequirement(
                        type=rt,  # type: ignore
                        label=_room_display_name(rt, 1, cnt),  # type: ignore
                        count=cnt,
                        preferred_width=float(rw) if has_dim else None,
                        preferred_length=float(rl) if has_dim else None,
                        preferred_unit=ru if has_dim else None,
                        preferred_width_m=round(_to_meters(float(rw), ru), 3) if has_dim else None,
                        preferred_length_m=round(_to_meters(float(rl), ru), 3) if has_dim else None,
                        dimensions_explicit=bool(has_dim),
                        placement=pl.lower().strip() if isinstance(pl, str) and pl.lower().strip() in valid_places else None,  # type: ignore
                    )
                )
    return base_req


def extract_house_requirements(prompt: str, overrides: Optional[Dict[str, Any]] = None) -> HouseRequirements:
    """Extract validated HouseRequirements using selected LLM (ChatGPT/Gemini/Ollama) + deterministic validation/fallback."""
    overrides = overrides or {}
    base_req = parse_prompt_local(prompt, overrides=overrides)

    pref = (overrides.get("ai_provider") or os.getenv("AI_PROVIDER") or "auto").strip().lower()
    if pref == "local":
        base_req.provider_used = "local_nlp_parser"
        return base_req

    if pref == "auto":
        status = check_ai_provider_status()
        if not status.get("external_configured"):
            return base_req

    try:
        raw_json, provider_name = _call_external_llm(
            prompt,
            provider_pref=pref,
            model_override=overrides.get("ai_model"),
            api_key_override=overrides.get("ai_api_key"),
            ollama_url_override=overrides.get("ollama_url"),
        )
        parsed = json.loads(raw_json)
        if isinstance(parsed, dict):
            if int(parsed.get("floor_count") or 1) > 1:
                raise UnsupportedRequirementError(
                    f"Requested {parsed['floor_count']} floors; only single-storey houses are supported.",
                    error_code="UNSUPPORTED_MULTI_STOREY",
                )
            base_req = _merge_llm_requirements(base_req, parsed, overrides)
        base_req.provider_used = provider_name
        logger.info("LLM extraction succeeded using %s", provider_name)
        return base_req
    except UnsupportedRequirementError:
        raise
    except Exception as exc:
        reason = str(exc)
        if reason.startswith("missing_api_key:"):
            label = reason.split(":", 1)[1].upper()
            note = f"No {label} API key provided (paste key or configure .env); used built-in Local NLP Engine instead."
            base_req.conflicts.append(note)
            base_req.provider_used = f"local_nlp_parser ({label} key missing)"
        else:
            note = f"Requested AI provider '{pref}' unavailable ({type(exc).__name__}); fell back to Local NLP Engine."
            if pref != "auto":
                base_req.conflicts.append(note)
            base_req.provider_used = f"local_nlp_parser (fallback from {pref})"
        logger.warning("External LLM extraction skipped/fallback (%s): %s", pref, type(exc).__name__)
        return base_req
