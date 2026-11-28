"""Central configuration, unit conversions, conceptual defaults, and logging."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

OUTPUTS_DIR = BASE_DIR / "outputs"
LOGS_DIR = BASE_DIR / "logs"
VIEWER_DIR = BASE_DIR / "viewer"

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

FT_TO_M = 0.3048
M_TO_FT = 1.0 / FT_TO_M

DEFAULT_PORT = int(os.getenv("PORT", "5000"))
DEFAULT_HOST = os.getenv("HOST", "127.0.0.1")

CONCEPTUAL_DEFAULTS = {
    "exterior_wall_thickness_m": 0.22,
    "interior_wall_thickness_m": 0.115,
    "wall_height_m": 2.90,
    "main_door_width_m": 1.05,
    "interior_door_width_m": 0.88,
    "bath_door_width_m": 0.78,
    "door_height_m": 2.10,
    "window_height_m": 1.35,
    "window_sill_m": 0.85,
    "bath_window_sill_m": 1.35,
    "bath_window_head_m": 2.15,
    "min_corridor_width_m": 1.15,
    "default_plot_ft": {
        "1BHK": (25.0, 35.0),
        "2BHK": (30.0, 40.0),
        "3BHK": (40.0, 60.0),
        "4BHK": (50.0, 80.0),
        "custom": (30.0, 40.0),
    },
    # Illustrative conceptual room dimensions (width_ft, length_ft)
    "room_defaults_ft": {
        "living_room": (12.0, 16.0),
        "master_bedroom": (12.0, 14.0),
        "bedroom": (10.0, 12.0),
        "kitchen": (8.0, 10.0),
        "bathroom": (5.5, 7.5),
        "dining_room": (8.5, 10.5),
        "balcony": (5.0, 10.0),
        "utility": (5.0, 7.0),
        "storage": (5.0, 6.0),
        "parking": (10.0, 16.0),
        "study": (9.0, 10.0),
        "foyer": (5.0, 6.0),
    },
    # Minimum physically viable room side & area (in meters)
    "min_room_m": {
        "living_room": (2.9, 3.3, 11.0),
        "master_bedroom": (2.9, 3.3, 10.5),
        "bedroom": (2.6, 2.9, 8.2),
        "kitchen": (2.1, 2.5, 5.8),
        "bathroom": (1.4, 2.0, 3.0),
        "dining_room": (2.3, 2.6, 6.5),
        "balcony": (1.3, 2.4, 3.5),
        "utility": (1.4, 1.8, 2.8),
        "storage": (1.3, 1.6, 2.3),
        "parking": (2.7, 4.6, 13.0),
        "study": (2.3, 2.6, 6.5),
        "foyer": (1.4, 1.6, 2.5),
    },
}


def get_logger(name: str, filename: str) -> logging.Logger:
    """Create or retrieve a file+stream logger without duplicating handlers."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    fh = logging.FileHandler(LOGS_DIR / filename, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    logger.propagate = False
    return logger
