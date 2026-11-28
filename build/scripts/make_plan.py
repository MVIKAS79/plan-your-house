#!/usr/bin/env python3
"""Generates plan.json for Plan 2140 - The Linden. Metric. x = east on sheet, y = up on sheet.
Rear (great room / patio) is at y=0, street front at y=16.4."""
import json, os
H = 2.8
walls, openings, rooms, fixtures = [], [], [], []

def W(id, a, b, t, kind, es=0.0, ee=0.0):
    walls.append(dict(id=id, start=list(a), end=list(b), thickness=t, height=H, kind=kind, ext_start=es, ext_end=ee))

def O(id, wall, typ, lo, hi, sill, head, hinge=None, swing=0, note=""):
    w = next(x for x in walls if x["id"] == wall)
    horiz = abs(w["start"][1] - w["end"][1]) < 1e-9
    c = (lo + hi) / 2
    pos = [c, w["start"][1]] if horiz else [w["start"][0], c]
    openings.append(dict(id=id, wall=wall, type=typ, pos=pos, lo=lo, hi=hi, width=round(hi - lo, 3),
                         sill=sill, head=head, hinge=hinge, swing=swing, note=note))

# ---- exterior
W("S", (0.1, 0.1), (14.9, 0.1), 0.20, "exterior", 0.1, 0.1)
W("E", (14.9, 0.1), (14.9, 16.3), 0.20, "exterior", 0.1, 0.1)
W("W", (0.1, 0.1), (0.1, 16.3), 0.20, "exterior", 0.1, 0.1)
W("N1", (0.1, 16.3), (6.4, 16.3), 0.20, "exterior", 0.1, 0.08)
W("N2", (8.8, 16.3), (14.9, 16.3), 0.20, "exterior", 0.08, 0.1)
W("EN", (6.4, 15.2), (8.8, 15.2), 0.20, "exterior")
# ---- interior
W("I1", (5.0, 0.1), (5.0, 8.0), 0.12, "interior")
W("I2", (0.1, 5.0), (5.0, 5.0), 0.12, "interior")
W("I3", (2.9, 5.0), (2.9, 8.0), 0.12, "interior")
W("I4", (0.1, 8.0), (6.4, 8.0), 0.12, "interior", 0.0, 0.08)
W("I5", (3.4, 8.0), (3.4, 9.6), 0.12, "interior")
W("I6", (0.1, 9.6), (6.4, 9.6), 0.16, "interior")
W("I7", (6.4, 8.0), (6.4, 16.3), 0.16, "interior", 0.06, 0.1)
W("I8", (8.8, 8.0), (8.8, 16.3), 0.16, "interior", 0.06, 0.1)
W("I9", (8.8, 8.0), (14.9, 8.0), 0.12, "interior", 0.08, 0.0)
W("I10", (10.8, 8.0), (10.8, 12.6), 0.12, "interior")
W("I11", (8.8, 11.2), (10.8, 11.2), 0.12, "interior")
W("I12", (8.8, 12.6), (14.9, 12.6), 0.12, "interior")

# ---- openings (lo/hi = world coordinate range along the wall axis)
O("slider", "S", "slider", 5.7, 14.3, 0.0, 2.5, note="4-panel multi-slide, shown open")
O("w_prim_s", "S", "window", 1.3, 3.7, 0.6, 2.4)
O("w_prim_w", "W", "window", 1.6, 3.4, 0.6, 2.4)
O("w_pbath", "W", "window", 6.0, 7.0, 1.4, 2.2)
O("w_laundry", "W", "window", 8.45, 9.15, 1.4, 2.2)
O("w_great_e", "E", "window", 1.5, 4.3, 0.45, 2.4)
O("w_bed3", "E", "window", 9.3, 11.3, 0.6, 2.4)
O("w_bed2_e", "E", "window", 13.7, 15.3, 0.6, 2.4)
O("w_bed2_n", "N2", "window", 10.6, 13.4, 0.6, 2.4)
O("garage_door", "N1", "garage_door", 0.9, 5.7, 0.0, 2.25)
O("entry_door", "EN", "door", 7.3, 8.4, 0.0, 2.4, hinge="hi", swing=-1, note="front door")
O("sidelight", "EN", "window", 6.68, 7.08, 0.0, 2.4)
O("d_primary", "I1", "door", 3.6, 4.5, 0.0, 2.1, hinge="hi", swing=-1)
O("d_pbath", "I2", "door", 1.0, 1.8, 0.0, 2.1, hinge="lo", swing=1)
O("d_wic", "I2", "door", 3.5, 4.3, 0.0, 2.1, hinge="hi", swing=1)
O("d_laundry", "I5", "door", 8.4, 9.2, 0.0, 2.1, hinge="lo", swing=-1)
O("d_garage", "I6", "door", 4.6, 5.5, 0.0, 2.1, hinge="hi", swing=1)
O("d_mud", "I7", "door", 8.35, 9.25, 0.0, 2.1, hinge="hi", swing=-1)
O("o_hall", "I8", "opening", 11.35, 12.45, 0.0, 2.4, note="cased opening")
O("d_bed3", "I10", "door", 11.4, 12.2, 0.0, 2.1, hinge="lo", swing=1)
O("d_bath2", "I11", "door", 9.4, 10.2, 0.0, 2.1, hinge="lo", swing=-1)
O("d_bed2", "I12", "door", 9.4, 10.3, 0.0, 2.1, hinge="lo", swing=1)

