"""Flask Full-Stack Application & API Server for Plan Your House Studio."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from flask import Flask, jsonify, request, send_file, send_from_directory
from flask_cors import CORS

from backend.config import DEFAULT_HOST, DEFAULT_PORT, OUTPUTS_DIR, VIEWER_DIR, get_logger
from backend.converter_3d import build_3d_model
from backend.job_manager import (
    generation_dir,
    get_artifact_path,
    load_layout,
    load_metadata,
    load_model_3d,
    load_requirements,
    mark_workspace_cleared,
    new_generation_id,
    save_generation_2d,
    save_generation_3d,
    validate_generation_id,
)
from backend.layout_engine import LayoutInfeasibleError, generate_layout
from backend.nlp_parser import (
    PromptValidationError,
    UnsupportedRequirementError,
    _detect_ollama_models,
    check_ai_provider_status,
    extract_house_requirements,
)
from backend.renderer_2d import render_floorplan_artifacts

logger = get_logger(__name__, "server.log")


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    @app.after_request
    def add_headers(resp):
        if request.path.startswith("/api/") or request.path in ("/", "/index.html", "/studio.js", "/house3d.js"):
            resp.headers["Cache-Control"] = "no-store, max-age=0"
        return resp

    @app.get("/")
    def index():
        return send_from_directory(VIEWER_DIR, "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    @app.get("/api/health")
    def api_health():
        nlp_status = check_ai_provider_status()
        viewer_ok = (VIEWER_DIR / "house3d.js").exists() and (VIEWER_DIR / "index.html").exists()
        return jsonify({
            "status": "ok",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nlp": nlp_status,
            "renderer_2d": {
                "available": True,
                "ready": True,
                "engine": "Architectural CAD 2D Vector Renderer (Pillow)",
            },
            "converter_3d": {
                "available": viewer_ok,
                "ready": viewer_ok,
                "engine": "Three.js Interactive Architectural 3D Engine",
            },
            "outputs_dir": str(OUTPUTS_DIR),
        })

    @app.get("/api/providers")
    def api_providers():
        return jsonify(check_ai_provider_status())

    @app.get("/api/ollama-models")
    def api_ollama_models():
        url = (request.args.get("url") or os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434").strip()
        models = _detect_ollama_models(url)
        return jsonify({"url": url, "online": len(models) > 0, "models": models})

    @app.post("/api/generate-2d")
    def api_generate_2d():
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        prompt = str(payload.get("prompt") or "").strip()

        regenerate_from_id = payload.get("regenerate_from_id")
        variant_index = payload.get("variant_index")
        if variant_index is None:
            if regenerate_from_id:
                try:
                    prev_meta = load_metadata(str(regenerate_from_id))
                    variant_index = int(prev_meta.get("variant_index", 0)) + 1
                except Exception:
                    variant_index = 1
            else:
                variant_index = 0
        else:
            try:
                variant_index = max(0, int(variant_index))
            except (TypeError, ValueError):
                variant_index = 0

        overrides: Dict[str, Any] = {}
        for key in (
            "house_type", "plot_width", "plot_length", "units", "entrance_direction",
            "floorplan_style", "show_furniture", "interior", "wall_color",
            "floor_material", "sofa_color", "cabinet_color",
            "ai_provider", "ai_model", "ai_api_key", "ollama_url",
        ):
            if key in payload and payload[key] not in (None, ""):
                overrides[key] = payload[key]

        try:
            req = extract_house_requirements(prompt, overrides=overrides)
            gen_id = new_generation_id()
            layout = generate_layout(req, gen_id, variant_index=variant_index)
            out_dir = generation_dir(gen_id)
            render_info = render_floorplan_artifacts(layout, out_dir)
            meta = save_generation_2d(req, layout, render_info)
        except UnsupportedRequirementError as exc:
            logger.warning("Unsupported prompt requirement: %s", str(exc))
            return jsonify({
                "error": str(exc),
                "code": exc.error_code,
                "suggestions": exc.suggestions,
            }), 422
        except PromptValidationError as exc:
            logger.warning("Invalid prompt input: %s", str(exc))
            return jsonify({
                "error": str(exc),
                "code": exc.error_code,
                "suggestions": exc.suggestions,
            }), 400
        except LayoutInfeasibleError as exc:
            logger.warning("Infeasible layout: %s", str(exc))
            return jsonify({
                "error": str(exc),
                "code": exc.error_code,
                "suggestions": exc.suggestions,
            }), 422
        except Exception as exc:
            logger.exception("Unexpected error during /api/generate-2d")
            return jsonify({
                "error": f"Failed to generate 2D floor plan: {exc}",
                "code": "INTERNAL_ERROR",
            }), 500

        return jsonify({
            "generation_id": gen_id,
            "preview_url": f"/api/preview/{gen_id}",
            "download_url": f"/api/download/{gen_id}",
            "minimap_url": f"/api/minimap/{gen_id}",
            "model_input_url": f"/api/model-input/{gen_id}",
            "metadata": meta,
            "requirements": req.model_dump(),
            "layout": layout.model_dump(),
            "render": {
                "width_px": render_info["width_px"],
                "height_px": render_info["height_px"],
            },
        })

    @app.get("/api/generation/<gen_id>")
    def api_get_generation(gen_id: str):
        try:
            validate_generation_id(gen_id)
            meta = load_metadata(gen_id)
            req = load_requirements(gen_id)
            layout = load_layout(gen_id)
            m3d = load_model_3d(gen_id)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc), "code": "NOT_FOUND"}), 404

        return jsonify({
            "generation_id": gen_id,
            "preview_url": f"/api/preview/{gen_id}",
            "download_url": f"/api/download/{gen_id}",
            "minimap_url": f"/api/minimap/{gen_id}",
            "geometry_url": f"/api/geometry/{gen_id}" if m3d else None,
            "metadata": meta,
            "requirements": req.model_dump(),
            "layout": layout.model_dump(),
            "has_3d": m3d is not None,
            "consistency": m3d.get("consistency") if m3d else None,
        })

    @app.get("/api/preview/<gen_id>")
    def api_preview(gen_id: str):
        try:
            validate_generation_id(gen_id)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        p = get_artifact_path(gen_id, "floorplan.png")
        if not p:
            return jsonify({"error": "Floor plan image not found.", "code": "NOT_FOUND"}), 404
        return send_file(p, mimetype="image/png")

    @app.get("/api/minimap/<gen_id>")
    def api_minimap(gen_id: str):
        try:
            validate_generation_id(gen_id)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        p = get_artifact_path(gen_id, "minimap.png")
        if not p:
            return jsonify({"error": "Minimap image not found.", "code": "NOT_FOUND"}), 404
        return send_file(p, mimetype="image/png")

    @app.get("/api/model-input/<gen_id>")
    def api_model_input(gen_id: str):
        try:
            validate_generation_id(gen_id)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        p = get_artifact_path(gen_id, "model_input.png")
        if not p:
            return jsonify({"error": "Model input image not found.", "code": "NOT_FOUND"}), 404
        return send_file(p, mimetype="image/png")

    @app.get("/api/download/<gen_id>")
    def api_download(gen_id: str):
        try:
            validate_generation_id(gen_id)
            meta = load_metadata(gen_id)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        except FileNotFoundError:
            return jsonify({"error": "Generation not found.", "code": "NOT_FOUND"}), 404
        p = get_artifact_path(gen_id, "floorplan.png")
        if not p:
            return jsonify({"error": "Floor plan PNG missing.", "code": "NOT_FOUND"}), 404
        htype = str(meta.get("house_type", "house")).lower()
        dl_name = f"plan_your_house_{htype}_{gen_id[-6:]}.png"
        return send_file(p, mimetype="image/png", as_attachment=True, download_name=dl_name)

    @app.post("/api/generate-3d")
    def api_generate_3d():
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        gen_id = str(payload.get("generation_id") or "").strip()
        if not gen_id:
            return jsonify({"error": "generation_id is required.", "code": "MISSING_ID"}), 400
        try:
            validate_generation_id(gen_id)
            layout = load_layout(gen_id)
            model_3d = build_3d_model(layout)
            meta = save_generation_3d(gen_id, model_3d)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc), "code": "NOT_FOUND"}), 404
        except Exception as exc:
            logger.exception("Unexpected error during /api/generate-3d")
            return jsonify({"error": f"Failed to generate 3D house geometry: {exc}", "code": "INTERNAL_ERROR"}), 500

        return jsonify({
            "generation_id": gen_id,
            "geometry_url": f"/api/geometry/{gen_id}",
            "minimap_url": f"/api/minimap/{gen_id}",
            "metadata": meta,
            "consistency": model_3d["consistency"],
            "model_3d": model_3d,
        })

    @app.get("/api/geometry/<gen_id>")
    def api_get_geometry(gen_id: str):
        try:
            validate_generation_id(gen_id)
            m3d = load_model_3d(gen_id)
            if m3d is None:
                layout = load_layout(gen_id)
                m3d = build_3d_model(layout)
                save_generation_3d(gen_id, m3d)
        except ValueError as exc:
            return jsonify({"error": str(exc), "code": "INVALID_ID"}), 400
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc), "code": "NOT_FOUND"}), 404
        return jsonify(m3d)

    @app.post("/api/clear")
    def api_clear():
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        gen_id = payload.get("generation_id")
        res = mark_workspace_cleared(str(gen_id) if gen_id else None)
        return jsonify(res)

    @app.get("/<path:filename>")
    def serve_viewer_static(filename: str):
        target = (VIEWER_DIR / filename).resolve()
        if VIEWER_DIR.resolve() not in target.parents or not target.exists() or not target.is_file():
            return jsonify({"error": "Resource not found", "code": "NOT_FOUND"}), 404
        return send_from_directory(VIEWER_DIR, filename)

    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("HOST", DEFAULT_HOST)
    port = int(os.getenv("PORT", str(DEFAULT_PORT)))
    logger.info("Starting Plan Your House Studio API on http://%s:%d", host, port)
    app.run(host=host, port=port, debug=False, threaded=True)
