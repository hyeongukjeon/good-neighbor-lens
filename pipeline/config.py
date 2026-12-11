"""Paths and constants shared by every pipeline step.

Local paths and secrets come from a git-ignored .env in the repo root (see .env.example):
GNL_DATA_ROOT, GNL_SITEDATA_ROOT and optionally GNL_SECRETS_ENV (another .env holding ANTHROPIC_API_KEY).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[1]
load_dotenv(REPO / ".env", override=False)
if os.environ.get("GNL_SECRETS_ENV"):
    load_dotenv(os.environ["GNL_SECRETS_ENV"], override=False)

DATA_ROOT = Path(os.environ.get("GNL_DATA_ROOT", REPO / "data"))
SITEDATA_ROOT = Path(os.environ.get("GNL_SITEDATA_ROOT", REPO / "data" / "sitedata"))
SHOOT_DATES = ["261026", "261030", "261116", "261120", "261124"]

VIDEOS_CSV = DATA_ROOT / "selected_videos.csv"
VIDEOS_DIR = DATA_ROOT / "videos"

CACHE = REPO / "cache"            # local only: frames, photos, raw masks
PRIVATE = REPO / "outputs" / "private"  # local only: anything unblurred
PUBLIC = REPO / "web" / "public" / "data"  # what the web app (and git) gets

SITES = {
    # code: (area, english label, role in demo)
    "L19": ("목동", "Mokdong", "both sidewalks recorded; clear blank-wall stretch"),
    "L06": ("서초", "Seocho", "long frontage, few pedestrians"),
    "L21": ("양재", "Yangjae", "most closed frontage"),
    "E25": ("여의도", "Yeouido", "busiest sidewalk"),
    "L05": ("상암", "Sangam", "most open frontage (glass lobby, public space)"),
    "E21": ("보라매", "Boramae", "closed DC vs open neighbours"),
    "E17": ("상암", "Sangam", "planted, middle case"),
    "L02": ("양평", "Yangpyeong", "closed frontage vs neighbours"),
    "L01": ("용산", "Yongsan", "closed frontage, downtown"),
    "E28": ("화곡", "Hwagok", "planted buffer on a major road"),
}

for d in (CACHE, PRIVATE, PUBLIC):
    d.mkdir(parents=True, exist_ok=True)
