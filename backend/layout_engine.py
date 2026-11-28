"""Constraint-based architectural floor plan layout generator and furniture placer."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .config import CONCEPTUAL_DEFAULTS, FT_TO_M, M_TO_FT, get_logger
from .geometry_validator import validate_layout
from .schema import (
    DirectionType,
    FixtureSpec,
    HouseLayout,
    HouseRequirements,
    OpeningSpec,
    PlacementType,
    RoomGeometry,
    RoomKind,
    WallSegment,
)

logger = get_logger("layout_engine", "2d_generation.log")


class LayoutInfeasibleError(ValueError):
    """Raised when no valid non-overlapping architectural layout can fit the plot."""

    def __init__(self, message: str, error_code: str = "IMPOSSIBLE_LAYOUT", suggestions: Optional[List[str]] = None):
        super().__init__(message)
        self.error_code = error_code
        self.suggestions = suggestions or []


@dataclass
class RoomSlot:
    id: str
    name: str
    type: RoomKind
    target_w: float
    target_l: float
    min_w: float
    min_l: float
    min_area: float
    explicit: bool = False
    placement: Optional[PlacementType] = None
    floor: str = "oak"
    conditioned: bool = True


def _floor_for_room(kind: RoomKind, preferred_floor: str) -> str:
    if kind in ("bathroom", "utility"):
        return "tile"
    if kind == "kitchen":
        return "tile" if preferred_floor in ("tile", "marble") else ("tile" if preferred_floor == "wood" else preferred_floor)
    if kind == "balcony":
        return "paver"
    if kind == "parking":
        return "concrete"
    if preferred_floor in ("walnut", "tile", "marble"):
        return preferred_floor
    return "oak"


def _expand_room_slots(req: HouseRequirements) -> List[RoomSlot]:
    slots: List[RoomSlot] = []
    counters: Dict[str, int] = {}
    totals: Dict[str, int] = {}
    for r in req.rooms:
        totals[r.type] = totals.get(r.type, 0) + r.count

    for r in req.rooms:
        def_w_ft, def_l_ft = CONCEPTUAL_DEFAULTS["room_defaults_ft"].get(r.type, (9.0, 10.0))
        min_w_m, min_l_m, min_area_m = CONCEPTUAL_DEFAULTS["min_room_m"].get(r.type, (1.8, 2.0, 3.6))
        for _ in range(r.count):
            counters[r.type] = counters.get(r.type, 0) + 1
            idx = counters[r.type]
            tot = totals[r.type]

            if r.type == "living_room":
                nm = "LIVING ROOM" if tot == 1 else f"LIVING ROOM {idx}"
            elif r.type == "master_bedroom":
                nm = "MASTER BEDROOM"
            elif r.type == "bedroom":
                nm = f"BEDROOM {idx + (1 if totals.get('master_bedroom', 0) > 0 else 0)}" if tot + totals.get("master_bedroom", 0) > 1 else "BEDROOM"
            elif r.type == "bathroom":
                nm = f"BATHROOM {idx}" if tot > 1 else "BATHROOM"
            elif r.type == "balcony":
                nm = f"BALCONY {idx}" if tot > 1 else "BALCONY"
            elif r.type == "dining_room":
                nm = "DINING"
            else:
                nm = r.type.replace("_", " ").upper()

            if r.dimensions_explicit and r.preferred_width_m and r.preferred_length_m:
                tw, tl = r.preferred_width_m, r.preferred_length_m
                mw, ml, ma = min(tw, tl), max(tw, tl), tw * tl
                exp = True
            else:
                tw, tl = def_w_ft * FT_TO_M, def_l_ft * FT_TO_M
                mw, ml, ma = min_w_m, min_l_m, min_area_m
                exp = False

            slots.append(
                RoomSlot(
                    id=f"{r.type}_{idx}",
                    name=nm,
                    type=r.type,
                    target_w=round(tw, 3),
                    target_l=round(tl, 3),
                    min_w=round(mw, 3),
                    min_l=round(ml, 3),
                    min_area=round(ma, 3),
                    explicit=exp,
                    placement=r.placement,
                    floor=_floor_for_room(r.type, req.style.floor_material),
                    conditioned=r.type not in ("balcony", "parking"),
                )
            )
    return slots


def _check_feasibility(slots: List[RoomSlot], req: HouseRequirements) -> None:
    pw, pl = req.plot.width_m, req.plot.length_m
    plot_area = pw * pl
    for s in slots:
        if s.explicit:
            fits_direct = s.target_w <= pw + 0.05 and s.target_l <= pl + 0.05
            fits_rot = s.target_l <= pw + 0.05 and s.target_w <= pl + 0.05
            if not (fits_direct or fits_rot):
                raise LayoutInfeasibleError(
                    f"Requested {s.name} ({s.target_w*M_TO_FT:.1f}×{s.target_l*M_TO_FT:.1f} ft) cannot fit inside the {req.plot.width:g}×{req.plot.length:g} {req.plot.unit} plot.",
                    suggestions=[
                        f"Increase plot dimensions beyond {max(s.target_w, s.target_l)*M_TO_FT:.0f} ft.",
                        f"Reduce the explicit dimensions of {s.name}.",
                    ],
                )

    n_private = sum(1 for s in slots if s.type in ("master_bedroom", "bedroom", "bathroom", "study"))
    corridor_allowance = 4.0 if n_private >= 3 else 0.0
    min_total_m2 = sum(s.min_area for s in slots) + corridor_allowance

    if min_total_m2 > plot_area * 0.995:
        min_sqft = min_total_m2 * (M_TO_FT ** 2)
        plot_sqft = plot_area * (M_TO_FT ** 2)
        raise LayoutInfeasibleError(
            f"Requested {len(slots)} rooms require at least ~{min_sqft:.0f} sq ft ({min_total_m2:.1f} m²), which exceeds the {req.plot.width:g}×{req.plot.length:g} {req.plot.unit} plot ({plot_sqft:.0f} sq ft / {plot_area:.1f} m²).",
            suggestions=[
                f"Increase plot size to at least {math.ceil(math.sqrt(min_sqft * 1.25 / 0.75))}×{math.ceil(math.sqrt(min_sqft * 1.25 * 0.75))} ft (or equivalent in meters).",
                "Reduce the number of bedrooms, bathrooms, or auxiliary rooms.",
            ],
        )


def _snap(v: float, step: float = 0.05) -> float:
    return round(round(v / step) * step, 3)


def _rect_poly(x0: float, y0: float, x1: float, y1: float) -> List[Tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _split_segment_strip(total_len: float, weights: List[float], min_lens: List[float]) -> List[float]:
    """Allocate `total_len` across items respecting minimum lengths proportionally."""
    n = len(weights)
    if n == 0:
        return []
    if n == 1:
        return [round(total_len, 3)]
    sum_min = sum(min_lens)
    if sum_min >= total_len:
        scale = total_len / max(sum_min, 1e-6)
        out = [round(m * scale, 3) for m in min_lens]
    else:
        rem = total_len - sum_min
        w_sum = sum(max(0.1, w) for w in weights)
        out = [round(min_lens[i] + rem * max(0.1, weights[i]) / w_sum, 3) for i in range(n)]
    # Fix rounding drift on last item
    diff = round(total_len - sum(out), 3)
    out[-1] = round(out[-1] + diff, 3)
    return out


def _transform_rect(r: Tuple[float, float, float, float], W: float, L: float, op: str) -> Tuple[float, float, float, float]:
    x0, y0, x1, y1 = r
    if op == "id":
        return (x0, y0, x1, y1)
    if op == "flip_x":
        return (W - x1, y0, W - x0, y1)
    if op == "flip_y":
        return (x0, L - y1, x1, L - y0)
    if op == "rot_180":
        return (W - x1, L - y1, W - x0, L - y0)
    if op == "rot_90_cw":
        # (x, y) -> (y, W - x) -> new bounds [0, L] x [0, W]
        return (y0, W - x1, y1, W - x0)
    if op == "rot_90_ccw":
        # (x, y) -> (L - y, x) -> new bounds [0, L] x [0, W]
        return (L - y1, x0, L - y0, x1)
    return r


def _build_walls_from_rects(
    raw_rooms: List[Tuple[RoomSlot, Tuple[float, float, float, float]]],
    wall_h: float,
) -> Tuple[List[WallSegment], Dict[Tuple[float, float, float, float], Tuple[Optional[str], Optional[str], bool]]]:
    """
    Subdivide room rectangle edges into exact non-overlapping, deduplicated exterior & interior walls.
    """
    xs = sorted({round(r[0], 3) for _, r in raw_rooms} | {round(r[2], 3) for _, r in raw_rooms})
    ys = sorted({round(r[1], 3) for _, r in raw_rooms} | {round(r[3], 3) for _, r in raw_rooms})
    nx, ny = len(xs) - 1, len(ys) - 1

    # Map each grid cell to room name (or None)
    cell_room: List[List[Optional[RoomSlot]]] = [[None] * nx for _ in range(ny)]
    for iy in range(ny):
        cy = (ys[iy] + ys[iy + 1]) * 0.5
        for ix in range(nx):
            cx = (xs[ix] + xs[ix + 1]) * 0.5
            for slot, (x0, y0, x1, y1) in raw_rooms:
                if x0 + 1e-4 < cx < x1 - 1e-4 and y0 + 1e-4 < cy < y1 - 1e-4:
                    cell_room[iy][ix] = slot
                    break

    walls: List[WallSegment] = []
    # Keep track of room pairs per wall id for door placement
    wall_meta: Dict[str, Tuple[Optional[RoomSlot], Optional[RoomSlot]]] = {}
    ext_t = CONCEPTUAL_DEFAULTS["exterior_wall_thickness_m"]
    int_t = CONCEPTUAL_DEFAULTS["interior_wall_thickness_m"]
    w_idx = 0

    # Horizontal boundaries y = ys[iy]
    for iy in range(len(ys)):
        run_pair: Optional[Tuple[Optional[RoomSlot], Optional[RoomSlot]]] = None
        run_x0: Optional[float] = None
        for ix in range(nx):
            below = cell_room[iy - 1][ix] if iy > 0 else None
            above = cell_room[iy][ix] if iy < ny else None
            if below == above:
                if run_pair is not None and run_x0 is not None:
                    w_idx += 1
                    a, b = run_pair
                    kind = "exterior" if (a is None or b is None) else "interior"
                    t = ext_t if kind == "exterior" else int_t
                    # Balcony outer rim thinner
                    if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                        t = 0.14
                    wid = f"W{w_idx}"
                    walls.append(
                        WallSegment(
                            id=wid,
                            start=(run_x0, ys[iy]),
                            end=(xs[ix], ys[iy]),
                            thickness=t,
                            height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                            kind=kind,
                            ext_start=t * 0.5 if kind == "exterior" else 0.0,
                            ext_end=t * 0.5 if kind == "exterior" else 0.0,
                        )
                    )
                    wall_meta[wid] = run_pair
                    run_pair = None
                    run_x0 = None
                continue

            cur_pair = (below, above)
            if cur_pair != run_pair:
                if run_pair is not None and run_x0 is not None:
                    w_idx += 1
                    a, b = run_pair
                    kind = "exterior" if (a is None or b is None) else "interior"
                    t = ext_t if kind == "exterior" else int_t
                    if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                        t = 0.14
                    wid = f"W{w_idx}"
                    walls.append(
                        WallSegment(
                            id=wid,
                            start=(run_x0, ys[iy]),
                            end=(xs[ix], ys[iy]),
                            thickness=t,
                            height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                            kind=kind,
                            ext_start=t * 0.5 if kind == "exterior" else 0.0,
                            ext_end=t * 0.5 if kind == "exterior" else 0.0,
                        )
                    )
                    wall_meta[wid] = run_pair
                run_pair = cur_pair
                run_x0 = xs[ix]

        if run_pair is not None and run_x0 is not None:
            w_idx += 1
            a, b = run_pair
            kind = "exterior" if (a is None or b is None) else "interior"
            t = ext_t if kind == "exterior" else int_t
            if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                t = 0.14
            wid = f"W{w_idx}"
            walls.append(
                WallSegment(
                    id=wid,
                    start=(run_x0, ys[iy]),
                    end=(xs[-1], ys[iy]),
                    thickness=t,
                    height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                    kind=kind,
                    ext_start=t * 0.5 if kind == "exterior" else 0.0,
                    ext_end=t * 0.5 if kind == "exterior" else 0.0,
                )
            )
            wall_meta[wid] = run_pair

    # Vertical boundaries x = xs[ix]
    for ix in range(len(xs)):
        run_pair = None
        run_y0: Optional[float] = None
        for iy in range(ny):
            left = cell_room[iy][ix - 1] if ix > 0 else None
            right = cell_room[iy][ix] if ix < nx else None
            if left == right:
                if run_pair is not None and run_y0 is not None:
                    w_idx += 1
                    a, b = run_pair
                    kind = "exterior" if (a is None or b is None) else "interior"
                    t = ext_t if kind == "exterior" else int_t
                    if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                        t = 0.14
                    wid = f"W{w_idx}"
                    walls.append(
                        WallSegment(
                            id=wid,
                            start=(xs[ix], run_y0),
                            end=(xs[ix], ys[iy]),
                            thickness=t,
                            height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                            kind=kind,
                            ext_start=t * 0.5 if kind == "exterior" else 0.0,
                            ext_end=t * 0.5 if kind == "exterior" else 0.0,
                        )
                    )
                    wall_meta[wid] = run_pair
                    run_pair = None
                    run_y0 = None
                continue

            cur_pair = (left, right)
            if cur_pair != run_pair:
                if run_pair is not None and run_y0 is not None:
                    w_idx += 1
                    a, b = run_pair
                    kind = "exterior" if (a is None or b is None) else "interior"
                    t = ext_t if kind == "exterior" else int_t
                    if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                        t = 0.14
                    wid = f"W{w_idx}"
                    walls.append(
                        WallSegment(
                            id=wid,
                            start=(xs[ix], run_y0),
                            end=(xs[ix], ys[iy]),
                            thickness=t,
                            height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                            kind=kind,
                            ext_start=t * 0.5 if kind == "exterior" else 0.0,
                            ext_end=t * 0.5 if kind == "exterior" else 0.0,
                        )
                    )
                    wall_meta[wid] = run_pair
                run_pair = cur_pair
                run_y0 = ys[iy]

        if run_pair is not None and run_y0 is not None:
            w_idx += 1
            a, b = run_pair
            kind = "exterior" if (a is None or b is None) else "interior"
            t = ext_t if kind == "exterior" else int_t
            if kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony")):
                t = 0.14
            wid = f"W{w_idx}"
            walls.append(
                WallSegment(
                    id=wid,
                    start=(xs[ix], run_y0),
                    end=(xs[ix], ys[-1]),
                    thickness=t,
                    height=1.05 if (kind == "exterior" and ((a and a.type == "balcony") or (b and b.type == "balcony"))) else wall_h,
                    kind=kind,
                    ext_start=t * 0.5 if kind == "exterior" else 0.0,
                    ext_end=t * 0.5 if kind == "exterior" else 0.0,
                )
            )
            wall_meta[wid] = run_pair

    return walls, wall_meta  # type: ignore


def _place_openings(
    walls: List[WallSegment],
    wall_meta: Dict[str, Tuple[Optional[RoomSlot], Optional[RoomSlot]]],
    raw_rooms: List[Tuple[RoomSlot, Tuple[float, float, float, float]]],
    entrance_dir: DirectionType,
    wall_h: float,
) -> List[OpeningSpec]:
    """Automatically place main entrance, interior doors, sliders, garage openings, and exterior windows."""
    openings: List[OpeningSpec] = []
    used_intervals: Dict[str, List[Tuple[float, float]]] = {w.id: [] for w in walls}
    bx0 = min(r[0] for _, r in raw_rooms)
    by0 = min(r[1] for _, r in raw_rooms)
    bx1 = max(r[2] for _, r in raw_rooms)
    by1 = max(r[3] for _, r in raw_rooms)

    def wall_info(w: WallSegment) -> Tuple[bool, float, float, float]:
        horiz = abs(w.start[1] - w.end[1]) < 1e-6
        if horiz:
            return True, w.start[1], min(w.start[0], w.end[0]), max(w.start[0], w.end[0])
        return False, w.start[0], min(w.start[1], w.end[1]), max(w.start[1], w.end[1])

    def try_place_on_wall(w: WallSegment, width: float, margin: float = 0.22) -> Optional[Tuple[float, float]]:
        horiz, coord, wlo, whi = wall_info(w)
        avail = whi - wlo
        if avail < width + 0.16:
            return None
        m_eff = min(margin, (avail - width) * 0.45)
        mid = (wlo + whi) * 0.5
        cand_lo = max(wlo + m_eff, min(whi - m_eff - width, mid - width * 0.5))
        cand_hi = cand_lo + width
        # Check existing intervals; if overlapping try left/right sub-segments
        existing = sorted(used_intervals[w.id])
        if all(cand_hi <= elo - 0.18 or cand_lo >= ehi + 0.18 for elo, ehi in existing):
            used_intervals[w.id].append((cand_lo, cand_hi))
            return round(cand_lo, 3), round(cand_hi, 3)

        # Search free gaps
        pts = [wlo + m_eff]
        for elo, ehi in existing:
            pts.extend([elo - 0.2, ehi + 0.2])
        pts.append(whi - m_eff)
        for i in range(0, len(pts), 2):
            if i + 1 >= len(pts):
                break
            g0, g1 = pts[i], pts[i + 1]
            if g1 - g0 >= width:
                c0 = (g0 + g1 - width) * 0.5
                c1 = c0 + width
                used_intervals[w.id].append((c0, c1))
                return round(c0, 3), round(c1, 3)
        return None

    def make_op(op_id: str, w: WallSegment, typ: str, lo: float, hi: float, sill: float, head: float, hinge: Optional[str] = None, swing: int = 0, is_main: bool = False, connects: Optional[List[str]] = None) -> OpeningSpec:
        horiz, coord, _, _ = wall_info(w)
        c = round((lo + hi) * 0.5, 3)
        pos = (c, coord) if horiz else (coord, c)
        return OpeningSpec(
            id=op_id,
            wall=w.id,
            type=typ,  # type: ignore
            pos=pos,
            lo=lo,
            hi=hi,
            width=round(hi - lo, 3),
            sill=sill,
            head=min(head, wall_h - 0.1),
            hinge=hinge,  # type: ignore
            swing=swing,
            is_main_entrance=is_main,
            connects=connects or [],
        )

    # 1. Main Entrance Door on entrance_direction exterior wall
    def ext_side_score(w: WallSegment, slot: RoomSlot) -> float:
        horiz, coord, wlo, whi = wall_info(w)
        length = whi - wlo
        if length < 1.05:
            return -1e6
        if slot.type in ("bathroom", "utility", "storage", "balcony", "parking", "kitchen"):
            base = -500.0
        elif slot.type in ("foyer", "living_room"):
            base = 450.0
        elif slot.type == "hallway":
            base = 220.0
        elif slot.type == "dining_room":
            base = 120.0
        else:
            base = -150.0

        # Check alignment with entrance_direction
        on_dir = False
        if entrance_dir == "south" and horiz and abs(coord - by0) < 0.05:
            on_dir = True
        elif entrance_dir == "north" and horiz and abs(coord - by1) < 0.05:
            on_dir = True
        elif entrance_dir == "west" and not horiz and abs(coord - bx0) < 0.05:
            on_dir = True
        elif entrance_dir == "east" and not horiz and abs(coord - bx1) < 0.05:
            on_dir = True
        else:
            # Also accept stepped exterior wall facing the entrance direction!
            a, b = wall_meta[w.id]
            if entrance_dir == "south" and horiz and a is None:
                on_dir = True
            elif entrance_dir == "north" and horiz and b is None:
                on_dir = True
            elif entrance_dir == "west" and not horiz and a is None:
                on_dir = True
            elif entrance_dir == "east" and not horiz and b is None:
                on_dir = True
        return base + (1400.0 if on_dir else 0.0) + length

    ext_candidates = []
    for w in walls:
        if w.kind != "exterior":
            continue
        a, b = wall_meta[w.id]
        room = a or b
        if not room:
            continue
        ext_candidates.append((ext_side_score(w, room), w, room))
    ext_candidates.sort(key=lambda x: -x[0])

    main_room: Optional[RoomSlot] = None
    for _, w, room in ext_candidates:
        placed = try_place_on_wall(w, CONCEPTUAL_DEFAULTS["main_door_width_m"])
        if placed:
            a, b = wall_meta[w.id]
            # Swing inward toward interior room
            sw = 1 if a is None else -1
            openings.append(
                make_op(
                    "entry_door",
                    w,
                    "door",
                    placed[0],
                    placed[1],
                    0.0,
                    2.15,
                    hinge="lo",
                    swing=sw,
                    is_main=True,
                    connects=[room.name],
                )
            )
            main_room = room
            break

    # Parking garage door on exterior front if parking exists
    for w in walls:
        if w.kind != "exterior":
            continue
        a, b = wall_meta[w.id]
        room = a or b
        if room and room.type == "parking":
            _, _, wlo, whi = wall_info(w)
            gw = min(2.6, max(1.8, (whi - wlo) * 0.72))
            placed = try_place_on_wall(w, gw, margin=0.25)
            if placed:
                openings.append(make_op(f"garage_{w.id}", w, "garage_door", placed[0], placed[1], 0.0, 2.25, connects=[room.name]))
                break

    # 2. Interior Doors / Openings — Build spanning connectivity tree + semantic doors
    int_walls = [w for w in walls if w.kind == "interior"]

    def pair_priority(a: RoomSlot, b: RoomSlot, wlen: float) -> float:
        types = {a.type, b.type}
        is_pub_hall = "hallway" in types and any(t in types for t in ("living_room", "foyer", "dining_room"))
        min_req = 0.72 if is_pub_hall else 0.84
        if wlen < min_req:
            return -1e6
        if types == {"living_room", "dining_room"}:
            return 1000.0 + wlen
        if is_pub_hall:
            return 980.0 + wlen
        if "foyer" in types and any(t in types for t in ("living_room", "dining_room")):
            return 940.0 + wlen
        if "hallway" in types and any(t in types for t in ("master_bedroom", "bedroom", "bathroom", "study", "utility", "storage")):
            return 900.0 + wlen
        if types == {"master_bedroom", "bathroom"}:
            return 850.0 + wlen
        if types == {"kitchen", "dining_room"} or types == {"kitchen", "living_room"}:
            return 820.0 + wlen
        if "kitchen" in types and any(t in types for t in ("utility", "storage", "hallway")):
            return 800.0 + wlen
        if "bathroom" in types and any(t in types for t in ("balcony", "parking")):
            return -1e6
        if "balcony" in types and any(t in types for t in ("living_room", "master_bedroom", "bedroom", "dining_room", "hallway")):
            return 780.0 + wlen
        if "parking" in types and any(t in types for t in ("foyer", "living_room", "hallway", "utility")):
            return 750.0 + wlen
        # Strongly discourage cutting direct Living Room <-> Bedroom doorways when hallway exists
        has_hall = any(rm.type == "hallway" for rm, _ in raw_rooms)
        if "living_room" in types and any(t in types for t in ("master_bedroom", "bedroom")):
            return (60.0 if has_hall else 420.0) + wlen
        if types == {"master_bedroom", "bedroom"} or types == {"bedroom", "bedroom"}:
            return 40.0 + wlen
        if "bathroom" in types and "kitchen" in types:
            return 10.0 + wlen
        if types == {"bedroom", "bathroom"}:
            return 480.0 + wlen
        if "bathroom" in types and any(t in types for t in ("living_room", "dining_room")):
            return 250.0 + wlen
        return 450.0 + wlen

    # Sort all interior walls by semantic priority
    scored_int: List[Tuple[float, WallSegment, RoomSlot, RoomSlot]] = []
    for w in int_walls:
        a, b = wall_meta[w.id]
        if a and b:
            _, _, wlo, whi = wall_info(w)
            scored_int.append((pair_priority(a, b, whi - wlo), w, a, b))
    scored_int.sort(key=lambda x: -x[0])

    connected: Set[str] = {main_room.name} if main_room else set()
    adj: Dict[str, Set[str]] = {s.name: set() for s in (rm for rm, _ in raw_rooms)}
    door_idx = 0

    def add_interior_connection(w: WallSegment, a: RoomSlot, b: RoomSlot) -> bool:
        nonlocal door_idx
        _, _, wlo, whi = wall_info(w)
        wlen = whi - wlo
        types = {a.type, b.type}

        if types == {"living_room", "dining_room"} or ("foyer" in types and "living_room" in types):
            op_w = min(2.4, max(1.0, wlen * 0.65))
            placed = try_place_on_wall(w, op_w, margin=0.2)
            if placed:
                door_idx += 1
                openings.append(make_op(f"open_{door_idx}", w, "opening", placed[0], placed[1], 0.0, 2.35, connects=[a.name, b.name]))
                return True
        if "hallway" in types and any(t in types for t in ("living_room", "foyer", "dining_room")):
            op_w = min(1.35, max(0.72, wlen - 0.14))
            placed = try_place_on_wall(w, op_w, margin=0.06)
            if placed:
                door_idx += 1
                openings.append(make_op(f"open_{door_idx}", w, "opening", placed[0], placed[1], 0.0, 2.30, connects=[a.name, b.name]))
                return True
        if "balcony" in types:
            op_w = min(2.0, max(0.95, wlen * 0.62))
            placed = try_place_on_wall(w, op_w, margin=0.18)
            if placed:
                door_idx += 1
                openings.append(make_op(f"slider_{door_idx}", w, "slider", placed[0], placed[1], 0.0, 2.25, connects=[a.name, b.name]))
                return True

        target_w = CONCEPTUAL_DEFAULTS["bath_door_width_m"] if "bathroom" in types or "storage" in types or "utility" in types else CONCEPTUAL_DEFAULTS["interior_door_width_m"]
        dw = min(target_w, max(0.68, wlen - 0.24))
        placed = try_place_on_wall(w, dw, margin=0.14)
        if not placed:
            return False
        door_idx += 1
        # Swing into the room being entered (away from hallway/living)
        swing = 1 if a.type in ("hallway", "living_room", "foyer", "dining_room") else -1
        openings.append(
            make_op(
                f"door_{door_idx}",
                w,
                "door",
                placed[0],
                placed[1],
                0.0,
                CONCEPTUAL_DEFAULTS["door_height_m"],
                hinge="lo",
                swing=swing,
                connects=[a.name, b.name],
            )
        )
        return True

    # Phase A: Spanning tree from main entrance prioritizing hallway/public hub connections
    progress = True
    while progress:
        progress = False
        for prio, w, a, b in scored_int:
            if prio < 0:
                continue
            in_a, in_b = a.name in connected, b.name in connected
            if in_a != in_b:
                # Never use bathroom, balcony, or parking as a bridge corridor in Phase A
                src = a if in_a else b
                if src.type in ("bathroom", "balcony", "parking") and prio < 900:
                    continue
                if add_interior_connection(w, a, b):
                    connected.add(a.name)
                    connected.add(b.name)
                    adj[a.name].add(b.name)
                    adj[b.name].add(a.name)
                    progress = True
                    break

    # Phase B: Rescue pass for any remaining rooms (allowing any valid shared wall >= 0.78m)
    all_names = {s.name for s, _ in raw_rooms}
    while all_names - connected:
        added = False
        for _, w, a, b in scored_int:
            in_a, in_b = a.name in connected, b.name in connected
            if in_a != in_b:
                if add_interior_connection(w, a, b):
                    connected.add(a.name)
                    connected.add(b.name)
                    adj[a.name].add(b.name)
                    adj[b.name].add(a.name)
                    added = True
                    break
        if not added:
            break

    # Phase C: Add desirable secondary semantic links (e.g., Dining <-> Kitchen, Master <-> Bath 1, Kitchen <-> Living)
    for prio, w, a, b in scored_int:
        if prio >= 780 and b.name not in adj[a.name]:
            if add_interior_connection(w, a, b):
                adj[a.name].add(b.name)
                adj[b.name].add(a.name)

    # 3. Exterior Windows on exterior walls for every room (skipping balcony parapet & parking)
    win_idx = 0
    for w in walls:
        if w.kind != "exterior":
            continue
        a, b = wall_meta[w.id]
        room = a or b
        if not room or room.type in ("balcony", "parking", "storage", "hallway"):
            continue
        _, _, wlo, whi = wall_info(w)
        wlen = whi - wlo
        if room.type in ("bathroom", "utility"):
            ww = min(0.95, max(0.55, wlen * 0.42))
            sill, head = CONCEPTUAL_DEFAULTS["bath_window_sill_m"], CONCEPTUAL_DEFAULTS["bath_window_head_m"]
        elif room.type == "kitchen":
            ww = min(1.35, max(0.85, wlen * 0.45))
            sill, head = 1.05, 2.15
        else:
            ww = min(2.0, max(1.0, wlen * 0.46))
            sill, head = CONCEPTUAL_DEFAULTS["window_sill_m"], 2.20

        placed = try_place_on_wall(w, ww, margin=0.32)
        if placed:
            win_idx += 1
            openings.append(make_op(f"win_{win_idx}", w, "window", placed[0], placed[1], sill, head, connects=[room.name]))

    return openings


def _generate_fixtures(
    rooms: List[RoomGeometry],
    openings: List[OpeningSpec],
    style_sofa_color: Optional[str],
    style_cabinet_color: Optional[str],
    show_furniture: bool,
) -> List[FixtureSpec]:
    """Place proportional, non-obstructing fixtures inside each room."""
    if not show_furniture:
        return []
    fixtures: List[FixtureSpec] = []
    fid = 0

    def near_door(room_name: str, cx: float, cy: float, pad: float = 0.9) -> bool:
        for op in openings:
            if room_name in op.connects and op.type in ("door", "slider", "opening"):
                if math.hypot(cx - op.pos[0], cy - op.pos[1]) < pad:
                    return True
        return False

    def door_clearance_boxes(room_name: str) -> List[Tuple[float, float, float, float]]:
        boxes: List[Tuple[float, float, float, float]] = []
        for op in openings:
            if room_name not in op.connects or op.type not in ("door", "slider", "opening", "garage_door"):
                continue
            ox, oy = op.pos
            rad = max(0.85, op.width + 0.25)
            boxes.append((ox - rad, oy - rad, ox + rad, oy + rad))
        return boxes

    def box_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
        ix0 = max(a[0], b[0])
        iy0 = max(a[1], b[1])
        ix1 = min(a[2], b[2])
        iy1 = min(a[3], b[3])
        if ix1 <= ix0 or iy1 <= iy0:
            return 0.0
        return (ix1 - ix0) * (iy1 - iy0)

    for r in rooms:
        x0, y0, x1, y1 = r.rect
        w, l = r.width_m, r.length_m
        d_boxes = door_clearance_boxes(r.name)
        if r.type in ("master_bedroom", "bedroom"):
            bw = min(1.90 if r.type == "master_bedroom" else 1.60, w * 0.52, l * 0.52)
            bl = min(2.05, max(1.80, min(w, l) * 0.60))
            candidates: List[Tuple[Tuple[float, float, float, float], Tuple[float, float]]] = []
            # Generate 4 wall-anchored orientations + slight corner shifts to clear ANY door swing
            if w >= bl + 0.55 and l >= bw + 0.3:
                for yf in (0.5, 0.28, 0.72):
                    by = max(y0 + 0.14, min(y1 - 0.14 - bw, y0 + (l - bw) * yf))
                    candidates.append(((round(x0 + 0.12, 3), round(by, 3), round(x0 + 0.12 + bl, 3), round(by + bw, 3)), (1.0, 0.0)))
                    candidates.append(((round(x1 - 0.12 - bl, 3), round(by, 3), round(x1 - 0.12, 3), round(by + bw, 3)), (-1.0, 0.0)))
            if l >= bl + 0.55 and w >= bw + 0.3:
                for xf in (0.5, 0.28, 0.72):
                    bx = max(x0 + 0.14, min(x1 - 0.14 - bw, x0 + (w - bw) * xf))
                    candidates.append(((round(bx, 3), round(y1 - 0.12 - bl, 3), round(bx + bw, 3), round(y1 - 0.12, 3)), (0.0, -1.0)))
                    candidates.append(((round(bx, 3), round(y0 + 0.12, 3), round(bx + bw, 3), round(y0 + 0.12 + bl, 3)), (0.0, 1.0)))

            if not candidates:
                bx = (x0 + x1 - min(bw, w * 0.6)) * 0.5
                by = y1 - 0.10 - min(bl, l * 0.62)
                candidates.append(((round(bx, 3), round(by, 3), round(bx + min(bw, w * 0.6), 3), round(y1 - 0.10, 3)), (0.0, -1.0)))

            def bed_penalty(item: Tuple[Tuple[float, float, float, float], Tuple[float, float]]) -> Tuple[float, float]:
                br, _ = item
                ov = sum(box_overlap(br, db) for db in d_boxes)
                # Slight preference for centering and aligning headboard with longer room dimension
                rcx, rcy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
                bcx, bcy = (br[0] + br[2]) * 0.5, (br[1] + br[3]) * 0.5
                center_d = math.hypot(bcx - rcx, bcy - rcy)
                return (round(ov, 4), center_d)

            rect, facing = min(candidates, key=bed_penalty)
            fid += 1
            fixtures.append(FixtureSpec(id=f"bed_{fid}", type="rect", room=r.name, rect=rect, detail="bed", facing=facing, h=0.52))
            # Nightstands flanking headboard if clear of doors and walls
            ns_sz = 0.42
            if abs(facing[0]) > 0.5:
                nx0, nx1 = (rect[0], rect[0] + ns_sz) if facing[0] > 0 else (rect[2] - ns_sz, rect[2])
                for nsy0, nsy1 in ((rect[1] - ns_sz - 0.08, rect[1] - 0.08), (rect[3] + 0.08, rect[3] + 0.08 + ns_sz)):
                    if nsy0 >= y0 + 0.08 and nsy1 <= y1 - 0.08:
                        nbox = (round(nx0, 3), round(nsy0, 3), round(nx1, 3), round(nsy1, 3))
                        if all(box_overlap(nbox, db) == 0 for db in d_boxes):
                            fid += 1
                            fixtures.append(FixtureSpec(id=f"ns_{fid}", type="rect", room=r.name, rect=nbox, detail="nightstand", h=0.48))
            else:
                ny0, ny1 = (rect[3] - ns_sz, rect[3]) if facing[1] < 0 else (rect[1], rect[1] + ns_sz)
                for nsx0, nsx1 in ((rect[0] - ns_sz - 0.08, rect[0] - 0.08), (rect[2] + 0.08, rect[2] + 0.08 + ns_sz)):
                    if nsx0 >= x0 + 0.08 and nsx1 <= x1 - 0.08:
                        nbox = (round(nsx0, 3), round(ny0, 3), round(nsx1, 3), round(ny1, 3))
                        if all(box_overlap(nbox, db) == 0 for db in d_boxes):
                            fid += 1
                            fixtures.append(FixtureSpec(id=f"ns_{fid}", type="rect", room=r.name, rect=nbox, detail="nightstand", h=0.48))
            # Wardrobe along opposite edge if completely clear of bed & doors
            if w >= 2.9 and l >= 2.9:
                w_cands = []
                if abs(facing[0]) > 0.5:
                    wx0, wx1 = (x1 - 0.58, x1 - 0.08) if facing[0] > 0 else (x0 + 0.08, x0 + 0.58)
                    w_cands = [(wx0, y0 + 0.14, wx1, min(y1 - 0.14, y0 + 1.55)), (wx0, max(y0 + 0.14, y1 - 1.55), wx1, y1 - 0.14)]
                else:
                    wy0, wy1 = (y0 + 0.08, y0 + 0.58) if facing[1] < 0 else (y1 - 0.58, y1 - 0.08)
                    w_cands = [(x0 + 0.14, wy0, min(x1 - 0.14, x0 + 1.55), wy1), (max(x0 + 0.14, x1 - 1.55), wy0, x1 - 0.14, wy1)]
                for wbox in w_cands:
                    wb = tuple(round(v, 3) for v in wbox)
                    if box_overlap(wb, rect) == 0 and all(box_overlap(wb, db) == 0 for db in d_boxes):
                        fid += 1
                        fixtures.append(FixtureSpec(id=f"wardrobe_{fid}", type="rect", room=r.name, rect=wb, detail="shelf", h=2.05))
                        break

        elif r.type == "living_room":
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            sw = min(2.35, w * 0.58)
            sd = 0.88
            # Sofa placed near inner/calm side facing center
            sx0 = round(cx - sw * 0.5, 3)
            sy0 = round(y1 - 0.18 - sd, 3)
            if near_door(r.name, cx, y1 - 0.4, 1.0):
                sy0 = round(y0 + 0.18, 3)
                facing = (0.0, 1.0)
                tv_y0, tv_y1 = round(y1 - 0.48, 3), round(y1 - 0.10, 3)
                cf_y = round(sy0 + sd + 0.65, 3)
            else:
                facing = (0.0, -1.0)
                tv_y0, tv_y1 = round(y0 + 0.10, 3), round(y0 + 0.48, 3)
                cf_y = round(sy0 - 0.65, 3)
            fid += 1
            fixtures.append(
                FixtureSpec(
                    id=f"rug_{fid}",
                    type="rect",
                    room=r.name,
                    rect=(round(cx - sw * 0.65, 3), round(min(sy0, cf_y) - 0.3, 3), round(cx + sw * 0.65, 3), round(max(sy0 + sd, cf_y) + 0.3, 3)),
                    detail="rug",
                    h=0.01,
                )
            )
            fid += 1
            fixtures.append(
                FixtureSpec(
                    id=f"sofa_{fid}",
                    type="rect",
                    room=r.name,
                    rect=(sx0, sy0, round(sx0 + sw, 3), round(sy0 + sd, 3)),
                    detail="sofa",
                    facing=facing,
                    h=0.80,
                    color=style_sofa_color,
                )
            )
            fid += 1
            fixtures.append(
                FixtureSpec(
                    id=f"coffee_{fid}",
                    type="circle",
                    room=r.name,
                    c=(round(cx, 3), cf_y),
                    r=round(min(0.45, min(w, l) * 0.11), 3),
                    detail="coffee",
                    h=0.42,
                )
            )
            if not near_door(r.name, cx, (tv_y0 + tv_y1) * 0.5, 0.9):
                fid += 1
                fixtures.append(
                    FixtureSpec(
                        id=f"tv_{fid}",
                        type="rect",
                        room=r.name,
                        rect=(round(cx - sw * 0.42, 3), tv_y0, round(cx + sw * 0.42, 3), tv_y1),
                        detail="tv_unit",
                        facing=(0.0, -facing[1]),
                        h=0.55,
                    )
                )

        elif r.type == "dining_room":
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            tw = min(1.65, w * 0.52)
            td = min(0.95, l * 0.44)
            fid += 1
            fixtures.append(FixtureSpec(id=f"dining_{fid}", type="rect", room=r.name, rect=(round(cx - tw * 0.5, 3), round(cy - td * 0.5, 3), round(cx + tw * 0.5, 3), round(cy + td * 0.5, 3)), detail="dining", h=0.76))
            for ox in (-tw * 0.28, tw * 0.28):
                for sgn in (-1, 1):
                    fid += 1
                    cy_ch = cy + sgn * (td * 0.5 + 0.22)
                    fixtures.append(FixtureSpec(id=f"chair_{fid}", type="rect", room=r.name, rect=(round(cx + ox - 0.21, 3), round(cy_ch - 0.20, 3), round(cx + ox + 0.21, 3), round(cy_ch + 0.20, 3)), detail="chair", facing=(0.0, float(-sgn)), h=0.82))

        elif r.type == "kitchen":
            cd = 0.62
            # Put counter along edge with fewest doors
            horiz_c = w >= l
            if horiz_c:
                at_top = not near_door(r.name, (x0 + x1) * 0.5, y1 - 0.3, 0.8)
                cy0, cy1 = (y1 - 0.08 - cd, y1 - 0.08) if at_top else (y0 + 0.08, y0 + 0.08 + cd)
                cx0, cx1 = round(x0 + 0.12, 3), round(x1 - 0.78, 3)
                if cx1 > cx0 + 0.9:
                    fid += 1
                    fixtures.append(FixtureSpec(id=f"kcounter_{fid}", type="rect", room=r.name, rect=(cx0, round(cy0, 3), cx1, round(cy1, 3)), detail="counter", h=0.88, color=style_cabinet_color))
                    fid += 1
                    fixtures.append(FixtureSpec(id=f"khob_{fid}", type="rect", room=r.name, rect=(round(cx0 + 0.15, 3), round(cy0 + 0.06, 3), round(cx0 + 0.80, 3), round(cy1 - 0.06, 3)), detail="hob", h=0.90))
                    if cx1 - cx0 >= 1.55:
                        fid += 1
                        fixtures.append(FixtureSpec(id=f"ksink_{fid}", type="rect", room=r.name, rect=(round(cx1 - 0.65, 3), round(cy0 + 0.08, 3), round(cx1 - 0.12, 3), round(cy1 - 0.08, 3)), detail="sink", h=0.89))
                fid += 1
                fixtures.append(FixtureSpec(id=f"fridge_{fid}", type="rect", room=r.name, rect=(round(x1 - 0.72, 3), round(cy0, 3), round(x1 - 0.08, 3), round(cy1, 3)), detail="fridge", h=1.85, label="REF"))
            else:
                at_left = not near_door(r.name, x0 + 0.3, (y0 + y1) * 0.5, 0.8)
                cx0, cx1 = (x0 + 0.08, x0 + 0.08 + cd) if at_left else (x1 - 0.08 - cd, x1 - 0.08)
                cy0, cy1 = round(y0 + 0.12, 3), round(y1 - 0.78, 3)
                if cy1 > cy0 + 0.9:
                    fid += 1
                    fixtures.append(FixtureSpec(id=f"kcounter_{fid}", type="rect", room=r.name, rect=(round(cx0, 3), cy0, round(cx1, 3), cy1), detail="counter", h=0.88, color=style_cabinet_color))
                    fid += 1
                    fixtures.append(FixtureSpec(id=f"khob_{fid}", type="rect", room=r.name, rect=(round(cx0 + 0.06, 3), round(cy0 + 0.15, 3), round(cx1 - 0.06, 3), round(cy0 + 0.80, 3)), detail="hob", h=0.90))
                    if cy1 - cy0 >= 1.50:
                        fid += 1
                        fixtures.append(FixtureSpec(id=f"ksink_{fid}", type="rect", room=r.name, rect=(round(cx0 + 0.08, 3), round(cy1 - 0.68, 3), round(cx1 - 0.08, 3), round(cy1 - 0.12, 3)), detail="sink", h=0.89))
                fid += 1
                fixtures.append(FixtureSpec(id=f"fridge_{fid}", type="rect", room=r.name, rect=(round(cx0, 3), round(y1 - 0.72, 3), round(cx1, 3), round(y1 - 0.08, 3)), detail="fridge", h=1.85, label="REF"))

        elif r.type == "bathroom":
            # WC + vanity + shower zone
            at_top = not near_door(r.name, x0 + 0.35, y1 - 0.35, 0.75)
            vy = y1 - 0.52 if at_top else y0 + 0.08
            fid += 1
            fixtures.append(FixtureSpec(id=f"vanity_{fid}", type="rect", room=r.name, rect=(round(x0 + 0.10, 3), round(vy, 3), round(min(x1 - 0.1, x0 + 0.82), 3), round(vy + 0.44, 3)), detail="vanity", h=0.84))
            fid += 1
            wx0 = round(max(x0 + 0.92, x1 - 0.52), 3)
            fixtures.append(FixtureSpec(id=f"wc_{fid}", type="rect", room=r.name, rect=(wx0, round(vy - 0.12 if not at_top else vy - 0.14, 3), round(x1 - 0.10, 3), round(vy + 0.44, 3)), detail="wc", h=0.44))
            if l >= 2.2:
                sy0, sy1 = (y0 + 0.08, y0 + 0.92) if at_top else (y1 - 0.92, y1 - 0.08)
                if not near_door(r.name, (x0 + x1) * 0.5, (sy0 + sy1) * 0.5, 0.65):
                    fid += 1
                    fixtures.append(FixtureSpec(id=f"tub_{fid}", type="rect", room=r.name, rect=(round(x0 + 0.08, 3), round(sy0, 3), round(min(x1 - 0.08, x0 + 1.55), 3), round(sy1, 3)), detail="tub", h=0.50))

        elif r.type == "utility":
            fid += 1
            fixtures.append(FixtureSpec(id=f"wd_{fid}", type="rect", room=r.name, rect=(round(x0 + 0.1, 3), round(y0 + 0.1, 3), round(min(x1 - 0.1, x0 + 1.25), 3), round(min(y1 - 0.1, y0 + 0.72), 3)), detail="wd", h=0.88))

        elif r.type == "study":
            fid += 1
            fixtures.append(FixtureSpec(id=f"desk_{fid}", type="rect", room=r.name, rect=(round(x0 + 0.15, 3), round(y1 - 0.78, 3), round(min(x1 - 0.15, x0 + 1.55), 3), round(y1 - 0.15, 3)), detail="dining", h=0.75))

        elif r.type == "balcony":
            fid += 1
            fixtures.append(FixtureSpec(id=f"plant_{fid}", type="circle", room=r.name, c=(round(x0 + 0.32, 3), round(y1 - 0.32, 3)), r=0.20, detail="plant", h=0.65))

        elif r.type == "parking":
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            cw = min(1.85, w * 0.65)
            cl = min(4.2, l * 0.78)
            fid += 1
            fixtures.append(FixtureSpec(id=f"car_{fid}", type="rect", room=r.name, rect=(round(cx - cw * 0.5, 3), round(cy - cl * 0.5, 3), round(cx + cw * 0.5, 3), round(cy + cl * 0.5, 3)), detail="car", h=1.42))

    return fixtures


def _score_candidate(
    raw_rooms: List[Tuple[RoomSlot, Tuple[float, float, float, float]]],
    openings: List[OpeningSpec],
    req: HouseRequirements,
) -> float:
    bx0 = min(r[0] for _, r in raw_rooms)
    by0 = min(r[1] for _, r in raw_rooms)
    bx1 = max(r[2] for _, r in raw_rooms)
    by1 = max(r[3] for _, r in raw_rooms)
    cx_b, cy_b = (bx0 + bx1) * 0.5, (by0 + by1) * 0.5
    bw, bl = max(1e-3, bx1 - bx0), max(1e-3, by1 - by0)

    score = 0.0
    main_op = next((o for o in openings if o.is_main_entrance), None)
    main_pos = main_op.pos if main_op else (cx_b, by0)

    # Strictly enforce entrance facing facade (Main Entry matches req.entrance_direction)
    if main_op:
        # Infer exterior side from wall opening axis + swing direction into building
        dx_min, dx_max = abs(main_pos[0] - bx0), abs(main_pos[0] - bx1)
        dy_min, dy_max = abs(main_pos[1] - by0), abs(main_pos[1] - by1)
        cand_dir = min(
            [("west", dx_min), ("east", dx_max), ("south", dy_min), ("north", dy_max)],
            key=lambda kv: kv[1],
        )[0]
        entrance_assumed = any("No entrance direction specified" in a for a in req.assumptions) and any(
            r.placement is not None for r in req.rooms
        )
        if cand_dir == req.entrance_direction:
            score += 120.0 if entrance_assumed else 2500.0
        else:
            score -= 80.0 if entrance_assumed else 4000.0

    for slot, (x0, y0, x1, y1) in raw_rooms:
        rx, ry = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        nx = (rx - bx0) / bw  # 0=west .. 1=east
        ny = (ry - by0) / bl  # 0=south .. 1=north
        rw, rl = x1 - x0, y1 - y0
        asp = max(rw / max(rl, 0.1), rl / max(rw, 0.1))
        if asp > 2.4 and slot.type not in ("hallway", "balcony"):
            score -= (asp - 2.4) * 40.0

        # Directional placement scoring (strongly honor explicit user placement preferences)
        p = slot.placement
        if p == "north":
            score += ny * 380.0 - (140.0 if ny < 0.45 else 0.0)
        elif p == "south":
            score += (1.0 - ny) * 380.0 - (140.0 if ny > 0.55 else 0.0)
        elif p == "east":
            score += nx * 380.0 - (140.0 if nx < 0.45 else 0.0)
        elif p == "west":
            score += (1.0 - nx) * 380.0 - (140.0 if nx > 0.55 else 0.0)
        elif p == "northeast":
            score += (nx + ny) * 320.0 - (160.0 if (nx < 0.45 or ny < 0.45) else 0.0)
        elif p == "northwest":
            score += ((1.0 - nx) + ny) * 320.0 - (160.0 if (nx > 0.55 or ny < 0.45) else 0.0)
        elif p == "southeast":
            score += (nx + (1.0 - ny)) * 320.0 - (160.0 if (nx < 0.45 or ny > 0.55) else 0.0)
        elif p == "southwest":
            score += ((1.0 - nx) + (1.0 - ny)) * 320.0 - (160.0 if (nx > 0.55 or ny > 0.55) else 0.0)
        elif p == "near_entrance":
            d = math.hypot(rx - main_pos[0], ry - main_pos[1])
            score += max(0.0, 260.0 - d * 28.0)

        # Living room near entrance bonus
        if slot.type == "living_room":
            d = math.hypot(rx - main_pos[0], ry - main_pos[1])
            score += max(0.0, 120.0 - d * 15.0)
            if any(o.is_main_entrance and slot.name in o.connects for o in openings):
                score += 120.0

    # Reward windows in habitable rooms
    win_rooms = {c for o in openings if o.type == "window" for c in o.connects}
    for slot, _ in raw_rooms:
        if slot.type in ("living_room", "master_bedroom", "bedroom", "kitchen") and slot.name in win_rooms:
            score += 35.0
    return score


def _assemble_candidate(
    raw_rooms: List[Tuple[RoomSlot, Tuple[float, float, float, float]]],
    req: HouseRequirements,
    generation_id: str,
    variant_idx: int,
    algo_note: str,
) -> Tuple[Optional[HouseLayout], float]:
    wall_h = CONCEPTUAL_DEFAULTS["wall_height_m"]
    # Snap every room coordinate cleanly
    snapped: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []
    for slot, (x0, y0, x1, y1) in raw_rooms:
        snapped.append((slot, (_snap(x0, 0.01), _snap(y0, 0.01), _snap(x1, 0.01), _snap(y1, 0.01))))

    # Center building footprint cleanly inside user's plot Parcel [0..plot_w, 0..plot_l]
    min_x = min(r[0] for _, r in snapped)
    min_y = min(r[1] for _, r in snapped)
    max_x = max(r[2] for _, r in snapped)
    max_y = max(r[3] for _, r in snapped)
    raw_w = max_x - min_x
    raw_l = max_y - min_y
    if raw_w > req.plot.width_m + 0.05 or raw_l > req.plot.length_m + 0.05:
        return None, -1e9
    off_x = round(max(0.0, (req.plot.width_m - raw_w) * 0.5), 3)
    off_y = round(max(0.0, (req.plot.length_m - raw_l) * 0.5), 3)
    norm_rooms: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = [
        (
            s,
            (
                round(r[0] - min_x + off_x, 3),
                round(r[1] - min_y + off_y, 3),
                round(r[2] - min_x + off_x, 3),
                round(r[3] - min_y + off_y, 3),
            ),
        )
        for s, r in snapped
    ]

    bx0 = min(r[0] for _, r in norm_rooms)
    by0 = min(r[1] for _, r in norm_rooms)
    bx1 = max(r[2] for _, r in norm_rooms)
    by1 = max(r[3] for _, r in norm_rooms)
    fw, fl = round(bx1 - bx0, 3), round(by1 - by0, 3)

    if fw > req.plot.width_m + 0.05 or fl > req.plot.length_m + 0.05:
        return None, -1e9

    walls, wall_meta = _build_walls_from_rects(norm_rooms, wall_h)
    openings = _place_openings(walls, wall_meta, norm_rooms, req.entrance_direction, wall_h)

    room_geoms: List[RoomGeometry] = []
    for slot, (x0, y0, x1, y1) in norm_rooms:
        rw, rl = round(x1 - x0, 3), round(y1 - y0, 3)
        area_m2 = round(rw * rl, 2)
        area_sqft = round(area_m2 * (M_TO_FT ** 2), 1)
        room_geoms.append(
            RoomGeometry(
                id=slot.id,
                name=slot.name,
                type=slot.type,
                rect=(x0, y0, x1, y1),
                polygon=_rect_poly(x0, y0, x1, y1),
                width_m=rw,
                length_m=rl,
                area_m2=area_m2,
                area_sqft=area_sqft,
                floor=slot.floor,  # type: ignore
                conditioned=slot.conditioned,
                furnished=slot.type != "hallway",
                label=(round((x0 + x1) * 0.5, 3), round((y0 + y1) * 0.5, 3)),
                dimensions_explicit=slot.explicit,
                requested_width_m=slot.target_w if slot.explicit else None,
                requested_length_m=slot.target_l if slot.explicit else None,
            )
        )

    fixtures = _generate_fixtures(
        room_geoms,
        openings,
        req.style.sofa_color,
        req.style.cabinet_color,
        req.style.show_furniture,
    )
    built_m2 = round(sum(r.area_m2 for r in room_geoms), 2)
    built_sqft = round(built_m2 * (M_TO_FT ** 2), 1)

    actual_entrance_dir = req.entrance_direction
    m_op = next((o for o in openings if o.is_main_entrance), None)
    if m_op:
        actual_entrance_dir = min(
            [
                ("west", abs(m_op.pos[0] - bx0)),
                ("east", abs(m_op.pos[0] - bx1)),
                ("south", abs(m_op.pos[1] - by0)),
                ("north", abs(m_op.pos[1] - by1)),
            ],
            key=lambda kv: kv[1],
        )[0]  # type: ignore

    dummy_report = validate_layout_stub()
    try:
        layout = HouseLayout(
            generation_id=generation_id,
            name=f"{req.house_type} Architectural Plan",
            house_type=req.house_type,
            units=req.plot.unit,
            wall_height_m=wall_h,
            plot_width_m=req.plot.width_m,
            plot_length_m=req.plot.length_m,
            plot_area_m2=req.plot.area_sqm,
            plot_area_sqft=req.plot.area_sqft,
            footprint_bounds_m=(bx0, by0, bx1, by1),
            footprint_width_m=fw,
            footprint_length_m=fl,
            built_up_area_m2=built_m2,
            built_up_area_sqft=built_sqft,
            entrance_direction=actual_entrance_dir,
            variant_index=variant_idx,
            variant_note=algo_note,
            rooms=room_geoms,
            walls=walls,
            openings=openings,
            fixtures=fixtures,
            style=req.style,
            validation=dummy_report,
            assumptions=req.assumptions,
            conflicts=req.conflicts,
            provider_used=req.provider_used,
            layout_algorithm="constraint_zoned_architectural_solver",
        )
    except Exception:
        return None, -1e9

    report = validate_layout(layout, req)
    layout.validation = report
    if not report.valid:
        return None, -1e9

    sc = _score_candidate(norm_rooms, openings, req)
    return layout, sc


def validate_layout_stub():
    from .schema import ValidationReport
    return ValidationReport(valid=True, checks={})


def _pack_two_band_architectural(
    slots: List[RoomSlot],
    W_b: float,
    L_b: float,
    balcony_pos: str = "front",
    kitchen_side: str = "right",
    master_side: str = "left",
) -> List[Tuple[RoomSlot, Tuple[float, float, float, float]]]:
    """
    Build a crisp rectangular 2-band architectural layout inside [0, W_b] x [0, L_b]
    supporting 1BHK..4BHK with central hallway and public/private separation.
    """
    living = [s for s in slots if s.type == "living_room"]
    dining = [s for s in slots if s.type == "dining_room"]
    kitchen = [s for s in slots if s.type == "kitchen"]
    master = [s for s in slots if s.type == "master_bedroom"]
    beds = [s for s in slots if s.type == "bedroom"]
    baths = [s for s in slots if s.type == "bathroom"]
    balconies = [s for s in slots if s.type == "balcony"]
    utils = [s for s in slots if s.type in ("utility", "storage", "study", "foyer")]
    parking = [s for s in slots if s.type == "parking"]

    placed: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []

    # Optional Balcony full/partial strip on top (north in canonical frame) or bottom
    y_min, y_max = 0.0, L_b
    if balconies:
        bal = balconies[0]
        bal_d = min(1.85, max(bal.min_w, L_b * 0.14))
        if balcony_pos == "top":
            # Split top strip: Balcony + part of rear or full width? Wait: split with adjacent room or full span
            placed.append((bal, (0.0, y_max - bal_d, W_b, y_max)))
            y_max -= bal_d
        else:
            placed.append((bal, (0.0, y_min, W_b, y_min + bal_d)))
            y_min += bal_d

    avail_L = y_max - y_min
    public_slots = living + dining + kitchen + parking + [u for u in utils if u.type in ("utility", "foyer")]
    private_slots = master + beds + baths + [u for u in utils if u.type in ("storage", "study")]

    pub_area = sum(max(s.min_area, s.target_w * s.target_l) for s in public_slots)
    priv_area = sum(max(s.min_area, s.target_w * s.target_l) for s in private_slots)

    # For compact 1-bedroom + 1-bathroom layouts, use crisp 2x2 architectural zone grid without empty hallway
    compact_mode = len(master) + len(beds) <= 1 and len(baths) <= 1

    if compact_mode:
        # 2x2 Quadrant Grid: Bottom = Living + Kitchen(+Dining), Top = Bedroom + Bath(+Utility)
        pub_h = max(sum(s.min_l for s in living[:1]), avail_L * pub_area / max(1.0, pub_area + priv_area))
        pub_h = min(avail_L - 2.6, max(2.9, pub_h))
        y_mid = y_min + pub_h

        # Front row (y_min .. y_mid)
        front_left = living
        front_right = dining + kitchen + parking + [u for u in utils if u.type == "foyer"]
        rw = min(3.4, max(2.2, W_b * 0.42)) if front_right else 0.0
        lw = max(2.8, W_b - rw)
        if kitchen_side == "left" and front_right:
            # Kitchen on left, Living on right
            hs = _split_segment_strip(pub_h, [s.target_l for s in front_right], [s.min_w for s in front_right])
            cy = y_min
            for s, h in zip(front_right, hs):
                placed.append((s, (0.0, cy, rw, cy + h)))
                cy += h
            hs2 = _split_segment_strip(pub_h, [s.target_l for s in front_left], [s.min_w for s in front_left])
            cy = y_min
            for s, h in zip(front_left, hs2):
                placed.append((s, (rw, cy, W_b, cy + h)))
                cy += h
        else:
            hs = _split_segment_strip(pub_h, [s.target_l for s in front_left], [s.min_w for s in front_left])
            cy = y_min
            for s, h in zip(front_left, hs):
                placed.append((s, (0.0, cy, lw, cy + h)))
                cy += h
            if front_right:
                hs2 = _split_segment_strip(pub_h, [s.target_l for s in front_right], [s.min_w for s in front_right])
                cy = y_min
                for s, h in zip(front_right, hs2):
                    placed.append((s, (lw, cy, W_b, cy + h)))
                    cy += h

        # Rear row (y_mid .. y_max) — keep bathroom proportional (<= 2.65m wide), expand Bedroom generously
        rear_h = y_max - y_mid
        main_beds = master + beds
        side_wet = baths + [u for u in utils if u.type != "foyer"]
        wet_w = min(2.65, max(1.65, W_b * 0.32)) if side_wet else 0.0
        bed_w = max(2.7, W_b - wet_w)
        if master_side == "right" and side_wet:
            hs = _split_segment_strip(rear_h, [s.target_l for s in side_wet], [s.min_w for s in side_wet])
            cy = y_mid
            for s, h in zip(side_wet, hs):
                placed.append((s, (0.0, cy, wet_w, cy + h)))
                cy += h
            placed.append((main_beds[0], (wet_w, y_mid, W_b, y_max)))
        else:
            placed.append((main_beds[0], (0.0, y_mid, bed_w, y_max)))
            if side_wet:
                hs = _split_segment_strip(rear_h, [s.target_l for s in side_wet], [s.min_w for s in side_wet])
                cy = y_mid
                for s, h in zip(side_wet, hs):
                    placed.append((s, (bed_w, cy, W_b, cy + h)))
                    cy += h
        return placed

    # Standard Corridor-Spine Layout for 2BHK / 3BHK / 4BHK
    pub_h = avail_L * (pub_area / max(1.0, pub_area + priv_area + 4.5))
    pub_h = max(3.2, min(avail_L - 3.2, pub_h))
    y_mid = y_min + pub_h

    # Public band split into columns: [Parking?] | [Living + Dining?] | [Kitchen + Utility?]
    pub_cols: List[List[RoomSlot]] = []
    if parking:
        pub_cols.append(parking)
    pub_cols.append(living + ([d for d in dining] if not kitchen else []))
    if kitchen or dining:
        k_col = dining + kitchen + [u for u in utils if u.type == "utility"]
        pub_cols.append(k_col)
    if kitchen_side == "left" and len(pub_cols) >= 2:
        pub_cols = list(reversed(pub_cols))

    col_weights = [sum(max(s.min_area, s.target_w * s.target_l) for s in col) for col in pub_cols]
    col_mins = [max((s.min_w for s in col), default=2.2) for col in pub_cols]
    col_ws = _split_segment_strip(W_b, col_weights, col_mins)
    cx = 0.0
    for col, cw in zip(pub_cols, col_ws):
        hs = _split_segment_strip(pub_h, [s.target_l for s in col], [s.min_w for s in col])
        cy = y_min
        for s, ch in zip(col, hs):
            placed.append((s, (cx, cy, cx + cw, cy + ch)))
            cy += ch
        cx += cw

    # Private band: Left Wing | Hallway | Right Wing
    priv_h = y_max - y_mid
    hall_w = min(1.40, max(1.12, W_b * 0.14))
    wing_total_w = W_b - hall_w

    left_wing: List[RoomSlot] = []
    right_wing: List[RoomSlot] = []
    # Distribute master + bath 1 on one wing, remaining beds + baths + study/storage on the other
    wing_a = (master[:1] + baths[:1] + beds[1:2] + [u for u in utils if u.type == "storage"])
    wing_b = (beds[:1] + baths[1:] + beds[2:] + [u for u in utils if u.type == "study"])
    if not wing_b:
        # Move one room to wing_b so hallway has rooms on both sides
        if len(wing_a) >= 2:
            wing_b.append(wing_a.pop())

    if master_side == "right":
        left_wing, right_wing = wing_b, wing_a
    else:
        left_wing, right_wing = wing_a, wing_b

    if not left_wing or not right_wing:
        # Single wing + side hallway
        only_wing = left_wing or right_wing
        hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", hall_w, priv_h, 1.0, 1.0, hall_w * priv_h, floor="oak")
        placed.append((hall_slot, (0.0, y_mid, hall_w, y_max)))
        hs = _split_segment_strip(priv_h, [s.target_l for s in only_wing], [s.min_w for s in only_wing])
        cy = y_mid
        for s, ch in zip(only_wing, hs):
            placed.append((s, (hall_w, cy, W_b, cy + ch)))
            cy += ch
    else:
        la = sum(max(s.min_area, s.target_w * s.target_l) for s in left_wing)
        ra = sum(max(s.min_area, s.target_w * s.target_l) for s in right_wing)
        w_left, w_right = _split_segment_strip(
            wing_total_w,
            [la, ra],
            [max(s.min_w for s in left_wing), max(s.min_w for s in right_wing)],
        )
        # Left wing
        hs_l = _split_segment_strip(priv_h, [s.target_l for s in left_wing], [s.min_w for s in left_wing])
        cy = y_mid
        for s, ch in zip(left_wing, hs_l):
            placed.append((s, (0.0, cy, w_left, cy + ch)))
            cy += ch
        # Center hallway
        hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", hall_w, priv_h, 1.0, 1.0, hall_w * priv_h, floor="oak")
        placed.append((hall_slot, (w_left, y_mid, w_left + hall_w, y_max)))
        # Right wing
        hs_r = _split_segment_strip(priv_h, [s.target_l for s in right_wing], [s.min_w for s in right_wing])
        cy = y_mid
        for s, ch in zip(right_wing, hs_r):
            placed.append((s, (w_left + hall_w, cy, W_b, cy + ch)))
            cy += ch

    return placed


def _pack_exact_dimension_layout(
    slots: List[RoomSlot],
    req: HouseRequirements,
    flip_wings: bool = False,
) -> Optional[List[Tuple[RoomSlot, Tuple[float, float, float, float]]]]:
    """
    Pack layouts where one or more rooms have strictly locked explicit dimensions (preferred_width & length).
    Uses a stepped-wing + central-foyer-hallway composition so NO explicit room is ever shrunk or stretched.
    """
    living = [s for s in slots if s.type == "living_room"]
    dining = [s for s in slots if s.type == "dining_room"]
    kitchen = [s for s in slots if s.type == "kitchen"]
    master = [s for s in slots if s.type == "master_bedroom"]
    beds = [s for s in slots if s.type == "bedroom"]
    baths = [s for s in slots if s.type == "bathroom"]
    others = [s for s in slots if s.type in ("balcony", "utility", "storage", "study", "parking", "foyer")]

    pw, pl = req.plot.width_m, req.plot.length_m
    placed: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []

    def dims(s: RoomSlot, prefer_portrait: bool = False) -> Tuple[float, float]:
        w, l = s.target_w, s.target_l
        if prefer_portrait and w > l:
            return l, w
        if not prefer_portrait and l > w and not s.explicit:
            return l, w
        return w, l

    # Determine Wing A (Master + Bath 1) and Wing B (Beds + Bath 2.. + Others)
    hall_w = 1.25
    m_slot = master[0] if master else (beds[0] if beds else None)
    rem_beds = beds if master else beds[1:]

    if not m_slot:
        return None

    mw, ml = dims(m_slot, prefer_portrait=True)
    # Wing A contains m_slot + bath 1 (if available) stacked along Y
    wing_a_w = mw
    wing_a_rooms: List[Tuple[RoomSlot, float, float]] = [(m_slot, wing_a_w, ml)]
    if baths:
        b1 = baths[0]
        bw1 = wing_a_w if not b1.explicit else b1.target_w
        bl1 = max(b1.min_l, 1.85) if not b1.explicit else b1.target_l
        wing_a_rooms.append((b1, min(wing_a_w, bw1), bl1))

    # Wing B width matches explicit bedroom width if present
    if rem_beds:
        b0 = rem_beds[0]
        wing_b_w = b0.target_w if b0.explicit else max(2.9, b0.target_w)
    else:
        wing_b_w = max(2.6, wing_a_w * 0.85)

    wing_b_rooms: List[Tuple[RoomSlot, float, float]] = []
    for rb in rem_beds:
        rw_r = wing_b_w if not rb.explicit else rb.target_w
        rl_r = rb.target_l
        # Allow 90-degree flip if rb.target_l matches wing_b_w better
        if rb.explicit and abs(rb.target_l - wing_b_w) < abs(rb.target_w - wing_b_w):
            rw_r, rl_r = rb.target_l, rb.target_w
        wing_b_rooms.append((rb, min(wing_b_w, rw_r), rl_r))

    for idx_b, b_extra in enumerate(baths[1:]):
        bh_l = max(1.75, b_extra.min_l) if not b_extra.explicit else b_extra.target_l
        bw_r = wing_b_w if not b_extra.explicit else min(wing_b_w, b_extra.target_w)
        # Insert Bath 2 between Bedroom 2 and Bedroom 3 when there are >= 2 beds in wing_b
        if idx_b == 0 and len(wing_b_rooms) >= 2:
            wing_b_rooms.insert(1, (b_extra, bw_r, bh_l))
        else:
            wing_b_rooms.append((b_extra, bw_r, bh_l))

    for ot in others:
        if ot.type in ("utility", "storage", "study"):
            ol = max(ot.min_l, 1.7) if not ot.explicit else ot.target_l
            wing_a_rooms.append((ot, wing_a_w if not ot.explicit else min(wing_a_w, ot.target_w), ol))

    depth_a = sum(h for _, _, h in wing_a_rooms)
    depth_b = sum(h for _, _, h in wing_b_rooms)
    rear_depth = max(depth_a, depth_b, 3.2)

    # Place Public Front Band below (y = 0 .. front_depth) and Private Wings above (y = front_depth .. front_depth + rear_depth)
    liv = living[0]
    lw, ll = (liv.target_w, liv.target_l) if liv.explicit else (max(wing_a_w, 3.8), max(3.6, liv.target_l))
    kit = kitchen[0] if kitchen else None
    kw, kl = (kit.target_w, kit.target_l) if (kit and kit.explicit) else ((wing_b_w, max(2.6, kit.target_l)) if kit else (0.0, 0.0))

    # Front depth = max(ll, kl + dining_depth)
    din = dining[0] if dining else None
    din_h = max(1.9, ll - kl) if (din and kl + 1.8 < ll) else (2.4 if din else 0.0)
    front_depth = max(ll, kl + din_h)

    # Check if horizontal width fits plot; if not, swap orientation later
    x_hall_0 = max(lw, wing_a_w) if not flip_wings else max(kw, wing_b_w)
    x_hall_1 = x_hall_0 + hall_w

    # Front Left: Living (or Kitchen), Center: Foyer, Front Right: Kitchen (+ Dining)
    if not flip_wings:
        # Left = Living + Master Wing, Right = Kitchen + Wing B
        placed.append((liv, (x_hall_0 - lw, front_depth - ll, x_hall_0, front_depth)))
        if front_depth > ll + 0.05:
            # Put Balcony/Porch or shift living to y=0
            pass
        foyer_slot = RoomSlot("foyer_entry", "FOYER", "foyer", hall_w, front_depth, 1.1, 1.2, hall_w * front_depth, floor="oak")
        placed.append((foyer_slot, (x_hall_0, 0.0, x_hall_1, front_depth)))
        if kit:
            placed.append((kit, (x_hall_1, front_depth - kl, x_hall_1 + kw, front_depth)))
        if din:
            placed.append((din, (x_hall_1, front_depth - kl - din_h, x_hall_1 + kw, front_depth - kl)))
        # Rear Hallway aligned with Foyer
        hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", hall_w, rear_depth, 1.1, 1.2, hall_w * rear_depth, floor="oak")
        placed.append((hall_slot, (x_hall_0, front_depth, x_hall_1, front_depth + rear_depth)))
        cy = front_depth
        for s, sw, sh in wing_a_rooms:
            placed.append((s, (x_hall_0 - sw, cy, x_hall_0, cy + sh)))
            cy += sh
        cy = front_depth
        for s, sw, sh in wing_b_rooms:
            placed.append((s, (x_hall_1, cy, x_hall_1 + sw, cy + sh)))
            cy += sh
    else:
        # Left = Kitchen + Wing B, Right = Living + Master Wing
        if kit:
            placed.append((kit, (x_hall_0 - kw, front_depth - kl, x_hall_0, front_depth)))
        if din:
            placed.append((din, (x_hall_0 - kw, front_depth - kl - din_h, x_hall_0, front_depth - kl)))
        foyer_slot = RoomSlot("foyer_entry", "FOYER", "foyer", hall_w, front_depth, 1.1, 1.2, hall_w * front_depth, floor="oak")
        placed.append((foyer_slot, (x_hall_0, 0.0, x_hall_1, front_depth)))
        placed.append((liv, (x_hall_1, front_depth - ll, x_hall_1 + lw, front_depth)))
        hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", hall_w, rear_depth, 1.1, 1.2, hall_w * rear_depth, floor="oak")
        placed.append((hall_slot, (x_hall_0, front_depth, x_hall_1, front_depth + rear_depth)))
        cy = front_depth
        for s, sw, sh in wing_b_rooms:
            placed.append((s, (x_hall_0 - sw, cy, x_hall_0, cy + sh)))
            cy += sh
        cy = front_depth
        for s, sw, sh in wing_a_rooms:
            placed.append((s, (x_hall_1, cy, x_hall_1 + sw, cy + sh)))
            cy += sh

    # Add Balcony / Parking if requested
    bal_slots = [s for s in others if s.type == "balcony"]
    if bal_slots:
        bal = bal_slots[0]
        bx_0 = x_hall_0 - lw if not flip_wings else x_hall_1
        bx_1 = x_hall_0 if not flip_wings else x_hall_1 + lw
        placed.append((bal, (bx_0, front_depth - ll - 1.5, bx_1, front_depth - ll)))

    park_slots = [s for s in others if s.type == "parking"]
    if park_slots:
        pk = park_slots[0]
        if not flip_wings:
            py_top = (front_depth - kl - din_h) if din else ((front_depth - kl) if kit else 0.0)
            px_0 = x_hall_1
            px_1 = x_hall_1 + max(kw, 2.85)
        else:
            py_top = (front_depth - kl - din_h) if din else ((front_depth - kl) if kit else 0.0)
            px_1 = x_hall_0
            px_0 = x_hall_0 - max(kw, 2.85)
        placed.append((pk, (px_0, py_top - 4.6, px_1, py_top)))

    return placed


def _pack_quadrant_columns(
    slots: List[RoomSlot],
    W_b: float,
    L_b: float,
) -> Optional[List[Tuple[RoomSlot, Tuple[float, float, float, float]]]]:
    """
    Pack 2BHK/3BHK/4BHK layouts using 3 vertical strips (West Wing | Center Spine | East Wing)
    so independent South/North + West/East room placements (e.g., Master SW + Kitchen SE + Balcony N)
    can all be satisfied simultaneously without gaps or overlaps.
    """
    living = [s for s in slots if s.type == "living_room"]
    master = [s for s in slots if s.type == "master_bedroom"]
    kitchen = [s for s in slots if s.type == "kitchen"]
    balconies = [s for s in slots if s.type == "balcony"]
    baths = [s for s in slots if s.type == "bathroom"]
    beds = [s for s in slots if s.type == "bedroom"]
    others = [s for s in slots if s.type in ("dining_room", "utility", "storage", "study", "foyer", "parking")]

    if not living or not (master or beds) or not kitchen:
        return None
    if len(slots) < 4:
        return None

    def x_pref(s: RoomSlot) -> int:
        if s.placement in ("west", "northwest", "southwest"):
            return -1
        if s.placement in ("east", "northeast", "southeast"):
            return 1
        return 0

    def y_pref(s: RoomSlot) -> int:
        if s.placement in ("south", "southeast", "southwest"):
            return -1
        if s.placement in ("north", "northeast", "northwest"):
            return 1
        return 0

    west_col: List[RoomSlot] = []
    east_col: List[RoomSlot] = []

    # Assign Master & Kitchen to preferred E/W strip
    for s in master + kitchen:
        xp = x_pref(s)
        if xp < 0:
            west_col.append(s)
        elif xp > 0:
            east_col.append(s)
        elif s.type == "master_bedroom":
            west_col.append(s)
        else:
            east_col.append(s)

    # Distribute remaining bedrooms, bathrooms, and auxiliary rooms cleanly across West & East strips
    for s in beds + baths + others:
        xp = x_pref(s)
        if xp < 0:
            west_col.append(s)
        elif xp > 0:
            east_col.append(s)
        elif len(west_col) <= len(east_col):
            west_col.append(s)
        else:
            east_col.append(s)

    # Sort each outer strip strictly South (-1) -> Mid (0) -> North (+1)
    def col_sort_key(s: RoomSlot) -> Tuple[int, float]:
        # Push bathrooms slightly inward between South and North bedrooms when unplaced
        yp = y_pref(s)
        if yp != 0:
            return (yp, 0.0)
        return (0, 1.0 if s.type == "bathroom" else 0.5)

    west_col.sort(key=col_sort_key)
    east_col.sort(key=col_sort_key)

    if not west_col or not east_col:
        return None

    # Center strip contains Living + Hallway (+ Balcony if present)
    w_w_min = max(s.min_w for s in west_col)
    w_e_min = max(s.min_w for s in east_col)
    w_liv = max(living[0].min_w, min(W_b * 0.40, living[0].target_w, W_b - w_w_min - w_e_min))
    w_rem = W_b - w_liv
    if w_rem < w_w_min + w_e_min - 0.05:
        return None
    w_w, w_e = _split_segment_strip(
        w_rem,
        [sum(s.target_w * s.target_l for s in west_col), sum(s.target_w * s.target_l for s in east_col)],
        [w_w_min, w_e_min],
    )
    if w_w < w_w_min - 0.1 or w_e < w_e_min - 0.1:
        return None

    x1 = w_w
    x2 = w_w + w_liv

    placed: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []

    # West strip
    hs_w = _split_segment_strip(L_b, [max(s.min_l, s.target_l) for s in west_col], [s.min_w for s in west_col])
    cy = 0.0
    for s, h in zip(west_col, hs_w):
        placed.append((s, (0.0, cy, x1, cy + h)))
        cy += h

    # Center strip: North/South balcony + Living Room + connecting Hallway
    bal_h = min(2.0, max(1.35, balconies[0].target_w)) if balconies else 0.0
    bal_north = True if not balconies or y_pref(balconies[0]) >= 0 else False
    avail_c = L_b - bal_h
    if avail_c < 3.6:
        return None
    liv_h = max(3.3, min(avail_c - 1.35, max(living[0].target_l, avail_c * 0.62)))
    hall_h = avail_c - liv_h
    if hall_h < 1.2:
        hall_h = 0.0
        liv_h = avail_c

    y_c0, y_c1 = 0.0, L_b
    if balconies:
        if bal_north:
            placed.append((balconies[0], (x1, L_b - bal_h, x2, L_b)))
            y_c1 = L_b - bal_h
        else:
            placed.append((balconies[0], (x1, 0.0, x2, bal_h)))
            y_c0 = bal_h

    # Living placed toward South (or North if balcony is South & Living wants away, usually South/Entrance)
    if bal_north:
        placed.append((living[0], (x1, y_c0, x2, y_c0 + liv_h)))
        if hall_h >= 1.2:
            hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", w_liv, hall_h, 1.1, 1.1, w_liv * hall_h, floor="oak")
            placed.append((hall_slot, (x1, y_c0 + liv_h, x2, y_c1)))
    else:
        placed.append((living[0], (x1, y_c1 - liv_h, x2, y_c1)))
        if hall_h >= 1.2:
            hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", w_liv, hall_h, 1.1, 1.1, w_liv * hall_h, floor="oak")
            placed.append((hall_slot, (x1, y_c0, x2, y_c1 - liv_h)))

    # East strip
    hs_e = _split_segment_strip(L_b, [max(s.min_l, s.target_l) for s in east_col], [s.min_w for s in east_col])
    cy = 0.0
    for s, h in zip(east_col, hs_e):
        placed.append((s, (x2, cy, W_b, cy + h)))
        cy += h

    return placed


def _pack_side_promenade_layout(
    slots: List[RoomSlot],
    W_b: float,
    L_b: float,
    promenade_side: str = "right",
) -> Optional[List[Tuple[RoomSlot, Tuple[float, float, float, float]]]]:
    """
    Architectural Concept 2: Asymmetric Side-Promenade Layout.
    Entire one side runs Living + Dining + Kitchen (+ Balcony) along an open promenade,
    while the opposite side stacks private Bedrooms + Bathrooms (+ Hallway when >= 2 beds).
    """
    living = [s for s in slots if s.type == "living_room"]
    dining = [s for s in slots if s.type == "dining_room"]
    kitchen = [s for s in slots if s.type == "kitchen"]
    master = [s for s in slots if s.type == "master_bedroom"]
    beds = [s for s in slots if s.type == "bedroom"]
    baths = [s for s in slots if s.type == "bathroom"]
    balconies = [s for s in slots if s.type == "balcony"]
    others = [s for s in slots if s.type in ("utility", "storage", "study", "foyer", "parking")]

    if not living or not (master or beds):
        return None

    pub_stack = dining + living + kitchen + balconies + [u for u in others if u.type in ("utility", "foyer", "parking")]
    priv_rooms = master + beds + baths + [u for u in others if u.type in ("storage", "study")]
    if not priv_rooms:
        return None

    need_hall = len(master) + len(beds) >= 2 or len(priv_rooms) >= 3
    hall_w = 1.22 if need_hall else 0.0
    pub_min = max((s.min_w for s in pub_stack), default=2.8)
    priv_min = max((s.min_w for s in priv_rooms), default=2.6)
    if W_b < pub_min + hall_w + priv_min - 0.05:
        return None

    pub_w, priv_w = _split_segment_strip(
        W_b - hall_w,
        [max(4.5, sum(s.target_w * s.target_l for s in pub_stack) / L_b), max(3.5, sum(s.target_w * s.target_l for s in priv_rooms) / L_b)],
        [pub_min, priv_min],
    )

    placed: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []
    if promenade_side == "right":
        px0, px1 = W_b - pub_w, W_b
        hx0, hx1 = priv_w, priv_w + hall_w
        rx0, rx1 = 0.0, priv_w
    else:
        px0, px1 = 0.0, pub_w
        hx0, hx1 = pub_w, pub_w + hall_w
        rx0, rx1 = pub_w + hall_w, W_b

    # Stack public promenade bottom -> top with Dining/Kitchen/Living order
    hs_pub = _split_segment_strip(L_b, [max(s.min_l, s.target_l) for s in pub_stack], [s.min_w for s in pub_stack])
    cy = 0.0
    for s, h in zip(pub_stack, hs_pub):
        placed.append((s, (px0, cy, px1, cy + h)))
        cy += h

    if need_hall:
        hall_slot = RoomSlot("hallway_1", "HALLWAY", "hallway", hall_w, L_b, 1.0, 1.0, hall_w * L_b, floor="oak")
        placed.append((hall_slot, (hx0, 0.0, hx1, L_b)))

    # Order private side cleanly: Master -> Bath 1 -> Bed 2 -> Bath 2 -> extra
    ordered_priv: List[RoomSlot] = []
    if master:
        ordered_priv.append(master[0])
    if baths:
        ordered_priv.append(baths[0])
    for i, b in enumerate(beds):
        ordered_priv.append(b)
        if i + 1 < len(baths):
            ordered_priv.append(baths[i + 1])
    for extra in baths[max(1, len(beds) + 1):] + [u for u in others if u.type in ("storage", "study")]:
        ordered_priv.append(extra)

    hs_priv = _split_segment_strip(L_b, [max(s.min_l, s.target_l) for s in ordered_priv], [s.min_w for s in ordered_priv])
    cy = 0.0
    for s, h in zip(ordered_priv, hs_priv):
        placed.append((s, (rx0, cy, rx1, cy + h)))
        cy += h

    return placed


def _pack_split_suite_hub(
    slots: List[RoomSlot],
    W_b: float,
    L_b: float,
) -> Optional[List[Tuple[RoomSlot, Tuple[float, float, float, float]]]]:
    """
    Architectural Concept 3: Luxury Split-Bedroom Central Hub Plan.
    Central Great Room (Living + Kitchen + Dining) separates Master Suite Band (one end)
    from Secondary Bedroom Wing (opposite end), eliminating long corridors.
    """
    living = [s for s in slots if s.type == "living_room"]
    dining = [s for s in slots if s.type == "dining_room"]
    kitchen = [s for s in slots if s.type == "kitchen"]
    master = [s for s in slots if s.type == "master_bedroom"]
    beds = [s for s in slots if s.type == "bedroom"]
    baths = [s for s in slots if s.type == "bathroom"]
    balconies = [s for s in slots if s.type == "balcony"]
    others = [s for s in slots if s.type in ("utility", "storage", "study", "foyer", "parking")]

    if not living or not master or not beds:
        return None

    band_south = [master[0]] + (baths[:1])
    band_north = list(beds) + baths[1:] + [u for u in others if u.type in ("study", "storage")]
    band_mid_side = kitchen + dining + balconies + [u for u in others if u.type in ("utility", "foyer", "parking")]

    min_s = max((s.min_w for s in band_south), default=2.9)
    min_m = max(living[0].min_l, 3.3)
    min_n = max((s.min_w for s in band_north), default=2.7)
    if L_b < min_s + min_m + min_n - 0.05:
        return None

    hs = _split_segment_strip(
        L_b,
        [sum(s.target_w * s.target_l for s in band_south) / W_b, max(4.2, living[0].target_l), sum(s.target_w * s.target_l for s in band_north) / W_b],
        [min_s, min_m, min_n],
    )
    h_s, h_m, h_n = hs[0], hs[1], hs[2]
    y1 = h_s
    y2 = h_s + h_m

    placed: List[Tuple[RoomSlot, Tuple[float, float, float, float]]] = []

    # South Master Suite Band
    ws_s = _split_segment_strip(W_b, [s.target_w * s.target_l for s in band_south], [s.min_w for s in band_south])
    cx = 0.0
    for s, w in zip(band_south, ws_s):
        placed.append((s, (cx, 0.0, cx + w, y1)))
        cx += w

    # Middle Great-Room Hub Band: Living (spanning 58-65%) + Kitchen/Dining/Balcony column
    if band_mid_side:
        side_min = max(s.min_w for s in band_mid_side)
        w_liv, w_side = _split_segment_strip(
            W_b,
            [living[0].target_w * living[0].target_l, sum(s.target_w * s.target_l for s in band_mid_side)],
            [living[0].min_w, side_min],
        )
        placed.append((living[0], (0.0, y1, w_liv, y2)))
        hs_side = _split_segment_strip(h_m, [max(s.min_l, s.target_l) for s in band_mid_side], [s.min_w for s in band_mid_side])
        cy = y1
        for s, ch in zip(band_mid_side, hs_side):
            placed.append((s, (w_liv, cy, W_b, cy + ch)))
            cy += ch
    else:
        placed.append((living[0], (0.0, y1, W_b, y2)))

    # North Secondary Wing Band
    ws_n = _split_segment_strip(W_b, [s.target_w * s.target_l for s in band_north], [s.min_w for s in band_north])
    cx = 0.0
    for s, w in zip(band_north, ws_n):
        placed.append((s, (cx, y2, cx + w, L_b)))
        cx += w

    return placed


def _layout_centroid_distance(a: HouseLayout, b: HouseLayout) -> float:
    """Measure normalized room-rearrangement distance between two layouts (meters per shared room)."""
    map_a = {r.name: r.label for r in a.rooms}
    map_b = {r.name: r.label for r in b.rooms}
    shared = set(map_a) & set(map_b)
    if not shared:
        return 99.0
    return sum(math.hypot(map_a[n][0] - map_b[n][0], map_a[n][1] - map_b[n][1]) for n in shared) / len(shared)


def _concept_label(tag: str) -> str:
    if tag.startswith("zoned"):
        return "Classic Front-Public / Rear-Private Zoned Plan"
    if tag.startswith("promenade"):
        return "Open Side-Promenade Gallery Plan"
    if tag.startswith("splithub"):
        return "Split-Bedroom Central Great-Room Plan"
    if tag.startswith("quadrant"):
        return "Three-Column Courtyard Wing Plan"
    if tag.startswith("exact"):
        return "Stepped-Wing Exact Dimensions Plan"
    return tag


def generate_layout(req: HouseRequirements, generation_id: str, variant_index: int = 0) -> HouseLayout:
    """Generate, validate, and rank candidate architectural layouts for the given requirements."""
    slots = _expand_room_slots(req)
    _check_feasibility(slots, req)

    pw, pl = req.plot.width_m, req.plot.length_m
    has_explicit = any(s.explicit for s in slots)

    # Fill user's specified plot cleanly with proportional perimeter architectural setbacks (~3-6%)
    ideal_m2 = sum(max(s.min_area, s.target_w * s.target_l) for s in slots) + (5.5 if len(slots) >= 4 else 0.0)
    plot_m2 = pw * pl
    if not has_explicit:
        if plot_m2 <= 240.0:
            # Standard urban/suburban plots (20x30, 30x40, 40x60): utilize ~84-90% evenly across plot
            W_b = round(pw * 0.93, 2)
            L_b = round(pl * 0.92, 2)
        else:
            max_target = max(ideal_m2 * 1.45, plot_m2 * 0.72)
            sc = math.sqrt(max_target / plot_m2)
            W_b = round(min(pw * 0.94, pw * sc), 2)
            L_b = round(min(pl * 0.94, pl * sc), 2)
    elif ideal_m2 < plot_m2 * 0.68:
        target_area = min(plot_m2 * 0.85, max(ideal_m2 * 1.15, ideal_m2 + 8.0))
        scale = math.sqrt(target_area / plot_m2)
        W_b = max(min(pw, max(5.2, pw * scale)), min(pw, 5.5))
        L_b = max(min(pl, max(6.2, pl * scale)), min(pl, 6.5))
    else:
        W_b = pw * 0.95
        L_b = pl * 0.95

    raw_candidates: List[Tuple[str, List[Tuple[RoomSlot, Tuple[float, float, float, float]]]]] = []

    if has_explicit:
        for fw in (False, True):
            ex = _pack_exact_dimension_layout(slots, req, flip_wings=fw)
            if ex:
                ex_w = max(r[2] for _, r in ex) - min(r[0] for _, r in ex)
                ex_l = max(r[3] for _, r in ex) - min(r[1] for _, r in ex)
                for op in ("id", "flip_x", "flip_y", "rot_180", "rot_90_cw", "rot_90_ccw"):
                    t_ex = [(s, _transform_rect(r, ex_w, ex_l, op)) for s, r in ex]
                    raw_candidates.append((f"exact_wing_{fw}_{op}", t_ex))

    # Generate multi-archetype parametric candidates across orientations and wing flips
    footprint_scales = [(W_b, L_b)]
    if ideal_m2 < plot_m2 * 0.68:
        footprint_scales.append((min(pw * 0.92, W_b * 1.12), min(pl * 0.92, L_b * 1.12)))
    if (pw * 0.94, pl * 0.94) not in footprint_scales:
        footprint_scales.append((pw * 0.94, min(pl * 0.94, max(L_b, pl * 0.86))))

    for fw, fl in footprint_scales:
        for bpos in ("front", "top"):
            for kside in ("right", "left"):
                for mside in ("left", "right"):
                    pts = _pack_two_band_architectural(slots, fw, fl, balcony_pos=bpos, kitchen_side=kside, master_side=mside)
                    for op in ("id", "flip_x", "flip_y", "rot_180", "rot_90_cw", "rot_90_ccw"):
                        t_pts = [(s, _transform_rect(r, fw, fl, op)) for s, r in pts]
                        raw_candidates.append((f"zoned_{bpos}_{kside}_{mside}_{op}", t_pts))

        q_pts = _pack_quadrant_columns(slots, fw, fl)
        if q_pts:
            for op in ("id", "flip_x", "flip_y", "rot_180", "rot_90_cw", "rot_90_ccw"):
                raw_candidates.append((f"quadrant_cols_{op}", [(s, _transform_rect(r, fw, fl, op)) for s, r in q_pts]))

        for pside in ("right", "left"):
            p_pts = _pack_side_promenade_layout(slots, fw, fl, promenade_side=pside)
            if p_pts:
                for op in ("id", "flip_y", "rot_90_cw", "rot_90_ccw"):
                    raw_candidates.append((f"promenade_{pside}_{op}", [(s, _transform_rect(r, fw, fl, op)) for s, r in p_pts]))

        sh_pts = _pack_split_suite_hub(slots, fw, fl)
        if sh_pts:
            for op in ("id", "flip_x", "flip_y", "rot_90_cw", "rot_90_ccw"):
                raw_candidates.append((f"splithub_{op}", [(s, _transform_rect(r, fw, fl, op)) for s, r in sh_pts]))

    valid_layouts: List[Tuple[float, str, HouseLayout]] = []
    seen_signatures: Set[str] = set()

    for tag, cand in raw_candidates:
        layout, score = _assemble_candidate(cand, req, generation_id, variant_index, tag)
        if layout is None:
            continue
        # Fingerprint geometry so Regenerate actually changes spatial arrangement
        sig = "|".join(f"{r.name}:{round(r.rect[0],1)},{round(r.rect[1],1)},{round(r.rect[2],1)},{round(r.rect[3],1)}" for r in sorted(layout.rooms, key=lambda x: x.name))
        if sig in seen_signatures:
            continue
        seen_signatures.add(sig)
        valid_layouts.append((score, tag, layout))

    if not valid_layouts:
        raise LayoutInfeasibleError(
            f"Unable to pack all requested rooms cleanly inside the {req.plot.width:g}×{req.plot.length:g} {req.plot.unit} plot while preserving minimum room dimensions and corridor accessibility.",
            suggestions=[
                "Increase the plot width or length.",
                "Relax explicit room dimension constraints or remove auxiliary rooms.",
            ],
        )

    valid_layouts.sort(key=lambda x: -x[0])
    # Filter to entrance-compliant high-quality candidates first, then pick structurally DIVERSE architectural concepts
    best_score = valid_layouts[0][0]
    eligible = [item for item in valid_layouts if item[0] >= best_score - 1200.0]
    if not eligible:
        eligible = valid_layouts[:12]

    def family_of(t: str) -> str:
        return t.split("_")[0]

    pool: List[Tuple[float, str, HouseLayout]] = [eligible[0]]
    used_families = {family_of(eligible[0][1])}

    # First pass: take top representative from EVERY genuinely distinct architectural concept family
    for sc, tag, lay in eligible[1:]:
        fam = family_of(tag)
        if fam in used_families:
            continue
        if all(_layout_centroid_distance(lay, p[2]) >= 1.15 for p in pool):
            pool.append((sc, tag, lay))
            used_families.add(fam)
            if len(pool) >= 6:
                break

    # Second pass: add maximally different spatial arrangements (>= 1.65m avg room relocation) up to 6 ideas
    for sc, tag, lay in eligible[1:]:
        if len(pool) >= 6:
            break
        if any(p[1] == tag for p in pool):
            continue
        if all(_layout_centroid_distance(lay, p[2]) >= 1.65 for p in pool):
            pool.append((sc, tag, lay))

    # Gentle fallback if constraints are extremely tight (e.g., strict explicit room dimensions on small plot)
    if len(pool) < 2 and len(eligible) > 1:
        for item in eligible[1:]:
            if not any(p[1] == item[1] for p in pool) and _layout_centroid_distance(item[2], pool[0][2]) >= 0.45:
                pool.append(item)
                if len(pool) >= 4:
                    break

    chosen_idx = variant_index % len(pool)
    _, chosen_tag, chosen_layout = pool[chosen_idx]
    chosen_layout.variant_index = chosen_idx
    if len(pool) <= 1 and variant_index > 0:
        chosen_layout.variant_note = "Current strict plot/dimension constraints allow only one optimal layout."
    else:
        chosen_layout.variant_note = f"Concept {chosen_idx + 1} of {len(pool)}: {_concept_label(chosen_tag)}"

    logger.info(
        "Generated %s layout %s (%s): %d rooms, %d walls, %d openings, built=%.1f m2",
        chosen_layout.house_type,
        generation_id,
        chosen_layout.variant_note,
        len(chosen_layout.rooms),
        len(chosen_layout.walls),
        len(chosen_layout.openings),
        chosen_layout.built_up_area_m2,
    )
    return chosen_layout
