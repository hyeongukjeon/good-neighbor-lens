"""Colour overlay of a SAM 3 label map on its (face-blurred) image."""
from __future__ import annotations

import numpy as np
from PIL import Image

from pipeline.frontage import PROMPTS

COLORS = {
    "sidewalk": (230, 200, 120),
    "building": (150, 150, 165),
    "wall": (105, 105, 120),
    "window": (80, 170, 255),
    "glass curtain wall": (80, 170, 255),
    "fence": (255, 150, 40),
    "security gate": (255, 90, 20),
    "shrub": (90, 200, 90),
    "street tree": (30, 150, 60),
    "bench": (200, 120, 255),
    "air conditioner outdoor unit": (235, 30, 45),
    "cooling tower": (235, 30, 45),
    "generator": (180, 0, 90),
    "person": (0, 220, 230),
}
LUT = np.zeros((256, 3), np.uint8)
for i, p in enumerate(PROMPTS):
    LUT[i + 1] = COLORS[p]


def overlay(img: Image.Image, label: np.ndarray, alpha: float = 0.5) -> Image.Image:
    base = np.asarray(img.convert("RGB")).astype(np.float32)
    col = LUT[label].astype(np.float32)
    m = (label > 0)[..., None]
    out = np.where(m, base * (1 - alpha) + col * alpha, base)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))
