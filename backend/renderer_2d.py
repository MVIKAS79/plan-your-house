"""High-resolution 2D CAD / Architectural Floor Plan Renderer.

Transforms validated `HouseLayout` geometry into:
1. `floorplan.png`   — >= 2400px crisp supersampled architectural drawing with walls,
                       doors (swing arcs), windows, sliders, proportional fixtures,
                       labels, plot boundary, dimension lines, North arrow, scale bar,
                       and compact title/legend block.
2. `model_input.png` — high-contrast structural walls image compatible with CV/plan2d.js.
3. `minimap.png`     — tightly cropped top-down plan aligned 1:1 with footprint bounds
                       for the Walk Inside 3D navigation minimap.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from .config import M_TO_FT, get_logger
from .schema import FixtureSpec, HouseLayout, OpeningSpec, RoomGeometry, WallSegment

logger = get_logger(__name__, "renderer_2d.log")

FONT_CANDIDATES_BOLD = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/calibrib.ttf",
]
FONT_CANDIDATES_REG = [
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/calibri.ttf",
]
FONT_CANDIDATES_MONO = [
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/lucon.ttf",
]

PALETTES: Dict[str, Dict[str, Any]] = {
    "architectural_bw": {
        "sheet_bg": "#FFFFFF",
        "plot_bg": "#F8FAFC",
        "room_default": "#FFFFFF",
        "room_wet": "#F1F5F9",
        "room_outdoor": "#F3F4F6",
        "room_garage": "#E5E7EB",
        "room_hall": "#F8FAFC",
        "wall_ext": "#0F172A",
        "wall_int": "#1E293B",
        "door_leaf": "#334155",
        "door_arc": "#64748B",
        "entry_accent": "#B45309",
        "window_stroke": "#0F172A",
        "window_glass": "#E0F2FE",
        "slider_stroke": "#1E293B",
        "fixture_fill": "#F1F5F9",
        "fixture_stroke": "#475569",
        "fixture_accent": "#CBD5E1",
        "dim_line": "#475569",
        "plot_dash": "#64748B",
        "text_main": "#0F172A",
        "text_sub": "#475569",
        "grid": "#E2E8F0",
        "title_bg": "#F8FAFC",
        "title_border": "#CBD5E1",
    },
    "architectural_warm": {
        "sheet_bg": "#FDFBF7",
        "plot_bg": "#F7F3EB",
        "room_default": "#FFFDF9",
        "room_wet": "#EFF5F5",
        "room_outdoor": "#F2F5EC",
        "room_garage": "#ECEAE4",
        "room_hall": "#FAF7F0",
        "wall_ext": "#1C1917",
        "wall_int": "#292524",
        "door_leaf": "#78350F",
        "door_arc": "#A8A29E",
        "entry_accent": "#B45309",
        "window_stroke": "#1C1917",
        "window_glass": "#E0F2FE",
        "slider_stroke": "#44403C",
        "fixture_fill": "#F5EFE6",
        "fixture_stroke": "#57534E",
        "fixture_accent": "#D6C7B2",
        "dim_line": "#57534E",
        "plot_dash": "#78716C",
        "text_main": "#1C1917",
        "text_sub": "#57534E",
        "grid": "#EDE6DA",
        "title_bg": "#F7F3EB",
        "title_border": "#D6CEC2",
    },
    "blueprint": {
        "sheet_bg": "#0B2545",
        "plot_bg": "#102E54",
        "room_default": "#133663",
        "room_wet": "#163F73",
        "room_outdoor": "#0E2A4D",
        "room_garage": "#0D2748",
        "room_hall": "#11325C",
        "wall_ext": "#F8FAFC",
        "wall_int": "#DBEAFE",
        "door_leaf": "#93C5FD",
        "door_arc": "#60A5FA",
        "entry_accent": "#FBBF24",
        "window_stroke": "#E0F2FE",
        "window_glass": "#38BDF8",
        "slider_stroke": "#BAE6FD",
        "fixture_fill": "#19437A",
        "fixture_stroke": "#7DD3FC",
        "fixture_accent": "#2563EB",
        "dim_line": "#7DD3FC",
        "plot_dash": "#60A5FA",
        "text_main": "#F8FAFC",
        "text_sub": "#BAE6FD",
        "grid": "#1B4478",
        "title_bg": "#081C36",
        "title_border": "#3B82F6",
    },
    "color_coded": {
        "sheet_bg": "#FFFFFF",
        "plot_bg": "#F8FAFC",
        "room_default": "#FFFFFF",
        "room_wet": "#E0F7FA",
        "room_outdoor": "#ECFCCB",
        "room_garage": "#E2E8F0",
        "room_hall": "#F1F5F9",
        "wall_ext": "#0F172A",
        "wall_int": "#1E293B",
        "door_leaf": "#475569",
        "door_arc": "#64748B",
        "entry_accent": "#DC2626",
        "window_stroke": "#0284C7",
        "window_glass": "#BAE6FD",
        "slider_stroke": "#0369A1",
        "fixture_fill": "#FFFFFF",
        "fixture_stroke": "#334155",
        "fixture_accent": "#94A3B8",
        "dim_line": "#334155",
        "plot_dash": "#64748B",
        "text_main": "#0F172A",
        "text_sub": "#334155",
        "grid": "#E2E8F0",
        "title_bg": "#F8FAFC",
        "title_border": "#CBD5E1",
        "type_fills": {
            "living_room": "#FEF3C7",
            "master_bedroom": "#DBEAFE",
            "bedroom": "#E0E7FF",
            "kitchen": "#DCFCE7",
            "dining_room": "#FCE7F3",
            "bathroom": "#CFFAFE",
            "balcony": "#ECFCCB",
            "utility": "#F3E8FF",
            "storage": "#EDE9FE",
            "parking": "#E2E8F0",
            "study": "#FFEDD5",
            "foyer": "#F1F5F9",
            "hallway": "#F1F5F9",
        },
    },
}


def _load_font(candidates: List[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        p = Path(path)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), max(8, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()


def _format_dim_single(val_m: float, units: str) -> str:
    if units == "meters":
        return f"{val_m:.2f}m"
    ft = val_m * M_TO_FT
    # Show clean integer feet when within ~0.08 ft (1 inch), else 1 decimal
    if abs(ft - round(ft)) < 0.08:
        return f"{int(round(ft))}'"
    whole_ft = int(ft)
    inches = int(round((ft - whole_ft) * 12))
    if inches == 12:
        return f"{whole_ft + 1}'"
    if inches == 0:
        return f"{whole_ft}'"
    return f"{whole_ft}'{inches}\""


def _format_dim_pair(w_m: float, l_m: float, units: str) -> str:
    if units == "meters":
        return f"{w_m:.1f}m × {l_m:.1f}m"
    return f"{_format_dim_single(w_m, units)} × {_format_dim_single(l_m, units)}"


def _hex_to_rgb(hex_or_name: Optional[str], fallback: Tuple[int, int, int]) -> Tuple[int, int, int]:
    if not hex_or_name:
        return fallback
    named = {
        "blue": (59, 130, 246),
        "navy": (30, 58, 95),
        "grey": (107, 114, 128),
        "gray": (107, 114, 128),
        "beige": (214, 199, 178),
        "tan": (210, 180, 140),
        "brown": (146, 102, 68),
        "white": (241, 245, 249),
        "cream": (245, 240, 230),
        "green": (74, 140, 106),
        "yellow": (234, 179, 8),
        "red": (185, 74, 72),
        "black": (30, 41, 59),
    }
    key = hex_or_name.strip().lower()
    if key in named:
        return named[key]
    if key.startswith("#") and len(key) in (4, 7):
        h = key[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def _tint_rgb(rgb: Tuple[int, int, int], factor: float = 0.45, target: Tuple[int, int, int] = (255, 255, 255)) -> str:
    r = int(rgb[0] * factor + target[0] * (1.0 - factor))
    g = int(rgb[1] * factor + target[1] * (1.0 - factor))
    b = int(rgb[2] * factor + target[2] * (1.0 - factor))
    return f"#{r:02x}{g:02x}{b:02x}"


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    fill: str,
    width: int = 2,
    dash: float = 16.0,
    gap: float = 10.0,
) -> None:
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return
    ux, uy = dx / dist, dy / dist
    cur = 0.0
    step = dash + gap
    while cur < dist:
        seg_end = min(dist, cur + dash)
        draw.line(
            [
                (p1[0] + ux * cur, p1[1] + uy * cur),
                (p1[0] + ux * seg_end, p1[1] + uy * seg_end),
            ],
            fill=fill,
            width=width,
        )
        cur += step


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    rect_px: Tuple[float, float, float, float],
    fill: str,
    width: int = 3,
    dash: float = 20.0,
    gap: float = 12.0,
) -> None:
    x0, y0, x1, y1 = rect_px
    _draw_dashed_line(draw, (x0, y0), (x1, y0), fill, width, dash, gap)
    _draw_dashed_line(draw, (x1, y0), (x1, y1), fill, width, dash, gap)
    _draw_dashed_line(draw, (x1, y1), (x0, y1), fill, width, dash, gap)
    _draw_dashed_line(draw, (x0, y1), (x0, y0), fill, width, dash, gap)


def _room_fill_color(room: RoomGeometry, pal: Dict[str, Any]) -> str:
    if "type_fills" in pal and room.type in pal["type_fills"]:
        return pal["type_fills"][room.type]
    if room.type in ("bathroom", "utility"):
        return pal["room_wet"]
    if room.type == "balcony":
        return pal["room_outdoor"]
    if room.type == "parking":
        return pal["room_garage"]
    if room.type in ("hallway", "foyer"):
        return pal["room_hall"]
    return pal["room_default"]


def _wall_intervals_with_openings(
    wall: WallSegment,
    openings: List[OpeningSpec],
) -> List[Tuple[float, float]]:
    horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
    if horiz:
        wlo = min(wall.start[0], wall.end[0]) - wall.ext_start
        whi = max(wall.start[0], wall.end[0]) + wall.ext_end
    else:
        wlo = min(wall.start[1], wall.end[1]) - wall.ext_start
        whi = max(wall.start[1], wall.end[1]) + wall.ext_end

    cuts = sorted((op.lo, op.hi) for op in openings if op.wall == wall.id)
    if not cuts:
        return [(wlo, whi)]

    spans: List[Tuple[float, float]] = []
    cur = wlo
    for clo, chi in cuts:
        if clo > cur + 1e-4:
            spans.append((cur, min(whi, clo)))
        cur = max(cur, chi)
    if whi > cur + 1e-4:
        spans.append((cur, whi))
    return spans


def _draw_fixtures(
    draw: ImageDraw.ImageDraw,
    fixtures: List[FixtureSpec],
    to_px,
    scale: float,
    pal: Dict[str, Any],
    style_sofa_color: Optional[str],
    style_cabinet_color: Optional[str],
    font_xs,
    is_blueprint: bool,
) -> None:
    stroke = pal["fixture_stroke"]
    base_fill = pal["fixture_fill"]
    accent = pal["fixture_accent"]
    lw_thin = max(1, int(round(scale * 0.018)))
    lw_med = max(2, int(round(scale * 0.026)))

    for fx in fixtures:
        if fx.type == "circle" and fx.c and fx.r:
            cx, cy = fx.c
            p0 = to_px(cx - fx.r, cy + fx.r)
            p1 = to_px(cx + fx.r, cy - fx.r)
            if fx.detail == "plant":
                fill_c = "#BBF7D0" if not is_blueprint else "#1E4D3B"
                draw.ellipse([p0[0], p0[1], p1[0], p1[1]], fill=fill_c, outline=stroke, width=lw_thin)
                mid = to_px(cx, cy)
                for ang in range(0, 360, 60):
                    rad = math.radians(ang)
                    r_px = fx.r * scale * 0.72
                    draw.line([mid, (mid[0] + math.cos(rad) * r_px, mid[1] + math.sin(rad) * r_px)], fill=stroke, width=lw_thin)
            else:
                draw.ellipse([p0[0], p0[1], p1[0], p1[1]], fill=base_fill, outline=stroke, width=lw_med)
            continue

        if not fx.rect:
            continue
        x0, y0, x1, y1 = fx.rect
        tl = to_px(x0, y1)
        br = to_px(x1, y0)
        rx0, ry0, rx1, ry1 = tl[0], tl[1], br[0], br[1]
        if rx1 - rx0 < 4 or ry1 - ry0 < 4:
            continue

        if fx.detail == "rug":
            rug_fill = "#F3EFE8" if not is_blueprint else "#163B6B"
            _draw_dashed_rect(draw, (rx0, ry0, rx1, ry1), fill=pal["dim_line"], width=lw_thin, dash=10, gap=8)
            continue

        if fx.detail == "bed":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_med)
            # Determine pillow side using facing vector
            fx_dir, fy_dir = fx.facing
            bw_px = rx1 - rx0
            bh_px = ry1 - ry0
            if abs(fy_dir) >= abs(fx_dir):
                # Vertical bed: head is opposite to facing
                head_top = fy_dir < 0
                ph = min(bh_px * 0.24, scale * 0.38)
                py0 = ry0 + bh_px * 0.04 if head_top else ry1 - bh_px * 0.04 - ph
                pw = (bw_px - bw_px * 0.18) * 0.5
                draw.rectangle([rx0 + bw_px * 0.06, py0, rx0 + bw_px * 0.06 + pw, py0 + ph], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)
                draw.rectangle([rx1 - bw_px * 0.06 - pw, py0, rx1 - bw_px * 0.06, py0 + ph], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)
                fold_y = py0 + ph + bh_px * 0.14 if head_top else py0 - bh_px * 0.14
                draw.line([(rx0, fold_y), (rx1, fold_y)], fill=stroke, width=lw_thin)
            else:
                head_left = fx_dir > 0
                pw = min(bw_px * 0.24, scale * 0.38)
                px0 = rx0 + bw_px * 0.04 if head_left else rx1 - bw_px * 0.04 - pw
                ph = (bh_px - bh_px * 0.18) * 0.5
                draw.rectangle([px0, ry0 + bh_px * 0.06, px0 + pw, ry0 + bh_px * 0.06 + ph], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)
                draw.rectangle([px0, ry1 - bh_px * 0.06 - ph, px0 + pw, ry1 - bh_px * 0.06], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)
                fold_x = px0 + pw + bw_px * 0.14 if head_left else px0 - bw_px * 0.14
                draw.line([(fold_x, ry0), (fold_x, ry1)], fill=stroke, width=lw_thin)

        elif fx.detail == "nightstand":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_thin)
            cx_n, cy_n = (rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5
            r_l = max(3, min(rx1 - rx0, ry1 - ry0) * 0.24)
            draw.ellipse([cx_n - r_l, cy_n - r_l, cx_n + r_l, cy_n + r_l], fill=accent, outline=stroke, width=lw_thin)

        elif fx.detail == "sofa":
            s_fill = base_fill
            if style_sofa_color and not is_blueprint:
                s_fill = _tint_rgb(_hex_to_rgb(style_sofa_color, (148, 163, 184)), factor=0.35)
            draw.rectangle([rx0, ry0, rx1, ry1], fill=s_fill, outline=stroke, width=lw_med)
            # Backrest & arms
            arm_w = max(4, (rx1 - rx0) * 0.08)
            back_h = max(4, (ry1 - ry0) * 0.24)
            draw.rectangle([rx0, ry0, rx0 + arm_w, ry1], outline=stroke, width=lw_thin)
            draw.rectangle([rx1 - arm_w, ry0, rx1, ry1], outline=stroke, width=lw_thin)
            fy_dir = fx.facing[1]
            if fy_dir <= 0:
                draw.rectangle([rx0 + arm_w, ry0, rx1 - arm_w, ry0 + back_h], fill=accent, outline=stroke, width=lw_thin)
            else:
                draw.rectangle([rx0 + arm_w, ry1 - back_h, rx1 - arm_w, ry1], fill=accent, outline=stroke, width=lw_thin)
            # Cushion dividers
            inner_w = (rx1 - rx0) - 2 * arm_w
            for c_idx in (1, 2):
                cx_div = rx0 + arm_w + inner_w * (c_idx / 3.0)
                draw.line([(cx_div, ry0 + 2), (cx_div, ry1 - 2)], fill=stroke, width=lw_thin)

        elif fx.detail == "tv_unit":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=accent, outline=stroke, width=lw_thin)
            mid_y = (ry0 + ry1) * 0.5
            draw.line([(rx0 + 4, mid_y), (rx1 - 4, mid_y)], fill=stroke, width=lw_med)

        elif fx.detail in ("counter", "vanity"):
            c_fill = base_fill
            if fx.detail == "counter" and style_cabinet_color and not is_blueprint:
                c_fill = _tint_rgb(_hex_to_rgb(style_cabinet_color, (180, 188, 196)), factor=0.30)
            draw.rectangle([rx0, ry0, rx1, ry1], fill=c_fill, outline=stroke, width=lw_med)
            if fx.detail == "vanity":
                # Sink oval basin
                cx_s, cy_s = (rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5
                rw = min((rx1 - rx0) * 0.34, scale * 0.24)
                rh = min((ry1 - ry0) * 0.34, scale * 0.16)
                draw.ellipse([cx_s - rw, cy_s - rh, cx_s + rw, cy_s + rh], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)

        elif fx.detail == "hob":
            draw.rectangle([rx0, ry0, rx1, ry1], fill="#1E293B" if not is_blueprint else "#0F172A", outline=stroke, width=lw_thin)
            bw, bh = rx1 - rx0, ry1 - ry0
            r_b = max(2.5, min(bw, bh) * 0.16)
            for fx_f in (0.28, 0.72):
                for fy_f in (0.30, 0.70):
                    bx = rx0 + bw * fx_f
                    by = ry0 + bh * fy_f
                    draw.ellipse([bx - r_b, by - r_b, bx + r_b, by + r_b], outline="#94A3B8" if not is_blueprint else "#7DD3FC", width=lw_thin)

        elif fx.detail == "sink":
            draw.rectangle([rx0, ry0, rx1, ry1], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)
            pad = max(2, min(rx1 - rx0, ry1 - ry0) * 0.14)
            draw.rectangle([rx0 + pad, ry0 + pad, rx1 - pad, ry1 - pad], outline=stroke, width=lw_thin)
            cx_d, cy_d = (rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5
            draw.ellipse([cx_d - 3, cy_d - 3, cx_d + 3, cy_d + 3], fill=stroke)

        elif fx.detail == "fridge":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=accent, outline=stroke, width=lw_med)
            draw.text(((rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5), "REF", fill=pal["text_main"], font=font_xs, anchor="mm")

        elif fx.detail == "dining":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_med)
            pad = max(3, min(rx1 - rx0, ry1 - ry0) * 0.08)
            draw.rectangle([rx0 + pad, ry0 + pad, rx1 - pad, ry1 - pad], outline=stroke, width=lw_thin)

        elif fx.detail == "chair":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_thin)

        elif fx.detail == "wc":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_thin)
            # Tank top
            th = (ry1 - ry0) * 0.30
            draw.rectangle([rx0, ry0, rx1, ry0 + th], fill=accent, outline=stroke, width=lw_thin)
            # Bowl
            draw.ellipse([rx0 + 2, ry0 + th + 2, rx1 - 2, ry1 - 2], fill="#FFFFFF" if not is_blueprint else accent, outline=stroke, width=lw_thin)

        elif fx.detail == "tub":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_med)
            pad = max(4, min(rx1 - rx0, ry1 - ry0) * 0.12)
            draw.rounded_rectangle([rx0 + pad, ry0 + pad, rx1 - pad, ry1 - pad], radius=max(4, pad * 1.4), fill="#FFFFFF" if not is_blueprint else "#163F73", outline=stroke, width=lw_thin)

        elif fx.detail == "wd":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_med)
            mid_x = (rx0 + rx1) * 0.5
            draw.line([(mid_x, ry0), (mid_x, ry1)], fill=stroke, width=lw_thin)
            r_drum = max(4, min((mid_x - rx0) * 0.3, (ry1 - ry0) * 0.3))
            draw.ellipse([((rx0 + mid_x) * 0.5) - r_drum, ((ry0 + ry1) * 0.5) - r_drum, ((rx0 + mid_x) * 0.5) + r_drum, ((ry0 + ry1) * 0.5) + r_drum], outline=stroke, width=lw_thin)
            draw.ellipse([((mid_x + rx1) * 0.5) - r_drum, ((ry0 + ry1) * 0.5) - r_drum, ((mid_x + rx1) * 0.5) + r_drum, ((ry0 + ry1) * 0.5) + r_drum], outline=stroke, width=lw_thin)

        elif fx.detail == "shelf":
            draw.rectangle([rx0, ry0, rx1, ry1], fill=accent, outline=stroke, width=lw_med)
            draw.line([(rx0, ry0), (rx1, ry1)], fill=stroke, width=lw_thin)
            draw.line([(rx0, ry1), (rx1, ry0)], fill=stroke, width=lw_thin)

        elif fx.detail == "car":
            draw.rounded_rectangle([rx0, ry0, rx1, ry1], radius=max(6, (rx1 - rx0) * 0.14), fill=accent, outline=stroke, width=lw_med)
            pad_x = (rx1 - rx0) * 0.14
            pad_y = (ry1 - ry0) * 0.22
            draw.rounded_rectangle([rx0 + pad_x, ry0 + pad_y, rx1 - pad_x, ry1 - pad_y], radius=4, fill=base_fill, outline=stroke, width=lw_thin)
            draw.text(((rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5), "CAR", fill=pal["text_sub"], font=font_xs, anchor="mm")

        else:
            draw.rectangle([rx0, ry0, rx1, ry1], fill=base_fill, outline=stroke, width=lw_thin)


def _draw_openings(
    draw: ImageDraw.ImageDraw,
    walls_by_id: Dict[str, WallSegment],
    openings: List[OpeningSpec],
    to_px,
    scale: float,
    pal: Dict[str, Any],
    font_xs,
    show_entry_badge: bool = True,
) -> None:
    lw_thin = max(1, int(round(scale * 0.02)))
    lw_med = max(2, int(round(scale * 0.032)))
    lw_leaf = max(3, int(round(scale * 0.045)))

    for op in openings:
        wall = walls_by_id.get(op.wall)
        if not wall:
            continue
        horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
        coord = wall.start[1] if horiz else wall.start[0]
        half_t = wall.thickness * 0.5
        lo, hi = op.lo, op.hi
        op_w = hi - lo

        if op.type == "window":
            if horiz:
                tl = to_px(lo, coord + half_t)
                br = to_px(hi, coord - half_t)
                draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=pal["window_glass"], outline=pal["window_stroke"], width=lw_thin)
                mid_y = (tl[1] + br[1]) * 0.5
                draw.line([(tl[0], mid_y - lw_thin), (br[0], mid_y - lw_thin)], fill=pal["window_stroke"], width=lw_thin)
                draw.line([(tl[0], mid_y + lw_thin), (br[0], mid_y + lw_thin)], fill=pal["window_stroke"], width=lw_thin)
            else:
                tl = to_px(coord - half_t, hi)
                br = to_px(coord + half_t, lo)
                draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=pal["window_glass"], outline=pal["window_stroke"], width=lw_thin)
                mid_x = (tl[0] + br[0]) * 0.5
                draw.line([(mid_x - lw_thin, tl[1]), (mid_x - lw_thin, br[1])], fill=pal["window_stroke"], width=lw_thin)
                draw.line([(mid_x + lw_thin, tl[1]), (mid_x + lw_thin, br[1])], fill=pal["window_stroke"], width=lw_thin)

        elif op.type == "slider":
            if horiz:
                tl = to_px(lo, coord + half_t)
                br = to_px(hi, coord - half_t)
                draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=pal["window_glass"], outline=pal["slider_stroke"], width=lw_thin)
                mid_x = (tl[0] + br[0]) * 0.5
                y_up = tl[1] + (br[1] - tl[1]) * 0.35
                y_dn = tl[1] + (br[1] - tl[1]) * 0.65
                draw.line([(tl[0], y_up), (mid_x + 4, y_up)], fill=pal["slider_stroke"], width=lw_med)
                draw.line([(mid_x - 4, y_dn), (br[0], y_dn)], fill=pal["slider_stroke"], width=lw_med)
            else:
                tl = to_px(coord - half_t, hi)
                br = to_px(coord + half_t, lo)
                draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=pal["window_glass"], outline=pal["slider_stroke"], width=lw_thin)
                mid_y = (tl[1] + br[1]) * 0.5
                x_lt = tl[0] + (br[0] - tl[0]) * 0.35
                x_rt = tl[0] + (br[0] - tl[0]) * 0.65
                draw.line([(x_lt, tl[1]), (x_lt, mid_y + 4)], fill=pal["slider_stroke"], width=lw_med)
                draw.line([(x_rt, mid_y - 4), (x_rt, br[1])], fill=pal["slider_stroke"], width=lw_med)

        elif op.type == "opening":
            if horiz:
                tl = to_px(lo, coord + half_t)
                br = to_px(hi, coord - half_t)
                _draw_dashed_line(draw, (tl[0], tl[1]), (br[0], tl[1]), pal["door_arc"], width=lw_thin, dash=8, gap=6)
                _draw_dashed_line(draw, (tl[0], br[1]), (br[0], br[1]), pal["door_arc"], width=lw_thin, dash=8, gap=6)
            else:
                tl = to_px(coord - half_t, hi)
                br = to_px(coord + half_t, lo)
                _draw_dashed_line(draw, (tl[0], tl[1]), (tl[0], br[1]), pal["door_arc"], width=lw_thin, dash=8, gap=6)
                _draw_dashed_line(draw, (br[0], tl[1]), (br[0], br[1]), pal["door_arc"], width=lw_thin, dash=8, gap=6)

        elif op.type == "garage_door":
            if horiz:
                tl = to_px(lo, coord + half_t)
                br = to_px(hi, coord - half_t)
            else:
                tl = to_px(coord - half_t, hi)
                br = to_px(coord + half_t, lo)
            _draw_dashed_rect(draw, (tl[0], tl[1], br[0], br[1]), pal["door_leaf"], width=lw_med, dash=12, gap=8)

        elif op.type == "door":
            hinge = op.hinge or "lo"
            sw = op.swing if op.swing in (-1, 1) else 1
            r_px = op_w * scale
            leaf_col = pal["entry_accent"] if op.is_main_entrance else pal["door_leaf"]
            arc_col = pal["entry_accent"] if op.is_main_entrance else pal["door_arc"]

            if horiz:
                hx_m = lo if hinge == "lo" else hi
                hy_m = coord
                tip_px = to_px(hx_m, hy_m + sw * op_w)
                h_px = to_px(hx_m, hy_m)
                # Door leaf line
                draw.line([h_px, tip_px], fill=leaf_col, width=lw_leaf)
                # Sweep arc in screen angles
                if hinge == "lo":
                    ang_s, ang_e = (270, 360) if sw > 0 else (0, 90)
                else:
                    ang_s, ang_e = (180, 270) if sw > 0 else (90, 180)
                draw.arc([h_px[0] - r_px, h_px[1] - r_px, h_px[0] + r_px, h_px[1] + r_px], start=ang_s, end=ang_e, fill=arc_col, width=lw_thin)
            else:
                hx_m = coord
                hy_m = lo if hinge == "lo" else hi
                tip_px = to_px(hx_m + sw * op_w, hy_m)
                h_px = to_px(hx_m, hy_m)
                draw.line([h_px, tip_px], fill=leaf_col, width=lw_leaf)
                if hinge == "lo":
                    ang_s, ang_e = (270, 360) if sw > 0 else (180, 270)
                else:
                    ang_s, ang_e = (0, 90) if sw > 0 else (90, 180)
                draw.arc([h_px[0] - r_px, h_px[1] - r_px, h_px[0] + r_px, h_px[1] + r_px], start=ang_s, end=ang_e, fill=arc_col, width=lw_thin)

            # Main Entrance landing marker & badge
            if op.is_main_entrance and show_entry_badge:
                cx_e = (lo + hi) * 0.5
                if horiz:
                    outward_dir = -1 if sw > 0 else 1
                    ex_m, ey_m = cx_e, coord + outward_dir * (half_t + 0.52)
                    in_px = to_px(cx_e, coord + sw * 0.12)
                    out_px = to_px(ex_m, ey_m)
                else:
                    outward_dir = -1 if sw > 0 else 1
                    ex_m, ey_m = coord + outward_dir * (half_t + 0.52), cx_e
                    in_px = to_px(coord + sw * 0.12, cx_e)
                    out_px = to_px(ex_m, ey_m)
                draw.line([out_px, in_px], fill=pal["entry_accent"], width=lw_med)
                # Pill label at out_px
                txt = "MAIN ENTRY"
                tb = draw.textbbox((0, 0), txt, font=font_xs)
                pw, ph = (tb[2] - tb[0]) + 18, (tb[3] - tb[1]) + 10
                draw.rounded_rectangle(
                    [out_px[0] - pw * 0.5, out_px[1] - ph * 0.5, out_px[0] + pw * 0.5, out_px[1] + ph * 0.5],
                    radius=6,
                    fill=pal["entry_accent"],
                )
                draw.text(out_px, txt, fill="#FFFFFF", font=font_xs, anchor="mm")


def _draw_dim_line(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    text: str,
    color: str,
    bg_color: str,
    font,
    horizontal: bool = True,
    tick: float = 12.0,
) -> None:
    lw = 3
    draw.line([p1, p2], fill=color, width=lw)
    if horizontal:
        draw.line([(p1[0], p1[1] - tick), (p1[0], p1[1] + tick)], fill=color, width=lw)
        draw.line([(p2[0], p2[1] - tick), (p2[0], p2[1] + tick)], fill=color, width=lw)
        # 45-degree CAD tick marks
        draw.line([(p1[0] - 8, p1[1] + 8), (p1[0] + 8, p1[1] - 8)], fill=color, width=lw + 1)
        draw.line([(p2[0] - 8, p2[1] + 8), (p2[0] + 8, p2[1] - 8)], fill=color, width=lw + 1)
    else:
        draw.line([(p1[0] - tick, p1[1]), (p1[0] + tick, p1[1])], fill=color, width=lw)
        draw.line([(p2[0] - tick, p2[1]), (p2[0] + tick, p2[1])], fill=color, width=lw)
        draw.line([(p1[0] - 8, p1[1] - 8), (p1[0] + 8, p1[1] + 8)], fill=color, width=lw + 1)
        draw.line([(p2[0] - 8, p2[1] - 8), (p2[0] + 8, p2[1] + 8)], fill=color, width=lw + 1)

    mx, my = (p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5
    tb = draw.textbbox((0, 0), text, font=font)
    tw, th = (tb[2] - tb[0]) + 18, (tb[3] - tb[1]) + 10
    draw.rectangle([mx - tw * 0.5, my - th * 0.5, mx + tw * 0.5, my + th * 0.5], fill=bg_color)
    draw.text((mx, my), text, fill=color, font=font, anchor="mm")


def _draw_north_arrow(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, pal: Dict[str, Any], font_b) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pal["title_bg"], outline=pal["dim_line"], width=3)
    # Arrow polygon pointing North (up)
    pts_dark = [(cx, cy - r * 0.72), (cx, cy + r * 0.15), (cx - r * 0.34, cy + r * 0.45)]
    pts_light = [(cx, cy - r * 0.72), (cx + r * 0.34, cy + r * 0.45), (cx, cy + r * 0.15)]
    draw.polygon(pts_dark, fill=pal["text_main"])
    draw.polygon(pts_light, fill=pal["title_bg"], outline=pal["text_main"])
    draw.text((cx, cy - r - 22), "N", fill=pal["text_main"], font=font_b, anchor="mm")


def _draw_scale_bar(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    scale_px_per_m: float,
    units: str,
    pal: Dict[str, Any],
    font_s,
) -> None:
    if units == "meters":
        step_m = 2.0
        labels = ["0", "2 m", "4 m"]
    else:
        step_m = 5.0 * 0.3048
        labels = ["0", "5 ft", "10 ft"]
    w1 = step_m * scale_px_per_m
    h = 16
    draw.rectangle([x, y, x + w1, y + h], fill=pal["text_main"], outline=pal["text_main"], width=2)
    draw.rectangle([x + w1, y, x + 2 * w1, y + h], fill=pal["sheet_bg"], outline=pal["text_main"], width=2)
    draw.text((x, y + h + 14), labels[0], fill=pal["text_sub"], font=font_s, anchor="mt")
    draw.text((x + w1, y + h + 14), labels[1], fill=pal["text_sub"], font=font_s, anchor="mt")
    draw.text((x + 2 * w1, y + h + 14), labels[2], fill=pal["text_sub"], font=font_s, anchor="mt")


def _render_minimap(layout: HouseLayout, out_path: Path) -> Dict[str, Any]:
    """Render cropped structural plan matching `footprint_bounds_m` 1:1 for Walk Inside HUD."""
    fx0, fy0, fx1, fy1 = layout.footprint_bounds_m
    fw = max(1.0, fx1 - fx0)
    fh = max(1.0, fy1 - fy0)
    target_long = 768
    if fw >= fh:
        w_px = target_long
        h_px = max(256, int(round(target_long * fh / fw)))
    else:
        h_px = target_long
        w_px = max(256, int(round(target_long * fw / fh)))

    scale = w_px / fw
    pal = PALETTES["architectural_bw"]
    img = Image.new("RGB", (w_px, h_px), "#F8FAFC")
    draw = ImageDraw.Draw(img)

    def to_px(xm: float, ym: float) -> Tuple[float, float]:
        return ((xm - fx0) * scale, (fy1 - ym) * scale)

    font_lbl = _load_font(FONT_CANDIDATES_BOLD, max(11, int(scale * 0.24)))

    for room in layout.rooms:
        rx0, ry0, rx1, ry1 = room.rect
        tl = to_px(rx0, ry1)
        br = to_px(rx1, ry0)
        fill = _room_fill_color(room, pal)
        draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=fill)

    walls_by_id = {w.id: w for w in layout.walls}
    for wall in layout.walls:
        horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
        coord = wall.start[1] if horiz else wall.start[0]
        half_t = wall.thickness * 0.5
        col = "#0F172A" if wall.kind == "exterior" else "#334155"
        for slo, shi in _wall_intervals_with_openings(wall, layout.openings):
            if horiz:
                tl = to_px(slo, coord + half_t)
                br = to_px(shi, coord - half_t)
            else:
                tl = to_px(coord - half_t, shi)
                br = to_px(coord + half_t, slo)
            draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=col)

    _draw_openings(draw, walls_by_id, layout.openings, to_px, scale, pal, font_lbl, show_entry_badge=False)

    for room in layout.rooms:
        cx_m, cy_m = room.label
        cx, cy = to_px(cx_m, cy_m)
        short = room.name.upper()
        if len(short) > 12:
            short = short.replace("BEDROOM", "BED").replace("LIVING ROOM", "LIVING").replace("DINING ROOM", "DINING").replace("BATHROOM", "BATH")
        draw.text((cx, cy), short, fill="#334155", font=font_lbl, anchor="mm")

    img.save(out_path, "PNG", optimize=True)
    return {"bounds": [fx0, fy0, fx1, fy1], "width_px": w_px, "height_px": h_px}


def _render_model_input(layout: HouseLayout, out_path: Path) -> Dict[str, Any]:
    """Render clean high-contrast structural walls PNG (black walls on white canvas) for CV pipelines."""
    pw, pl = layout.plot_width_m, layout.plot_length_m
    canvas = 1024
    margin = 64
    scale = min((canvas - 2 * margin) / pw, (canvas - 2 * margin) / pl)
    draw_w = pw * scale
    draw_h = pl * scale
    ox = (canvas - draw_w) * 0.5
    oy = (canvas - draw_h) * 0.5

    img = Image.new("L", (canvas, canvas), 255)
    draw = ImageDraw.Draw(img)

    def to_px(xm: float, ym: float) -> Tuple[float, float]:
        return (ox + xm * scale, oy + (pl - ym) * scale)

    for wall in layout.walls:
        horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
        coord = wall.start[1] if horiz else wall.start[0]
        half_t = wall.thickness * 0.5
        for slo, shi in _wall_intervals_with_openings(wall, layout.openings):
            if horiz:
                tl = to_px(slo, coord + half_t)
                br = to_px(shi, coord - half_t)
            else:
                tl = to_px(coord - half_t, shi)
                br = to_px(coord + half_t, slo)
            draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=0)

    img.save(out_path, "PNG", optimize=True)
    return {"width_px": canvas, "height_px": canvas}


def render_floorplan_artifacts(layout: HouseLayout, out_dir: Path) -> Dict[str, Any]:
    """Render `floorplan.png` (>= 2400px), `model_input.png`, and `minimap.png` in `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    pal_key = layout.style.floorplan if layout.style.floorplan in PALETTES else "architectural_bw"
    pal = PALETTES[pal_key]
    is_bp = pal_key == "blueprint"

    # Supersample 2x for laser-crisp anti-aliased final >= 2560px output
    out_w, out_h = 2600, 1960
    if layout.plot_length_m > layout.plot_width_m * 1.15:
        out_w, out_h = 2200, 2600

    ss = 2
    W, H = out_w * ss, out_h * ss

    img = Image.new("RGB", (W, H), pal["sheet_bg"])
    draw = ImageDraw.Draw(img)

    # Margins reserved for dimensions (left/top/right) and compact title/legend strip (bottom)
    pad_l = int(W * 0.10)
    pad_r = int(W * 0.10)
    pad_t = int(H * 0.085)
    pad_b = 430

    avail_w = W - pad_l - pad_r
    avail_h = H - pad_t - pad_b
    pw, pl = layout.plot_width_m, layout.plot_length_m
    scale = min(avail_w / pw, avail_h / pl)

    plot_w_px = pw * scale
    plot_h_px = pl * scale
    ox = pad_l + (avail_w - plot_w_px) * 0.5
    oy = pad_t + (avail_h - plot_h_px) * 0.5

    def to_px(xm: float, ym: float) -> Tuple[float, float]:
        return (ox + xm * scale, oy + (pl - ym) * scale)

    # Fonts tuned for 2x supersampled canvas
    font_title = _load_font(FONT_CANDIDATES_BOLD, 34 * ss // 1)
    font_sub = _load_font(FONT_CANDIDATES_REG, 19 * ss // 1)
    font_dim = _load_font(FONT_CANDIDATES_BOLD, 20 * ss // 1)
    font_xs = _load_font(FONT_CANDIDATES_BOLD, 13 * ss // 1)
    font_north = _load_font(FONT_CANDIDATES_BOLD, 26 * ss // 1)

    # 1. Subtle architectural grid + Plot parcel fill + dashed boundary
    plot_tl = to_px(0.0, pl)
    plot_br = to_px(pw, 0.0)
    draw.rectangle([plot_tl[0], plot_tl[1], plot_br[0], plot_br[1]], fill=pal["plot_bg"])

    grid_step = 1.0 if layout.units == "meters" else 5.0 * 0.3048
    gx = grid_step
    while gx < pw - 0.05:
        p_top = to_px(gx, pl)
        p_bot = to_px(gx, 0.0)
        draw.line([p_top, p_bot], fill=pal["grid"], width=2)
        gx += grid_step
    gy = grid_step
    while gy < pl - 0.05:
        p_lt = to_px(0.0, gy)
        p_rt = to_px(pw, gy)
        draw.line([p_lt, p_rt], fill=pal["grid"], width=2)
        gy += grid_step

    _draw_dashed_rect(draw, (plot_tl[0], plot_tl[1], plot_br[0], plot_br[1]), pal["plot_dash"], width=4, dash=26, gap=14)

    # 2. Room floor polygons & subtle hatches/borders
    for room in layout.rooms:
        rx0, ry0, rx1, ry1 = room.rect
        tl = to_px(rx0, ry1)
        br = to_px(rx1, ry0)
        rfill = _room_fill_color(room, pal)
        draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=rfill)
        # Subtle tile grid inside wet rooms / balcony
        if room.type in ("bathroom", "utility", "balcony"):
            step_m = 0.45
            tx = rx0 + step_m
            while tx < rx1 - 0.05:
                draw.line([to_px(tx, ry1), to_px(tx, ry0)], fill=pal["grid"], width=1)
                tx += step_m
            ty = ry0 + step_m
            while ty < ry1 - 0.05:
                draw.line([to_px(rx0, ty), to_px(rx1, ty)], fill=pal["grid"], width=1)
                ty += step_m

    # Entrance exterior landing pad / steps outside main entrance
    for op in layout.openings:
        if op.is_main_entrance:
            wall = next((w for w in layout.walls if w.id == op.wall), None)
            if wall:
                horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
                coord = wall.start[1] if horiz else wall.start[0]
                sw = op.swing if op.swing in (-1, 1) else 1
                if horiz:
                    outward_dir = -1 if sw > 0 else 1
                    py0 = coord + outward_dir * (wall.thickness * 0.5)
                    py1 = py0 + outward_dir * 0.85
                    p_tl = to_px(op.lo - 0.25, max(py0, py1))
                    p_br = to_px(op.hi + 0.25, min(py0, py1))
                else:
                    outward_dir = -1 if sw > 0 else 1
                    px0 = coord + outward_dir * (wall.thickness * 0.5)
                    px1 = px0 + outward_dir * 0.85
                    p_tl = to_px(min(px0, px1), op.hi + 0.25)
                    p_br = to_px(max(px0, px1), op.lo - 0.25)
                draw.rectangle([p_tl[0], p_tl[1], p_br[0], p_br[1]], fill=pal["room_hall"], outline=pal["dim_line"], width=3)

    # 3. Furniture / Fixtures (if enabled)
    if layout.style.show_furniture:
        _draw_fixtures(
            draw,
            layout.fixtures,
            to_px,
            scale,
            pal,
            layout.style.sofa_color,
            layout.style.cabinet_color,
            font_xs,
            is_bp,
        )

    # 4. Solid Walls sliced accurately around openings
    for wall in layout.walls:
        horiz = abs(wall.start[1] - wall.end[1]) < 1e-6
        coord = wall.start[1] if horiz else wall.start[0]
        half_t = wall.thickness * 0.5
        col = pal["wall_ext"] if wall.kind == "exterior" else pal["wall_int"]
        for slo, shi in _wall_intervals_with_openings(wall, layout.openings):
            if horiz:
                tl = to_px(slo, coord + half_t)
                br = to_px(shi, coord - half_t)
            else:
                tl = to_px(coord - half_t, shi)
                br = to_px(coord + half_t, slo)
            draw.rectangle([tl[0], tl[1], br[0], br[1]], fill=col)

    # 5. Openings (Doors + Swing Arcs, Windows, Sliders, Garage, Open Arch)
    walls_by_id = {w.id: w for w in layout.walls}
    _draw_openings(draw, walls_by_id, layout.openings, to_px, scale, pal, font_xs)

    # 6. Clear Room Name + Dimensions + Area Labels (with clean readable halo badge)
    for room in layout.rooms:
        rx0, ry0, rx1, ry1 = room.rect
        rw_px = (rx1 - rx0) * scale
        rh_px = (ry1 - ry0) * scale
        cx_px, cy_px = to_px(room.label[0], room.label[1])

        base_sz = max(22, min(46, int(min(rw_px, rh_px) * 0.165)))
        f_name = _load_font(FONT_CANDIDATES_BOLD, base_sz)
        f_dim = _load_font(FONT_CANDIDATES_REG, max(18, int(base_sz * 0.82)))
        f_area = _load_font(FONT_CANDIDATES_REG, max(16, int(base_sz * 0.72)))

        label_name = room.name.upper()
        # Shrink name font until it fits comfortably inside room box width
        max_txt_w = max(90.0, rw_px * 0.88)
        while base_sz > 18:
            tb = draw.textbbox((0, 0), label_name, font=f_name)
            if (tb[2] - tb[0]) <= max_txt_w:
                break
            base_sz -= 2
            f_name = _load_font(FONT_CANDIDATES_BOLD, base_sz)
            f_dim = _load_font(FONT_CANDIDATES_REG, max(16, int(base_sz * 0.82)))
            f_area = _load_font(FONT_CANDIDATES_REG, max(14, int(base_sz * 0.72)))

        dim_str = _format_dim_pair(room.width_m, room.length_m, layout.units)
        area_str = f"{room.area_m2:.1f} sq.m" if layout.units == "meters" else f"{int(round(room.area_sqft))} sq.ft"

        lines = [(label_name, f_name, pal["text_main"]), (dim_str, f_dim, pal["text_sub"])]
        if rh_px >= 130:
            lines.append((area_str, f_area, pal["text_sub"]))

        # Measure stacked label block for subtle legible pill backing
        heights = []
        widths = []
        for txt, fnt, _ in lines:
            tb = draw.textbbox((0, 0), txt, font=fnt)
            widths.append(tb[2] - tb[0])
            heights.append(tb[3] - tb[1])
        total_h = sum(heights) + (len(lines) - 1) * 8
        box_w = min(rw_px - 16, max(widths) + 24)
        box_h = min(rh_px - 12, total_h + 16)

        bg_pill = _room_fill_color(room, pal)
        draw.rounded_rectangle(
            [cx_px - box_w * 0.5, cy_px - box_h * 0.5, cx_px + box_w * 0.5, cy_px + box_h * 0.5],
            radius=10,
            fill=bg_pill,
        )

        cur_y = cy_px - total_h * 0.5
        for (txt, fnt, col), h_line in zip(lines, heights):
            draw.text((cx_px, cur_y + h_line * 0.5), txt, fill=col, font=fnt, anchor="mm")
            cur_y += h_line + 8

    # 7. Exterior Plot & Footprint Dimension Lines
    fx0, fy0, fx1, fy1 = layout.footprint_bounds_m
    fp_tl = to_px(fx0, fy1)
    fp_br = to_px(fx1, fy0)

    # Top: Plot Width + Footprint Width
    plot_dim_y_top = plot_tl[1] - 115
    _draw_dim_line(
        draw,
        (plot_tl[0], plot_dim_y_top),
        (plot_br[0], plot_dim_y_top),
        f"PLOT WIDTH: {_format_dim_single(pw, layout.units)}",
        pal["dim_line"],
        pal["sheet_bg"],
        font_dim,
        horizontal=True,
    )
    fp_dim_y_top = plot_tl[1] - 58
    _draw_dim_line(
        draw,
        (fp_tl[0], fp_dim_y_top),
        (fp_br[0], fp_dim_y_top),
        f"BUILDING: {_format_dim_single(layout.footprint_width_m, layout.units)}",
        pal["text_main"],
        pal["sheet_bg"],
        font_dim,
        horizontal=True,
    )

    # Left: Plot Length
    plot_dim_x_left = plot_tl[0] - 95
    _draw_dim_line(
        draw,
        (plot_dim_x_left, plot_tl[1]),
        (plot_dim_x_left, plot_br[1]),
        f"PLOT: {_format_dim_single(pl, layout.units)}",
        pal["dim_line"],
        pal["sheet_bg"],
        font_dim,
        horizontal=False,
    )

    # Right: Building Length
    fp_dim_x_right = plot_br[0] + 95
    _draw_dim_line(
        draw,
        (fp_dim_x_right, fp_tl[1]),
        (fp_dim_x_right, fp_br[1]),
        f"BLDG: {_format_dim_single(layout.footprint_length_m, layout.units)}",
        pal["text_main"],
        pal["sheet_bg"],
        font_dim,
        horizontal=False,
    )

    # 8. North Arrow (Top-Right sheet margin)
    _draw_north_arrow(draw, W - pad_r * 0.52, pad_t + 90, 58, pal, font_north)

    # 9. Compact Title, Metrics & Legend Footer Strip
    bar_y0 = H - pad_b + 30
    bar_y1 = H - 30
    bar_x0 = 48
    bar_x1 = W - 48
    draw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y1],
        radius=16,
        fill=pal["title_bg"],
        outline=pal["title_border"],
        width=4,
    )

    # Label open setback/yard when explicit small room sizes leave >= 1.2m clear lawn strip
    if pl - fy1 >= 1.2:
        yard_mid = to_px(pw * 0.5, (fy1 + pl) * 0.5)
        draw.text(yard_mid, "REAR YARD / SETBACK", fill=pal["dim_line"], font=font_dim, anchor="mm")
    if fy0 >= 1.2:
        yard_front = to_px(pw * 0.5, fy0 * 0.5)
        draw.text(yard_front, "FRONT YARD / SETBACK", fill=pal["dim_line"], font=font_dim, anchor="mm")

    title_txt = f"{layout.name.upper()}  •  PROPOSED ARCHITECTURAL FLOOR PLAN"
    area_txt = (
        f"Plot: {_format_dim_pair(pw, pl, layout.units)} ({int(round(layout.plot_area_sqft))} sq.ft)   |   "
        f"Built-up: {int(round(layout.built_up_area_sqft))} sq.ft ({layout.built_up_area_m2:.1f} m²)   |   "
        f"Entrance: {layout.entrance_direction.title()}-Facing   |   "
        f"Rooms: {len(layout.rooms)}   |   Style: {pal_key.replace('_', ' ').title()}"
    )
    meta_txt = f"ID: {layout.generation_id}   •   Ext. Wall 220mm / Int. 115mm   •   AI: {layout.provider_used}"

    draw.text((bar_x0 + 42, bar_y0 + 78), title_txt, fill=pal["text_main"], font=font_title, anchor="lm")
    draw.text((bar_x0 + 42, bar_y0 + 166), area_txt, fill=pal["text_sub"], font=font_sub, anchor="lm")
    draw.text((bar_x0 + 42, bar_y0 + 236), meta_txt, fill=pal["dim_line"], font=font_sub, anchor="lm")

    # Legend + Scale bar inside right half of compact footer strip
    leg_x = bar_x1 - 1020
    leg_y = bar_y0 + 82
    # Wall swatch
    draw.rectangle([leg_x, leg_y - 12, leg_x + 54, leg_y + 12], fill=pal["wall_ext"])
    draw.text((leg_x + 70, leg_y), "Ext. Wall", fill=pal["text_main"], font=font_sub, anchor="lm")
    # Window swatch
    draw.rectangle([leg_x + 250, leg_y - 10, leg_x + 304, leg_y + 10], fill=pal["window_glass"], outline=pal["window_stroke"], width=3)
    draw.text((leg_x + 320, leg_y), "Window", fill=pal["text_main"], font=font_sub, anchor="lm")
    # Door swatch
    draw.arc([leg_x + 480, leg_y - 24, leg_x + 530, leg_y + 24], start=270, end=360, fill=pal["door_arc"], width=3)
    draw.line([(leg_x + 505, leg_y), (leg_x + 505, leg_y - 24)], fill=pal["door_leaf"], width=5)
    draw.text((leg_x + 530, leg_y), "Door Swing", fill=pal["text_main"], font=font_sub, anchor="lm")

    _draw_scale_bar(draw, leg_x, bar_y0 + 132, scale, layout.units, pal, font_sub)

    # Downsample cleanly from 2x supersampled canvas to crisp final resolution >= 2200x1960
    final_img = img.resize((out_w, out_h), Image.Resampling.LANCZOS)
    fp_path = out_dir / "floorplan.png"
    final_img.save(fp_path, "PNG", optimize=True)

    mi_info = _render_model_input(layout, out_dir / "model_input.png")
    mm_info = _render_minimap(layout, out_dir / "minimap.png")

    logger.info("Rendered 2D artifacts for %s at %dx%d", layout.generation_id, out_w, out_h)
    return {
        "floorplan_path": str(fp_path),
        "width_px": out_w,
        "height_px": out_h,
        "model_input": mi_info,
        "minimap": mm_info,
    }