def R(name, poly, floor, furnished=False, label=None, conditioned=True, short=None):
    a = 0
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    a = abs(a) / 2
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    rooms.append(dict(name=name, polygon=[list(p) for p in poly], area=round(a, 1), floor=floor, furnished=furnished,
                      label=list(label) if label else [cx, cy], conditioned=conditioned,
                      size=[round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)], short=short or name))

def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
R("Great Room", rect(5.0, 0, 15.0, 8.0), "oak", True, label=(11.3, 2.6))
R("Entry", rect(6.4, 8.0, 8.8, 15.2), "oak", True, label=(7.6, 10.0))
R("Primary Bedroom", rect(0, 0, 5.0, 5.0), "oak", label=(2.75, 0.95), short="Primary Bed")
R("Primary Bath", rect(0, 5.0, 2.9, 8.0), "tile", label=(1.8, 6.45))
R("Walk-in Closet", rect(2.9, 5.0, 5.0, 8.0), "oak", label=(3.95, 6.5), short="W.I.C.")
R("Laundry", rect(0, 8.0, 3.4, 9.6), "tile", label=(1.5, 9.15))
R("Mud Hall", rect(3.4, 8.0, 6.4, 9.6), "tile", label=(4.55, 9.02), short="Mud")
R("Bedroom 2", rect(8.8, 12.6, 15.0, 16.4), "oak", label=(11.0, 14.95))
R("Bedroom 3", rect(10.8, 8.0, 15.0, 12.6), "oak", label=(12.9, 11.9))
R("Bath 2", rect(8.8, 8.0, 10.8, 11.2), "tile", label=(9.55, 9.92))
R("Hall", rect(8.8, 11.2, 10.8, 12.6), "oak", label=(9.8, 11.9))
R("2-Car Garage", rect(0, 9.6, 6.4, 16.4), "concrete", conditioned=False, label=(3.2, 13.0), short="Garage")
R("Porch", rect(6.4, 15.2, 8.8, 16.4), "paver", conditioned=False, label=(7.6, 15.8))
R("Covered Patio", rect(5.0, -3.4, 15.0, 0), "paver", True, conditioned=False, label=(9.9, -1.75))

def F(id, typ, room, **kw): fixtures.append(dict(id=id, type=typ, room=room, **kw))
# great room / kitchen (shared by drawing and 3D build)
F("k_tall", "rect", "Great Room", rect=[5.06, 6.5, 5.71, 7.94], label="REF / OVEN")
F("k_counter", "rect", "Great Room", rect=[5.06, 4.6, 5.71, 6.5])
F("k_hob", "rect", "Great Room", rect=[5.14, 5.15, 5.6, 5.95], detail="hob")
F("island", "rect", "Great Room", rect=[6.85, 4.3, 7.95, 7.1])
F("island_sink", "rect", "Great Room", rect=[7.0, 5.95, 7.42, 6.65], detail="sink")
for i, y in enumerate((4.9, 5.7, 6.5)): F(f"stool{i}", "circle", "Great Room", c=[8.28, y], r=0.19)
F("dining", "rect", "Great Room", rect=[6.1, 1.6, 8.5, 2.6])
for i, x in enumerate((6.5, 7.3, 8.1)):
    F(f"chair_s{i}", "rect", "Great Room", rect=[x - 0.23, 1.02, x + 0.23, 1.5], detail="chair", facing=[0, 1])
    F(f"chair_n{i}", "rect", "Great Room", rect=[x - 0.23, 2.7, x + 0.23, 3.18], detail="chair", facing=[0, -1])
