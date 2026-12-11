"""Run the GPU steps one after another (8 GB VRAM cannot hold SAM 3 and YOLO side by side).
python -m pipeline.run_gpu [frontage] [people]"""
import gc
import sys

import torch

from pipeline.config import SITES

steps = sys.argv[1:] or ["frontage", "people"]
if "frontage" in steps:
    from pipeline import frontage

    seg = frontage.Segmenter()
    for s in SITES:
        frontage.run(s, "both", None, seg)
    del seg
    gc.collect()
    torch.cuda.empty_cache()
if "people" in steps:
    from pipeline import people

    for s in SITES:
        people.run(s)
print("GPU steps done", flush=True)
