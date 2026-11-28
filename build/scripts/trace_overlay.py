#!/usr/bin/env python3
"""Proves the trace: rasterises the walls of plan.json (independently of the drawing code, with numpy)
and compares them with the dark wall poche detected in plan_paper.png. Writes trace_overlay.png."""
import json, os
import numpy as np
from PIL import Image, ImageFilter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plan = json.load(open(os.path.join(ROOT, "plan.json"))); sh = plan["sheet"]
im = Image.open(os.path.join(ROOT, "plan_paper.png")).convert("RGB"); a = np.asarray(im).astype(np.float32)
Hh, Ww = a.shape[:2]
# 1) ink poche detected from the picture: dark pixels, then a 3 px erosion + dilation to drop thin lines and text
dark = (a.mean(axis=2) < 110)
dm = Image.fromarray((dark * 255).astype(np.uint8))
poche = np.asarray(dm.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))) > 127
# 2) walls from plan.json, sampled at pixel centres
xs = (np.arange(Ww) + 0.5 - sh["origin_px"][0]) / sh["px_per_m"]; ys = (sh["origin_px"][1] - (np.arange(Hh) + 0.5)) / sh["px_per_m"]
X, Y = np.meshgrid(xs, ys)
mask = np.zeros((Hh, Ww), bool); wm = {w["id"]: w for w in plan["walls"]}
def wrect(w):
    (x0, y0), (x1, y1) = w["start"], w["end"]; t = w["thickness"] / 2
    if abs(y0 - y1) < 1e-9: return min(x0, x1) - w["ext_start"], y0 - t, max(x0, x1) + w["ext_end"], y0 + t
    return x0 - t, min(y0, y1) - w["ext_start"], x0 + t, max(y0, y1) + w["ext_end"]
for w in plan["walls"]:
    x0, y0, x1, y1 = wrect(w); mask |= (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
for o in plan["openings"]:
    w = wm[o["wall"]]; t = w["thickness"] / 2 + 0.01
    if abs(w["start"][1] - w["end"][1]) < 1e-9: mask &= ~((X > o["lo"]) & (X < o["hi"]) & (abs(Y - w["start"][1]) < t))
    else: mask &= ~((Y > o["lo"]) & (Y < o["hi"]) & (abs(X - w["start"][0]) < t))
# restrict the comparison to the house footprint (the legend swatch and scale bar are also solid ink)
roi = (X > -0.5) & (X < 15.5) & (Y > -0.5) & (Y < 16.9)
p = poche & roi; m = mask & roi
inter = (p & m).sum(); iou = inter / (p | m).sum()
res = dict(traced_wall_px=int(m.sum()), drawn_poche_px=int(p.sum()), traced_on_ink_pct=round(100 * inter / m.sum(), 2),
           ink_covered_by_trace_pct=round(100 * inter / p.sum(), 2), iou_pct=round(100 * iou, 2))
# tolerance version: allow 1 px (19 mm) of anti-aliasing slack
m1 = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 127
p1 = np.asarray(Image.fromarray((p * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 127
res["traced_on_ink_within_1px_pct"] = round(100 * (m & p1).sum() / m.sum(), 2); res["ink_covered_within_1px_pct"] = round(100 * (p & m1).sum() / p.sum(), 2)
print(json.dumps(res)); json.dump(res, open(os.path.join(ROOT, "tests", "trace_overlap.json"), "w"), indent=1)
# overlay: faded drawing + orange trace (fill 55 %, solid outline)
base = a * 0.45 + 255 * 0.55; org = np.array([220, 101, 48], np.float32)
out = base.copy(); out[mask] = base[mask] * 0.25 + org * 0.75
edge = mask & ~(np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5))) > 127)
out[edge] = org * 0.82
Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(os.path.join(ROOT, "trace_overlay.png"), optimize=True)
