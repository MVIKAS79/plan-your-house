"""Thread-safe Generation Job & Artifact Storage Manager."""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from .config import OUTPUTS_DIR, get_logger
from .schema import HouseLayout, HouseRequirements

logger = get_logger(__name__, "job_manager.log")

_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_LOCK = threading.Lock()


def new_generation_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    suffix = uuid.uuid4().hex[:6]
    return f"gen_{stamp}_{suffix}"


def validate_generation_id(gen_id: str) -> str:
    if not gen_id or not _ID_RE.fullmatch(gen_id):
        raise ValueError(f"Invalid generation_id format: {gen_id!r}")
    return gen_id


def generation_dir(gen_id: str) -> Path:
    safe_id = validate_generation_id(gen_id)
    d = (OUTPUTS_DIR / safe_id).resolve()
    if OUTPUTS_DIR.resolve() not in d.parents:
        raise ValueError("Path traversal detected.")
    return d


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def save_generation_2d(
    req: HouseRequirements,
    layout: HouseLayout,
    render_info: Dict[str, Any],
) -> Dict[str, Any]:
    with _LOCK:
        gdir = generation_dir(layout.generation_id)
        gdir.mkdir(parents=True, exist_ok=True)
        (gdir / "prompt.txt").write_text(req.prompt, encoding="utf-8")
        _write_json(gdir / "requirements.json", req.model_dump())
        _write_json(gdir / "layout.json", layout.model_dump())

        meta = {
            "generation_id": layout.generation_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "house_type": layout.house_type,
            "variant_index": layout.variant_index,
            "provider_used": layout.provider_used,
            "layout_algorithm": layout.layout_algorithm,
            "units": layout.units,
            "room_count": len(layout.rooms),
            "built_up_area_sqft": layout.built_up_area_sqft,
            "built_up_area_m2": layout.built_up_area_m2,
            "plot_area_sqft": layout.plot_area_sqft,
            "validation_valid": layout.validation.valid,
            "has_2d": True,
            "has_3d": False,
            "active": True,
            "render_width_px": render_info.get("width_px"),
            "render_height_px": render_info.get("height_px"),
        }
        _write_json(gdir / "metadata.json", meta)
        logger.info("Saved 2D generation %s", layout.generation_id)
        return meta


def save_generation_3d(gen_id: str, model_3d: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        gdir = generation_dir(gen_id)
        if not gdir.exists():
            raise FileNotFoundError(f"Generation {gen_id} not found.")
        _write_json(gdir / "model_3d.json", model_3d)
        meta_path = gdir / "metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"generation_id": gen_id}
        meta["has_3d"] = True
        meta["model_3d_generated_at"] = datetime.now(timezone.utc).isoformat()
        meta["consistency_verified"] = bool(model_3d.get("consistency", {}).get("verified", False))
        _write_json(meta_path, meta)
        logger.info("Saved 3D geometry for %s", gen_id)
        return meta


def load_requirements(gen_id: str) -> HouseRequirements:
    gdir = generation_dir(gen_id)
    p = gdir / "requirements.json"
    if not p.exists():
        raise FileNotFoundError(f"Requirements for {gen_id} not found.")
    return HouseRequirements.model_validate_json(p.read_text(encoding="utf-8"))


def load_layout(gen_id: str) -> HouseLayout:
    gdir = generation_dir(gen_id)
    p = gdir / "layout.json"
    if not p.exists():
        raise FileNotFoundError(f"Layout for {gen_id} not found.")
    return HouseLayout.model_validate_json(p.read_text(encoding="utf-8"))


def load_model_3d(gen_id: str) -> Optional[Dict[str, Any]]:
    gdir = generation_dir(gen_id)
    p = gdir / "model_3d.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def load_metadata(gen_id: str) -> Dict[str, Any]:
    gdir = generation_dir(gen_id)
    p = gdir / "metadata.json"
    if not p.exists():
        raise FileNotFoundError(f"Generation {gen_id} not found.")
    return json.loads(p.read_text(encoding="utf-8"))


def get_artifact_path(gen_id: str, filename: str) -> Optional[Path]:
    allowed = {"floorplan.png", "model_input.png", "minimap.png", "layout.json", "requirements.json", "model_3d.json", "metadata.json", "prompt.txt"}
    if filename not in allowed:
        return None
    gdir = generation_dir(gen_id)
    p = gdir / filename
    return p if p.exists() and p.is_file() else None


def mark_workspace_cleared(gen_id: Optional[str]) -> Dict[str, Any]:
    if not gen_id:
        return {"cleared": True, "generation_id": None}
    with _LOCK:
        try:
            gdir = generation_dir(gen_id)
        except ValueError:
            return {"cleared": True, "generation_id": gen_id}
        meta_path = gdir / "metadata.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["active"] = False
            meta["cleared_at"] = datetime.now(timezone.utc).isoformat()
            _write_json(meta_path, meta)
        logger.info("Marked workspace cleared for %s", gen_id)
        return {"cleared": True, "generation_id": gen_id}
