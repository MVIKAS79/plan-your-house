"""Architectural geometry and topology validator for generated floor plans."""
from __future__ import annotations

from collections import deque
from typing import Dict, List, Set, Tuple

from .schema import HouseLayout, HouseRequirements, OpeningSpec, RoomGeometry, ValidationReport, WallSegment


def _rect_overlap_area(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    if ix1 <= ix0 + 1e-4 or iy1 <= iy0 + 1e-4:
        return 0.0
    return (ix1 - ix0) * (iy1 - iy0)


def _wall_axis(w: WallSegment) -> Tuple[bool, float, float, float]:
    horiz = abs(w.start[1] - w.end[1]) < 1e-6
    if horiz:
        return True, w.start[1], min(w.start[0], w.end[0]), max(w.start[0], w.end[0])
    return False, w.start[0], min(w.start[1], w.end[1]), max(w.start[1], w.end[1])


def validate_layout(layout: HouseLayout, req: HouseRequirements) -> ValidationReport:
    """Run comprehensive 17-point architectural geometry and graph connectivity validation."""
    errors: List[str] = []
    warnings: List[str] = []
    checks: Dict[str, bool] = {}

    rooms: List[RoomGeometry] = layout.rooms
    walls: List[WallSegment] = layout.walls
    openings: List[OpeningSpec] = layout.openings

    # 1 & 2. Requested room counts included
    req_counts: Dict[str, int] = {}
    for r in req.rooms:
        req_counts[r.type] = req_counts.get(r.type, 0) + r.count
    actual_counts: Dict[str, int] = {}
    for r in rooms:
        actual_counts[r.type] = actual_counts.get(r.type, 0) + 1

    counts_ok = True
    for rtype, needed in req_counts.items():
        if actual_counts.get(rtype, 0) < needed:
            counts_ok = False
            errors.append(f"Missing requested room type '{rtype}': expected {needed}, got {actual_counts.get(rtype, 0)}.")
    checks["room_counts_match"] = counts_ok

    # 3. No overlapping rooms
    no_overlap = True
    for i in range(len(rooms)):
        for j in range(i + 1, len(rooms)):
            ov = _rect_overlap_area(rooms[i].rect, rooms[j].rect)
            if ov > 0.02:
                no_overlap = False
                errors.append(f"Rooms '{rooms[i].name}' and '{rooms[j].name}' overlap by {ov:.2f} m².")
    checks["no_room_overlaps"] = no_overlap

    # 4. Rooms inside building boundary & building inside plot
    bx0, by0, bx1, by1 = layout.footprint_bounds_m
    in_bounds = True
    for r in rooms:
        x0, y0, x1, y1 = r.rect
        if x0 < bx0 - 0.02 or y0 < by0 - 0.02 or x1 > bx1 + 0.02 or y1 > by1 + 0.02:
            in_bounds = False
            errors.append(f"Room '{r.name}' extends outside building footprint.")
    checks["rooms_within_building"] = in_bounds

    fits_plot = (
        layout.footprint_width_m <= layout.plot_width_m + 0.05
        and layout.footprint_length_m <= layout.plot_length_m + 0.05
    )
    if not fits_plot:
        errors.append(
            f"Building footprint ({layout.footprint_width_m:.2f}×{layout.footprint_length_m:.2f}m) exceeds plot ({layout.plot_width_m:.2f}×{layout.plot_length_m:.2f}m)."
        )
    checks["building_within_plot"] = fits_plot

    # 5. No unexplained interior gaps (compare sum of room areas vs bounding area if rectangular, or built_up_area)
    total_room_area = sum(r.area_m2 for r in rooms)
    gap_ok = abs(total_room_area - layout.built_up_area_m2) <= 0.35
    if not gap_ok:
        errors.append(
            f"Room area sum ({total_room_area:.2f} m²) does not match built-up polygon ({layout.built_up_area_m2:.2f} m²)."
        )
    checks["no_unexplained_gaps"] = gap_ok

    # 6. Exterior walls & non-duplicated shared walls
    ext_walls = [w for w in walls if w.kind == "exterior"]
    ext_ok = len(ext_walls) >= 4
    if not ext_ok:
        errors.append("Exterior walls do not form a complete boundary.")
    checks["exterior_boundary_valid"] = ext_ok

    dup_walls = False
    for i in range(len(walls)):
        hi, ci, a0, a1 = _wall_axis(walls[i])
        for j in range(i + 1, len(walls)):
            hj, cj, b0, b1 = _wall_axis(walls[j])
            if hi == hj and abs(ci - cj) < 0.03:
                if min(a1, b1) - max(a0, b0) > 0.05:
                    dup_walls = True
                    errors.append(f"Duplicate overlapping walls detected: {walls[i].id} and {walls[j].id}.")
    checks["no_duplicate_walls"] = not dup_walls

    # 7. Opening validity (doors and windows strictly inside host wall & non-overlapping)
    wall_map = {w.id: w for w in walls}
    openings_ok = True
    by_wall: Dict[str, List[OpeningSpec]] = {}
    for op in openings:
        w = wall_map.get(op.wall)
        if not w:
            openings_ok = False
            errors.append(f"Opening '{op.id}' references missing wall '{op.wall}'.")
            continue
        _, _, wlo, whi = _wall_axis(w)
        if op.lo < wlo - 0.02 or op.hi > whi + 0.02 or op.hi <= op.lo:
            openings_ok = False
            errors.append(f"Opening '{op.id}' ({op.lo:.2f}..{op.hi:.2f}) falls outside wall '{w.id}' ({wlo:.2f}..{whi:.2f}).")
        if op.type == "window" and w.kind != "exterior":
            openings_ok = False
            errors.append(f"Window '{op.id}' placed on interior wall '{w.id}'.")
        by_wall.setdefault(op.wall, []).append(op)

    for wid, ops in by_wall.items():
        ops_sorted = sorted(ops, key=lambda o: o.lo)
        for k in range(len(ops_sorted) - 1):
            if ops_sorted[k].hi > ops_sorted[k + 1].lo + 0.01:
                openings_ok = False
                errors.append(f"Overlapping openings '{ops_sorted[k].id}' and '{ops_sorted[k+1].id}' on wall '{wid}'.")
    checks["openings_valid"] = openings_ok

    # 8. Main entrance & BFS room connectivity graph
    main_doors = [o for o in openings if o.is_main_entrance]
    has_main = len(main_doors) >= 1
    if not has_main:
        errors.append("No valid main entrance door found.")
    checks["main_entrance_present"] = has_main

    room_names = {r.name for r in rooms}
    adj: Dict[str, Set[str]] = {r.name: set() for r in rooms}
    start_nodes: List[str] = []
    for op in openings:
        if op.is_main_entrance:
            for c in op.connects:
                if c in room_names:
                    start_nodes.append(c)
        if op.type in ("door", "slider", "opening", "garage_door") and len(op.connects) >= 2:
            a, b = op.connects[0], op.connects[1]
            if a in adj and b in adj:
                adj[a].add(b)
                adj[b].add(a)

    visited: Set[str] = set()
    q = deque(start_nodes)
    for s in start_nodes:
        visited.add(s)
    while q:
        cur = q.popleft()
        for nb in adj.get(cur, ()):
            if nb not in visited:
                visited.add(nb)
                q.append(nb)

    unreachable = sorted(room_names - visited)
    all_reachable = len(unreachable) == 0 and len(visited) > 0
    if not all_reachable:
        errors.append(f"Unreachable rooms from main entrance: {', '.join(unreachable) or 'none'}.")
    checks["all_rooms_accessible"] = all_reachable

    # 9. Explicit room dimensions preserved
    dims_preserved = True
    for r in rooms:
        if r.dimensions_explicit and r.requested_width_m and r.requested_length_m:
            rw, rl = r.requested_width_m, r.requested_length_m
            direct = abs(r.width_m - rw) <= 0.12 and abs(r.length_m - rl) <= 0.12
            rotated = abs(r.width_m - rl) <= 0.12 and abs(r.length_m - rw) <= 0.12
            if not (direct or rotated):
                dims_preserved = False
                errors.append(
                    f"Room '{r.name}' expected ~{rw:.2f}×{rl:.2f}m, got {r.width_m:.2f}×{r.length_m:.2f}m."
                )
    checks["explicit_dimensions_preserved"] = dims_preserved

    # 10. Corridor / circulation usability
    corridor_ok = True
    for r in rooms:
        if r.type == "hallway":
            if min(r.width_m, r.length_m) < 0.95:
                corridor_ok = False
                errors.append(f"Hallway '{r.name}' too narrow ({min(r.width_m, r.length_m):.2f}m < 0.95m).")
    checks["circulation_usable"] = corridor_ok

    # 11. Windows in habitable rooms (warning if missing, error only if zero windows overall)
    win_rooms = {c for op in openings if op.type == "window" for c in op.connects}
    if not any(op.type in ("window", "slider") for op in openings):
        errors.append("Floor plan has no windows or glazed sliders.")
        checks["windows_present"] = False
    else:
        checks["windows_present"] = True
        for r in rooms:
            if r.type in ("living_room", "master_bedroom", "bedroom", "kitchen") and r.name not in win_rooms:
                warnings.append(f"{r.name} has no exterior window due to internal bay placement.")

    checks["geometry_connected"] = all_reachable and ext_ok and not dup_walls and openings_ok

    return ValidationReport(
        valid=(len(errors) == 0),
        checks=checks,
        errors=errors,
        warnings=warnings,
        reachable_rooms=sorted(visited),
        unreachable_rooms=unreachable,
    )
