# Plan Your House Studio — AI Natural Language to 2D Floor Plan & Interactive 3D House

A full-stack web application that converts plain-English architectural requirements into validated high-resolution **2D CAD Floor Plans** (with PNG preview & download) and transforms them automatically into an interactive **Three.js 3D Dollhouse & First-Person House Walkthrough**.

## Key Capabilities

1. **Multi-Provider AI Natural Language Extraction** ([`backend/nlp_parser.py`](backend/nlp_parser.py))
   - Select directly in the UI between **Built-in Local Rule Engine** (works offline with zero API keys), **ChatGPT (OpenAI GPT)**, **Google Gemini**, **Ollama (Local LLM)**, or **Auto**.
   - Supports `.env` configuration or ephemeral session API keys (never saved to disk or logs), plus automatic local detection of installed Ollama models (`/api/ollama-models`).
   - Extracts house type (`1BHK`–`4BHK`/`custom`), plot size & units (`feet`/`meters`), entrance direction (`north`/`south`/`east`/`west`), room counts, explicit room sizes (`15x18 feet living room`), directional placements (`kitchen in southeast`), interior wall/floor/sofa/cabinet styles, UI override conflicts, and single-storey guardrails.

2. **Multi-Archetype Floor Plan Engine & Validator** ([`backend/layout_engine.py`](backend/layout_engine.py), [`backend/geometry_validator.py`](backend/geometry_validator.py))
   - **Full-plot architectural utilization** with symmetric centering inside the plot boundary and strict adherence to requested entrance walls (`MAIN ENTRY`).
   - Clicking **Regenerate** (or re-submitting for fresh ideas) cycles through genuinely distinct architectural layout typologies:
     - **Classic Front-Public / Rear-Private Zoned Wing**
     - **Open Side-Promenade Gallery Layout**
     - **Split-Bedroom Central Great-Room Plan**
     - **Three-Column Courtyard Wing Plan**
     - **Stepped-Wing Exact Dimensions Plan** (when fixed custom room dimensions are specified)
   - Validates 11 structural invariants: zero overlaps, rooms within building footprint, footprint within plot, zero unexplained interior gaps, deduplicated walls, valid openings, BFS room accessibility from main entry, explicit dimension preservation, corridor usability, and daylight windows.

3. **High-Resolution 2D CAD Architectural Renderer** ([`backend/renderer_2d.py`](backend/renderer_2d.py))
   - Exports 2× supersampled anti-aliased `floorplan.png` (`>= 2400px` long side) in 4 CAD styles (`architectural_bw`, `architectural_warm`, `blueprint`, `color_coded`).
   - Includes wall thicknesses (exterior `220mm`, interior `115mm`), door swing arcs, `MAIN ENTRY` callout, double-line windows, sliders, door-clear bedroom beds & nightstands, kitchen hob/sink/refrigerator, bathroom fixtures, dashed plot boundary, dimension ticks, North arrow, graphical scale bar, and compact title strip.
   - Exports structural `model_input.png` and 1:1 cropped `minimap.png`.

4. **Interactive Three.js 3D Architectural Viewer** ([`backend/converter_3d.py`](backend/converter_3d.py), [`viewer/house3d.js`](viewer/house3d.js))
   - Automatically builds sliced 3D walls around openings, open hinged doors, glazed mullioned windows, balcony sliders, custom wall/sofa/cabinet colors, per-room flooring (`Oak`, `Walnut`, `Tile`, `Paver`, `Concrete`), toggleable roof/ceiling, and 3D furniture.
   - Switch between **3D Orbit** (`Isometric`, `Top View`, `Zoom`) and **Walk Inside** (WASD/Arrow movement, virtual joystick, tap-to-walk, live minimap view cone, `Rooms Explored` HUD, and room entry toast), plus `.glb` and JSON export.

5. **Preserved Repository Utilities**
   - **Sample House Tour (`The Linden`)** at `/sample-tour.html`
   - **Import 2D Image** modal reusing [`viewer/plan2d.js`](viewer/plan2d.js) Otsu wall vectorization

---

## Setup & Terminal Commands (Windows)

### Fresh Setup
```powershell
git clone https://github.com/MVIKAS79/plan-your-house.git
cd plan-your-house
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

Optional external LLM config (not required for offline Local Engine): copy `.env.example` to `.env` and add `OPENAI_API_KEY`, `GEMINI_API_KEY`, or `OLLAMA_BASE_URL`.

### Run the Application
```powershell
# Start directly in terminal
.\.venv\Scripts\python.exe app.py
```
Then open **`http://127.0.0.1:5000/`** in your browser.

Or use the Windows helper scripts:
```cmd
:: Start tracked background server & open browser
start_all.bat

:: Stop tracked background server cleanly
stop_all.bat
```

### Diagnostics & Automated Tests
```powershell
# Run environment & dry-run pipeline diagnostics
.\diagnose_project.ps1

# Run full unit, API, and Playwright browser E2E test suite
.\.venv\Scripts\python.exe -m pytest tests\test_nlp_and_api.py tests\test_e2e_browser.py -v
```

---

## Detailed Sample Prompt
```text
Design an east-facing 3BHK single-storey house on a 40x60 feet plot with a 15x18 feet living room near the entrance, dining area, a 10x12 feet kitchen in the southeast, a 12x14 feet master bedroom in the southwest, two 10x12 feet bedrooms, two bathrooms, a utility room, a balcony facing north, modern interior with white walls, wooden flooring, a blue sofa and grey kitchen cabinets.
```

---

## Project Structure
- `app.py` — Flask server hosting `/` & API endpoints (`/api/health`, `/api/providers`, `/api/ollama-models`, `/api/generate-2d`, `/api/preview/<id>`, `/api/download/<id>`, `/api/generate-3d`, `/api/geometry/<id>`, `/api/minimap/<id>`, `/api/clear`)
- `backend/` — `config.py`, `schema.py`, `nlp_parser.py`, `layout_engine.py`, `geometry_validator.py`, `renderer_2d.py`, `converter_3d.py`, `job_manager.py`
- `viewer/` — Studio UI (`index.html`, `studio.js`), Three.js engine (`house3d.js`), image tracer (`plan2d.js`), sample walkthrough (`sample-tour.html`, `house.glb`, `nav.json`, `minimap.png`)
- `tests/` — Unit, Flask API, and headless Chrome Playwright E2E tests
- `diagnose_project.py` / `diagnose_project.ps1` — Self-check utility
- `start_all.bat` / `stop_all.bat` — Safe PID-tracked launcher scripts
