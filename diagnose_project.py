"""Environment, dependency, asset, and pipeline self-check diagnostics."""
from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    report = {"root": str(ROOT), "python": sys.version, "checks": {}}
    ok = True

    import importlib.metadata
    # 1. Required packages
    pkgs = ["flask", "flask_cors", "pydantic", "numpy", "PIL", "dotenv", "requests", "pytest", "playwright"]
    dist_names = {"PIL": "pillow", "dotenv": "python-dotenv", "flask_cors": "flask-cors"}
    pkg_status = {}
    for p in pkgs:
        try:
            importlib.import_module(p)
            dist = dist_names.get(p, p)
            pkg_status[p] = importlib.metadata.version(dist)
        except Exception as exc:
            pkg_status[p] = f"MISSING: {exc}"
            ok = False
    report["checks"]["packages"] = pkg_status

    # 2. Required project files
    required_files = [
        "app.py",
        "backend/config.py",
        "backend/schema.py",
        "backend/nlp_parser.py",
        "backend/layout_engine.py",
        "backend/geometry_validator.py",
        "backend/renderer_2d.py",
        "backend/converter_3d.py",
        "backend/job_manager.py",
        "viewer/index.html",
        "viewer/studio.js",
        "viewer/house3d.js",
        "viewer/plan2d.js",
        "viewer/sample-tour.html",
        "start_all.bat",
        "stop_all.bat",
    ]
    missing = [f for f in required_files if not (ROOT / f).exists()]
    report["checks"]["missing_files"] = missing
    if missing:
        ok = False

    # 3. AI provider status
    from backend.nlp_parser import check_ai_provider_status, extract_house_requirements
    from backend.layout_engine import generate_layout
    from backend.converter_3d import build_3d_model

    nlp = check_ai_provider_status()
    report["checks"]["nlp_provider"] = nlp

    # 4. Live browser executables for Playwright/UI launch
    browsers = {
        "chrome": Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe").exists(),
        "edge": Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe").exists(),
    }
    report["checks"]["browsers"] = browsers

    # 5. End-to-end core pipeline dry run (no leftover outputs)
    try:
        req = extract_house_requirements("Generate a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, living room and kitchen.")
        layout = generate_layout(req, "diag_dry_run")
        m3d = build_3d_model(layout)
        report["checks"]["pipeline_dry_run"] = {
            "valid": layout.validation.valid,
            "rooms": len(layout.rooms),
            "walls": len(layout.walls),
            "openings": len(layout.openings),
            "consistency_verified": m3d["consistency"]["verified"],
        }
        if not layout.validation.valid or not m3d["consistency"]["verified"]:
            ok = False
    except Exception as exc:
        report["checks"]["pipeline_dry_run"] = f"FAILED: {exc}"
        ok = False

    # 6. Check if server is currently reachable
    port = int(os.getenv("PORT", "5000"))
    try:
        import requests
        r = requests.get(f"http://127.0.0.1:{port}/api/health", timeout=1.5)
        report["checks"]["live_server"] = r.json() if r.ok else f"HTTP {r.status_code}"
    except Exception:
        report["checks"]["live_server"] = "stopped (start with start_all.bat)"

    report["overall_ok"] = ok
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