F("rug", "rect", "Great Room", rect=[9.8, 3.9, 13.5, 6.98], detail="rug")
F("sofa", "rect", "Great Room", rect=[10.3, 6.72, 12.9, 7.7], detail="sofa", facing=[0, -1])
F("coffee", "circle", "Great Room", c=[11.6, 5.6], r=0.5)
F("armchair", "rect", "Great Room", rect=[13.25, 4.35, 14.1, 5.2], detail="armchair", facing=[-1, 0.25])
F("pouf", "circle", "Great Room", c=[10.35, 4.7], r=0.3)
F("credenza", "rect", "Great Room", rect=[14.36, 5.0, 14.8, 7.0])
F("plant_a", "circle", "Great Room", c=[14.2, 0.85], r=0.27, detail="plant")
F("plant_b", "circle", "Great Room", c=[9.35, 7.45], r=0.24, detail="plant")
F("lamp", "circle", "Great Room", c=[13.22, 7.45], r=0.16)
# entry
F("console", "rect", "Entry", rect=[6.48, 10.8, 6.84, 12.5])
F("bench", "rect", "Entry", rect=[8.3, 13.2, 8.72, 14.7])
F("runner", "rect", "Entry", rect=[7.1, 10.8, 8.1, 13.8], detail="rug")
F("plant_c", "circle", "Entry", c=[6.85, 14.75], r=0.22, detail="plant")
# patio / yard
F("p_sofa", "rect", "Covered Patio", rect=[13.75, -3.0, 14.65, -0.8], detail="sofa", facing=[-1, 0])
F("p_table", "circle", "Covered Patio", c=[12.85, -1.9], r=0.4)
F("p_chair", "rect", "Covered Patio", rect=[12.45, -3.25, 13.25, -2.5], detail="armchair", facing=[0, 1])
F("p_lounger0", "rect", "Covered Patio", rect=[5.5, -2.9, 6.2, -0.9], detail="lounger")
F("p_lounger1", "rect", "Covered Patio", rect=[6.6, -2.9, 7.3, -0.9], detail="lounger")
F("planter0", "circle", "Covered Patio", c=[5.45, -0.5], r=0.25, detail="plant")
F("planter1", "circle", "Covered Patio", c=[14.55, -0.42], r=0.25, detail="plant")
# unfurnished rooms: simple fixtures (drawn on the plan; built as plain white blocks for the dollhouse view)
F("pb_tub", "rect", "Primary Bath", rect=[0.2, 7.1, 2.0, 7.94], detail="tub", h=0.55)
F("pb_vanity", "rect", "Primary Bath", rect=[0.2, 5.06, 0.75, 6.9], detail="vanity2", h=0.85)
F("pb_wc", "rect", "Primary Bath", rect=[2.25, 7.25, 2.65, 7.94], detail="wc", h=0.42)
F("wic_shelf_a", "rect", "Walk-in Closet", rect=[2.96, 5.5, 3.4, 7.94], detail="shelf", h=2.1)
F("wic_shelf_b", "rect", "Walk-in Closet", rect=[4.5, 5.06, 4.94, 7.94], detail="shelf", h=2.1)
F("l_wd", "rect", "Laundry", rect=[0.2, 8.06, 1.5, 8.7], detail="wd", h=0.9)
F("l_counter", "rect", "Laundry", rect=[1.5, 8.06, 2.9, 8.66], detail="counter", h=0.9)
F("m_bench", "rect", "Mud Hall", rect=[3.6, 8.06, 4.5, 8.44], detail="counter", h=0.45)
F("b2_tub", "rect", "Bath 2", rect=[8.88, 8.06, 10.74, 8.84], detail="tub", h=0.55)
F("b2_vanity", "rect", "Bath 2", rect=[10.22, 9.2, 10.74, 10.4], detail="vanity", h=0.85)
F("b2_wc", "rect", "Bath 2", rect=[8.88, 8.98, 9.56, 9.38], detail="wc_e", h=0.42)
F("bed1", "rect", "Primary Bedroom", rect=[0.2, 1.55, 2.3, 3.45], detail="bed", facing=[1, 0], h=0.55)
F("bed2", "rect", "Bedroom 2", rect=[12.75, 14.3, 14.8, 15.9], detail="bed", facing=[-1, 0], h=0.5)
F("bed3", "rect", "Bedroom 3", rect=[12.75, 8.3, 14.8, 9.9], detail="bed", facing=[-1, 0], h=0.5)
F("b2_closet", "rect", "Bedroom 2", rect=[8.88, 13.9, 9.45, 16.2], detail="shelf", h=2.1)
F("b3_closet", "rect", "Bedroom 3", rect=[10.86, 8.06, 11.45, 10.6], detail="shelf", h=2.1)

site = dict(
    patio=[5.0, -3.4, 15.0, 0.0], patio_posts=[[5.15, -3.25], [14.85, -3.25]],
    pool=[6.6, -7.8, 13.4, -4.6], lawn=[0.0, -8.2, 15.0, 0.0],
    roof=[-0.5, -3.7, 15.5, 16.9], roof_thickness=0.32,
    sun_from="lower-left of sheet (south-west)", north_deg_from_up=-35,
)
PXM = 53.0; SW, SH = 2400, 1700
cx, cy = 7.5, 4.1
sheet = dict(width_px=SW, height_px=SH, px_per_m=PXM, origin_px=[SW / 2 - cx * PXM, SH / 2 + cy * PXM],
             note="pixel = (origin_px[0] + x*px_per_m, origin_px[1] - y*px_per_m)",
             world_rect=[cx - SW / 2 / PXM, cy - SH / 2 / PXM, cx + SW / 2 / PXM, cy + SH / 2 / PXM])
cond = round(sum(r["area"] for r in rooms if r["conditioned"]), 1)
plan = dict(name="Plan 2140 — The Linden", units="m", storeys=1, wall_height=H,
            conditioned_area_m2=cond, conditioned_area_sqft=round(cond * 10.7639),
            footprint=[15.0, 16.4], walls=walls, openings=openings, rooms=rooms, fixtures=fixtures, site=site, sheet=sheet)
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plan.json")
json.dump(plan, open(out, "w"), indent=1, ensure_ascii=False)
print("wrote", out, "conditioned", cond, "m2 =", plan["conditioned_area_sqft"], "sqft;", len(walls), "walls", len(openings), "openings", len(rooms), "rooms")
