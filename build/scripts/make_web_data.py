#!/usr/bin/env python3
"""Writes web/nav.json (collision boxes, start pose, minimap mapping) and web/minimap.png from plan.json + plan_paper.png."""
import json, os
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plan = json.load(open(os.path.join(ROOT, "plan.json"))); sh = plan["sheet"]
WEB = os.path.join(ROOT, "web"); os.makedirs(WEB, exist_ok=True)
boxes = []
PASS = {"o_hall": None, "slider": (7.935, 12.065)}       # openings you can walk through (doors to other rooms stay closed)
for w in plan["walls"]:
    (x0, y0), (x1, y1) = w["start"], w["end"]; t = w["thickness"] / 2
    horiz = abs(y0 - y1) < 1e-9
    lo = (min(x0, x1) if horiz else min(y0, y1)) - w["ext_start"]; hi = (max(x0, x1) if horiz else max(y0, y1)) + w["ext_end"]
    gaps = []
    for o in plan["openings"]:
        if o["wall"] == w["id"] and o["id"] in PASS:
            gaps.append(PASS[o["id"]] or (o["lo"], o["hi"]))
    cur = lo; segs = []
    for a, b in sorted(gaps):
        if a > cur: segs.append((cur, a))
        cur = b
    if cur < hi: segs.append((cur, hi))
    for a, b in segs:
        boxes.append([a, y0 - t, b, y0 + t] if horiz else [x0 - t, a, x0 + t, b])
for f in plan["fixtures"]:
    if f.get("detail") == "rug": continue
    if f["type"] == "rect": boxes.append(list(f["rect"]))
    else:
        c, r = f["c"], f["r"] * 0.8; boxes.append([c[0] - r, c[1] - r, c[0] + r, c[1] + r])
q = plan["site"]["pool"]; boxes.append([q[0] - 0.1, q[1] - 0.1, q[2] + 0.1, q[3] + 0.1])
for p in plan["site"]["patio_posts"]: boxes.append([p[0] - 0.08, p[1] - 0.08, p[0] + 0.08, p[1] + 0.08])
boxes += [[-2, -9.5, -0.45, 0.2], [15.45, -9.5, 17, 0.2], [-2, -9.5, 17, -8.45]]      # hedges
# minimap: crop of the paper plan
wx0, wy0, wx1, wy1 = -0.9, -8.7, 15.9, 17.0
px = lambda x: sh["origin_px"][0] + x * sh["px_per_m"]; py = lambda y: sh["origin_px"][1] - y * sh["px_per_m"]
im = Image.open(os.path.join(ROOT, "plan_paper.png")).convert("RGB").crop((int(px(wx0)), int(py(wy1)), int(px(wx1)), int(py(wy0))))
im = im.resize((360, int(360 * im.size[1] / im.size[0])), Image.LANCZOS); im.save(os.path.join(WEB, "minimap.png"), optimize=True)
nav = dict(boxes=[[round(v, 3) for v in b] for b in boxes], start=dict(x=7.6, y=13.9, yaw_deg=180), eye=1.6, radius=0.24,
           minimap=dict(world=[wx0, wy0, wx1, wy1], w=im.size[0], h=im.size[1]),
           demo=[[7.6, 13.9], [7.6, 9.0], [8.9, 6.6], [9.3, 3.2], [10.2, 0.6], [10.6, -2.4]],
           zones=[dict(name="ENTRY", r=[6.4, 8.0, 8.8, 15.2]), dict(name="HALL", r=[8.8, 11.2, 10.8, 12.6]), dict(name="KITCHEN", r=[5.0, 3.8, 9.2, 8.0]),
                  dict(name="DINING", r=[5.0, 0.0, 9.2, 3.8]), dict(name="GREAT ROOM", r=[9.2, 0.0, 15.0, 8.0]), dict(name="PATIO", r=[5.0, -3.4, 15.0, 0.0]),
                  dict(name="POOL LAWN", r=[-0.5, -8.5, 15.5, 0.0])],
           # pendant centres (x, y, z, radius) for the "never fills the frame" check
           pendants=[[7.6, 12.0, 2.53, 0.105], [7.6, 9.4, 2.53, 0.105], [7.4, 4.9, 1.86, 0.15], [7.4, 5.7, 1.86, 0.15], [7.4, 6.5, 1.86, 0.15], [7.3, 2.1, 1.84, 0.42]],
           # capture route: time, x, y, look-at x, look-at y, pitch
           route=[[0.0, 7.6, 14.3, 7.6, 8.0, -0.07], [2.7, 7.8, 9.3, 7.3, 5.4, -0.09], [4.3, 8.78, 6.7, 7.35, 5.5, -0.10], [5.7, 9.3, 4.7, 11.5, 7.7, 0.02],
                  [7.1, 9.55, 3.5, 12.2, 6.6, -0.03], [8.5, 10.1, 0.7, 13.5, -1.7, -0.06], [9.7, 10.35, -1.9, 13.6, -1.2, -0.05], [11.0, 10.25, -2.55, 9.4, 4.5, 0.0], [12.0, 10.2, -2.65, 9.6, 5.5, 0.01]],
           taps=[[4.75, 9.3, 4.7], [7.2, 10.1, 0.7], [8.6, 10.35, -1.9]], swap_at=6.3)
json.dump(nav, open(os.path.join(WEB, "nav.json"), "w"))
print("nav boxes", len(boxes), "minimap", im.size)
