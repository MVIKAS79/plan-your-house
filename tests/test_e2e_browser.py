"""Real-browser Playwright E2E Verification against live Flask studio server."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from app import create_app

CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
EDGE_EXE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
SHOTS_DIR = Path(
    os.getenv(
        "E2E_SHOTS_DIR",
        r"C:\Users\91903\.gemini\antigravity-cli\brain\390e06ae-0eea-4236-a539-a1a989f8bc7a\scratch\e2e_shots",
    )
)


@pytest.fixture(scope="module")
def live_server_url():
    app = create_app()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    port = server.server_port
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def _launch_browser(p):
    args = [
        "--enable-webgl",
        "--ignore-gpu-blocklist",
        "--use-gl=angle",
        "--use-angle=swiftshader-webgl",
        "--enable-unsafe-swiftshader",
    ]
    if CHROME_EXE.exists():
        return p.chromium.launch(executable_path=str(CHROME_EXE), headless=True, args=args)
    if EDGE_EXE.exists():
        return p.chromium.launch(executable_path=str(EDGE_EXE), headless=True, args=args)
    return p.chromium.launch(headless=True, args=args)


def test_full_studio_e2e_workflow(live_server_url, tmp_path):
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    console_errors = []
    page_errors = []

    with sync_playwright() as p:
        browser = _launch_browser(p)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(live_server_url, wait_until="domcontentloaded")
        # Wait for health check pill update
        page.wait_for_function(
            "document.getElementById('pillNlpTxt').textContent.includes('NLP:') && !document.getElementById('pillNlpTxt').textContent.includes('Checking')"
        )

        # 1. Verify blank initial preview workspace & disabled Regenerate
        assert page.locator("#emptyState2d").is_visible()
        assert not page.locator("#active2dWrap").is_visible()
        assert page.locator("#btnRegenerate").is_disabled()
        assert "Describe your dream house" in page.locator("#emptyState2d").inner_text()

        # 2. Empty prompt error check
        page.click("#btnGenerate2d")
        page.wait_for_selector("#statusBox.error")

        # 3. Multi-storey unsupported guardrail check (expected HTTP 422 response)
        page.fill("#promptInput", "Build a two-story 3BHK duplex house with staircase.")
        page.click("#btnGenerate2d")
        page.wait_for_selector("#statusBox.error")
        assert "single-storey" in page.locator("#statusMsg").inner_text().lower()
        # Reset expected 422 console entry before continuing normal workflow
        console_errors.clear()

        # 3b. AI Model Provider Selector verification (ChatGPT, Gemini, Ollama, Local)
        page.select_option("#aiProviderSelect", "openai")
        assert page.locator("#aiModelWrap").is_visible()
        assert page.locator("#aiApiKeyWrap").is_visible()
        page.select_option("#aiProviderSelect", "gemini")
        assert page.locator("#aiModelWrap").is_visible()
        assert page.locator("#aiApiKeyWrap").is_visible()
        page.select_option("#aiProviderSelect", "ollama")
        assert page.locator("#aiOllamaWrap").is_visible()
        page.select_option("#aiProviderSelect", "local")
        assert not page.locator("#aiModelWrap").is_visible()

        # 4. Generate 2D Floor Plan (2BHK with blue sofa & wooden floor)
        prompt_2bhk = (
            "Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, "
            "a spacious living room, kitchen, dining area, balcony, white walls, wooden flooring and a blue sofa."
        )
        page.fill("#promptInput", prompt_2bhk)
        page.click("details.adv-box summary")
        page.select_option("#style2dSelect", "architectural_warm")
        page.click("#btnGenerate2d")

        page.wait_for_selector("#active2dWrap", state="visible", timeout=25000)
        page.wait_for_function(
            "(() => { const img = document.getElementById('floorplanImg'); return img && img.complete && img.naturalWidth >= 2048; })()"
        )
        assert not page.locator("#btnRegenerate").is_disabled()
        gen_badge_1 = page.locator("#genBadge").inner_text()
        assert gen_badge_1.startswith("ID: gen_")

        # Check Zoom controls
        page.click("#btnZoomIn")
        assert page.locator("#zoomLabel").inner_text() != "Fit"
        page.click("#btnZoomFit")
        assert page.locator("#zoomLabel").inner_text() == "Fit"

        shot_2d = SHOTS_DIR / "e2e_2d_studio.png"
        page.screenshot(path=str(shot_2d))

        # 5. Real Browser PNG Download Verification
        with page.expect_download(timeout=15000) as dl_info:
            page.click("#btnDownloadPng")
        dl = dl_info.value
        assert dl.suggested_filename.endswith(".png")
        dl_path = tmp_path / dl.suggested_filename
        dl.save_as(str(dl_path))
        raw = dl_path.read_bytes()
        assert len(raw) > 50_000 and raw.startswith(b"\x89PNG\r\n\x1a\n")
        with Image.open(dl_path) as im:
            assert max(im.size) >= 2048

        # 6. Click Generate 3D Model -> Three.js 3D Orbit Verification
        page.click("#btnGenerate3d")
        page.wait_for_selector("#stage3d", state="visible", timeout=20000)
        page.wait_for_function(
            "(() => { const c = document.getElementById('canvas3d'); return c && c.width > 300 && c.height > 200; })()"
        )
        # Allow WebGL frames to settle cleanly
        time.sleep(0.8)

        shot_3d_orbit = SHOTS_DIR / "e2e_3d_orbit.png"
        page.screenshot(path=str(shot_3d_orbit))

        # Check WebGL stage canvas pixels aren't uniform solid black/white
        canvas_box = page.locator("#canvas3d").bounding_box()
        assert canvas_box and canvas_box["width"] > 400 and canvas_box["height"] > 300
        orbit_img = Image.open(shot_3d_orbit)
        crop = orbit_img.crop((
            int(canvas_box["x"] + 20),
            int(canvas_box["y"] + 60),
            int(canvas_box["x"] + canvas_box["width"] - 20),
            int(canvas_box["y"] + canvas_box["height"] - 20),
        ))
        arr = np.asarray(crop, dtype=np.float32)
        assert arr.std() > 8.0, "3D WebGL viewport appears blank or flat"

        # Test 3D controls: Ceiling toggle, Floor material toggle, Top View, Walk Inside
        page.click("#btnCeiling3d")
        assert "On" in page.locator("#btnCeiling3d").inner_text()
        page.click("#btnCeiling3d")
        assert "Off" in page.locator("#btnCeiling3d").inner_text()

        page.click("#btnFloor3d")
        assert "WALNUT" in page.locator("#btnFloor3d").inner_text()

        page.click("#btnCamTop")
        time.sleep(0.3)
        page.click("#btnCamIso")

        # 7. Walk Inside mode & Minimap + Key Navigation
        page.click("#btnWalk3d")
        page.wait_for_selector("#walkHudTop.show", state="visible")
        page.wait_for_selector("#mapBox", state="visible")
        assert "/" in page.locator("#count").inner_text()
        page.keyboard.down("KeyW")
        time.sleep(0.35)
        page.keyboard.up("KeyW")
        time.sleep(0.4)

        shot_3d_walk = SHOTS_DIR / "e2e_3d_walk.png"
        page.screenshot(path=str(shot_3d_walk))

        # 8. Regenerate updates ID cleanly
        page.click("#tabBtn2d")
        page.click("#btnRegenerate")
        page.wait_for_function(
            f"document.getElementById('genBadge').textContent.startsWith('ID: gen_') && document.getElementById('genBadge').textContent !== {gen_badge_1!r}",
            timeout=25000,
        )

        # 9. Clear Workspace returns everything cleanly to blank state
        page.click("#btnClear")
        page.wait_for_selector("#emptyState2d", state="visible")
        assert page.locator("#promptInput").input_value() == ""
        assert not page.locator("#active2dWrap").is_visible()
        assert page.locator("#btnRegenerate").is_disabled()
        assert page.locator("#genBadge").inner_text() == "No active floor plan"

        # 10. Check sample-tour.html link works cleanly as well
        sample_resp = ctx.request.get(f"{live_server_url}/sample-tour.html")
        assert sample_resp.status == 200

        browser.close()

    assert not page_errors, f"Uncaught page errors: {page_errors}"
    assert not console_errors, f"Browser console errors: {console_errors}"
