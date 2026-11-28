"""Comprehensive unit, geometry-validation, renderer, 3D-converter, and Flask API tests."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from app import create_app
from backend.config import FT_TO_M, OUTPUTS_DIR
from backend.converter_3d import build_3d_model
from backend.layout_engine import LayoutInfeasibleError, generate_layout
from backend.nlp_parser import (
    PromptValidationError,
    UnsupportedRequirementError,
    extract_house_requirements,
)


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _check_all_valid(layout):
    assert layout.validation.valid, f"Validation failed: {layout.validation.errors}"
    for key, passed in layout.validation.checks.items():
        assert passed, f"Check {key} failed: {layout.validation.errors}"
    assert not layout.validation.unreachable_rooms


def test_01_simple_1bhk():
    req = extract_house_requirements(
        "Generate a 1BHK house with one bedroom, one bathroom, a living room and a kitchen."
    )
    assert req.house_type == "1BHK"
    layout = generate_layout(req, "test_1bhk")
    _check_all_valid(layout)
    types = {r.type for r in layout.rooms}
    assert {"living_room", "kitchen", "bathroom"}.issubset(types)
    assert any(r.type in ("master_bedroom", "bedroom") for r in layout.rooms)


def test_02_standard_2bhk_30x40():
    req = extract_house_requirements(
        "Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a spacious living room, kitchen, dining area and balcony."
    )
    assert req.house_type == "2BHK"
    assert abs(req.plot.width - 30.0) < 0.01
    assert abs(req.plot.length - 40.0) < 0.01
    layout = generate_layout(req, "test_2bhk")
    _check_all_valid(layout)
    beds = [r for r in layout.rooms if r.type in ("master_bedroom", "bedroom")]
    baths = [r for r in layout.rooms if r.type == "bathroom"]
    assert len(beds) == 2
    assert len(baths) == 2
    assert any(r.type == "balcony" for r in layout.rooms)
    assert any(r.type == "dining_room" for r in layout.rooms)


def test_03_standard_3bhk_east_facing():
    req = extract_house_requirements(
        "Create a 3BHK house on a 40x60 feet plot with three bedrooms, two bathrooms, a kitchen, dining room, living room, utility area and an east-facing entrance."
    )
    assert req.house_type == "3BHK"
    assert req.entrance_direction == "east"
    layout = generate_layout(req, "test_3bhk_east")
    _check_all_valid(layout)
    main_door = next(op for op in layout.openings if op.is_main_entrance)
    fx0, _, fx1, _ = layout.footprint_bounds_m
    assert abs(main_door.pos[0] - fx1) < 1.5, "East entrance should be near East facade"


def test_04_custom_room_dimensions_preserved():
    req = extract_house_requirements(
        "Design a 3BHK house on a 40x60 feet plot with a 15x18 feet living room, a 12x14 feet master bedroom, two 10x12 feet bedrooms, a 10x12 feet kitchen and two bathrooms."
    )
    layout = generate_layout(req, "test_custom_dims")
    _check_all_valid(layout)

    living = next(r for r in layout.rooms if r.type == "living_room")
    master = next(r for r in layout.rooms if r.type == "master_bedroom")
    kitchen = next(r for r in layout.rooms if r.type == "kitchen")

    # Compare area & side alignment allowing swap if rotated
    assert {round(living.width_m, 1), round(living.length_m, 1)} == {round(15 * FT_TO_M, 1), round(18 * FT_TO_M, 1)} or abs(living.area_sqft - 270) < 25
    assert abs(master.area_sqft - 168) < 25
    assert abs(kitchen.area_sqft - 120) < 25


def test_05_directional_room_placements():
    req = extract_house_requirements(
        "Generate a 2BHK house with the kitchen in the southeast, master bedroom in the southwest, living room near the entrance and a balcony facing north."
    )
    layout = generate_layout(req, "test_placements")
    _check_all_valid(layout)
    cx = (layout.footprint_bounds_m[0] + layout.footprint_bounds_m[2]) * 0.5
    cy = (layout.footprint_bounds_m[1] + layout.footprint_bounds_m[3]) * 0.5
    kitchen = next(r for r in layout.rooms if r.type == "kitchen")
    master = next(r for r in layout.rooms if r.type == "master_bedroom")
    balcony = next(r for r in layout.rooms if r.type == "balcony")
    kx, ky = kitchen.label
    mx, my = master.label
    _, by = balcony.label
    # Expect strong directional tendency toward SE kitchen, SW master, North balcony
    assert kx >= cx - 1.2 and ky <= cy + 1.2
    assert mx <= cx + 1.2 and my <= cy + 1.2
    assert by >= cy - 1.0


def test_06_large_4bhk_with_parking_storage_utility():
    req = extract_house_requirements(
        "Create a 4BHK house with four bedrooms, three bathrooms, a dining room, a spacious living room, kitchen, storage room, utility area and car parking."
    )
    layout = generate_layout(req, "test_4bhk")
    _check_all_valid(layout)
    types = {r.type for r in layout.rooms}
    assert {"parking", "storage", "utility", "dining_room"}.issubset(types)
    beds = [r for r in layout.rooms if r.type in ("master_bedroom", "bedroom")]
    assert len(beds) == 4


def test_07_visual_preferences_propagate_to_3d():
    req = extract_house_requirements(
        "Design a 2BHK house with a modern interior, white walls, wooden flooring, a blue sofa and a spacious living room."
    )
    assert req.style.wall_color == "white"
    assert req.style.floor_material in ("wood", "oak")
    assert req.style.sofa_color == "blue"
    layout = generate_layout(req, "test_styles")
    _check_all_valid(layout)
    m3d = build_3d_model(layout)
    assert m3d["style"]["sofa_color_hex"] == "#2E5EA8"
    assert m3d["style"]["wall_color_hex"] == "#F4F2ED"
    assert m3d["consistency"]["verified"] is True


def test_08_meters_units_and_conflict_resolution():
    req = extract_house_requirements(
        "2BHK house with north-facing entrance, two bedrooms, two bathrooms, living room, kitchen",
        overrides={"plot_width": 11, "plot_length": 14, "units": "meters", "entrance_direction": "west"},
    )
    assert req.plot.unit == "meters"
    assert abs(req.plot.width_m - 11.0) < 0.01
    assert req.entrance_direction == "west"
    assert any("Entrance direction overrid" in c for c in req.conflicts)
    layout = generate_layout(req, "test_meters")
    _check_all_valid(layout)


def test_09_error_cases_and_guardrails():
    with pytest.raises(PromptValidationError):
        extract_house_requirements("")

    with pytest.raises(UnsupportedRequirementError):
        extract_house_requirements("Build a two-story 3BHK duplex villa with staircase.")

    req = extract_house_requirements(
        "Create a 4BHK house with 4 bedrooms, 3 bathrooms, kitchen, living, dining, parking",
        overrides={"plot_width": 16, "plot_length": 16, "units": "feet"},
    )
    with pytest.raises(LayoutInfeasibleError):
        generate_layout(req, "test_impossible")


def test_10_api_full_roundtrip_and_regenerate_and_clear(client):
    # Health endpoint
    h_resp = client.get("/api/health")
    assert h_resp.status_code == 200
    h_data = h_resp.get_json()
    assert h_data["status"] == "ok"
    assert h_data["renderer_2d"]["ready"] is True
    assert h_data["converter_3d"]["ready"] is True

    # Invalid empty prompt -> 400
    bad_resp = client.post("/api/generate-2d", json={"prompt": "   "})
    assert bad_resp.status_code == 400

    # Generate 2D 2BHK house
    gen_resp = client.post(
        "/api/generate-2d",
        json={
            "prompt": "Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a spacious living room, kitchen, dining area and balcony.",
            "floorplan_style": "architectural_warm",
        },
    )
    assert gen_resp.status_code == 200, gen_resp.get_data(as_text=True)
    data = gen_resp.get_json()
    gen_id = data["generation_id"]
    assert data["render"]["width_px"] >= 2048

    # Preview & Download PNG
    p_resp = client.get(data["preview_url"])
    assert p_resp.status_code == 200
    assert p_resp.content_type == "image/png"
    img = Image.open(io.BytesIO(p_resp.data))
    assert max(img.size) >= 2048

    d_resp = client.get(data["download_url"])
    assert d_resp.status_code == 200
    assert "attachment" in d_resp.headers.get("Content-Disposition", "")
    assert d_resp.data.startswith(b"\x89PNG\r\n\x1a\n")

    # Regenerate variant
    regen_resp = client.post(
        "/api/generate-2d",
        json={
            "prompt": "Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a spacious living room, kitchen, dining area and balcony.",
            "regenerate_from_id": gen_id,
        },
    )
    assert regen_resp.status_code == 200
    regen_data = regen_resp.get_json()
    assert regen_data["generation_id"] != gen_id
    assert regen_data["metadata"]["variant_index"] == 1

    # Generate 3D
    m3d_resp = client.post("/api/generate-3d", json={"generation_id": gen_id})
    assert m3d_resp.status_code == 200
    m3d = m3d_resp.get_json()
    assert m3d["consistency"]["verified"] is True
    assert len(m3d["model_3d"]["navigation"]["colliders"]) > 0
    assert (OUTPUTS_DIR / gen_id / "model_3d.json").exists()

    # Path traversal protection
    assert client.get("/api/preview/..invalid").status_code == 400

    # Clear workspace
    clr_resp = client.post("/api/clear", json={"generation_id": gen_id})
    assert clr_resp.status_code == 200
    meta_after = json.loads((OUTPUTS_DIR / gen_id / "metadata.json").read_text(encoding="utf-8"))
    assert meta_after["active"] is False


def test_11_plot_filling_centering_entrance_accuracy_and_providers(client):
    # 1. Verify full-plot fitting, symmetric centering, East entrance on East wall, and 2BHK reconciliation
    resp = client.post(
        "/api/generate-2d",
        json={
            "prompt": "Generate a 2BHK house with one bedroom, one bathroom, a living room and a kitchen.",
            "plot_width": 30,
            "plot_length": 40,
            "units": "feet",
            "entrance_direction": "east",
            "ai_provider": "openai",
            "ai_api_key": "",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    layout = data["layout"]
    fx0, fy0, fx1, fy1 = layout["footprint_bounds_m"]
    pw_m, pl_m = layout["plot_width_m"], layout["plot_length_m"]

    # Footprint fills plot proportionately instead of cramping 55% into corner
    assert (fx1 - fx0) / pw_m >= 0.80
    assert (fy1 - fy0) / pl_m >= 0.80
    # Symmetrically centered within 0.2m tolerance
    assert abs((pw_m - fx1) - fx0) < 0.2
    assert abs((pl_m - fy1) - fy0) < 0.2

    # Main entry is literally on EAST wall
    main_door = next(o for o in layout["openings"] if o["is_main_entrance"])
    assert abs(main_door["pos"][0] - fx1) < 0.25, f"Expected East entry at x={fx1}, got {main_door['pos']}"

    # Zero door-swing intersection with any bed
    beds = [f["rect"] for f in layout["fixtures"] if f["detail"] == "bed" and f.get("rect")]
    assert len(beds) == 2
    for op in layout["openings"]:
        if op["type"] == "door":
            ox, oy = op["pos"]
            r = op["width"] * 0.65
            for bx0, by0, bx1, by1 in beds:
                if bx0 + 0.05 < ox < bx1 - 0.05 and by0 + 0.05 < oy < by1 - 0.05:
                    pytest.fail("Bed overlaps doorway position")

    # Provider endpoint & safe no-secret persistence
    prov_resp = client.get("/api/providers")
    assert prov_resp.status_code == 200
    p_data = prov_resp.get_json()
    assert "openai" in p_data["providers"] and "gemini" in p_data["providers"] and "ollama" in p_data["providers"]
    req_disk = (OUTPUTS_DIR / data["generation_id"] / "requirements.json").read_text(encoding="utf-8")
    assert "ai_api_key" not in req_disk

    # 2. Custom explicit dims + parking on 40x60 plot fits cleanly & fast health latency
    import time
    t0 = time.perf_counter()
    hr = client.get("/api/health")
    assert hr.status_code == 200 and (time.perf_counter() - t0) < 0.8

    pk_resp = client.post(
        "/api/generate-2d",
        json={
            "prompt": "Design a 3BHK house on a 40x60 feet plot with a 15x18 feet living room, a 12x14 feet master bedroom, two 10x12 feet bedrooms, a 10x12 feet kitchen, two bathrooms and parking."
        },
    )
    assert pk_resp.status_code == 200, pk_resp.get_data(as_text=True)


def test_12_regenerate_produces_genuinely_different_architectures(client):
    prompt = "Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a spacious living room, kitchen, dining area, balcony and an east-facing entrance."
    variants = []
    prev_id = None
    for idx in range(3):
        body = {"prompt": prompt}
        if prev_id:
            body["regenerate_from_id"] = prev_id
        r = client.post("/api/generate-2d", json=body)
        assert r.status_code == 200
        d = r.get_json()
        prev_id = d["generation_id"]
        variants.append(d["layout"])

    # Every variant preserves valid East-facing entrance while offering distinct architecture & shifted room positions
    notes = {v["variant_note"] for v in variants}
    assert len(notes) == 3, f"Expected 3 distinct architectural concepts, got {notes}"
    for i in range(len(variants)):
        for j in range(i + 1, len(variants)):
            ra = {r["name"]: r["label"] for r in variants[i]["rooms"]}
            rb = {r["name"]: r["label"] for r in variants[j]["rooms"]}
            shared = set(ra) & set(rb)
            avg_shift = sum(((ra[k][0] - rb[k][0]) ** 2 + (ra[k][1] - rb[k][1]) ** 2) ** 0.5 for k in shared) / len(shared)
            assert avg_shift >= 1.1, f"Variants {i} and {j} are too similar (avg shift={avg_shift:.2f}m)"


