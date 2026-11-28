"""Builds Plan 2140 - The Linden from plan.json and saves house.blend.
Run:  blender -b -P build_house.py
Everything is procedural: walls with real openings, floors, roof/ceiling, glass, frames, furniture,
materials, sun + sky. No downloaded assets."""
import bpy, bmesh, json, math, os, random, sys
from mathutils import Vector, Matrix, Euler

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import hb_lib as hb
from hb_lib import srgb, box, boxes, soft_box, cyl, lathe, tube, coll, empty

random.seed(2140)
plan = json.load(open(os.path.join(ROOT, "plan.json")))
H = plan["wall_height"]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

C_WALL, C_FLOOR, C_ROOF, C_FURN = coll("Walls"), coll("Floors"), coll("Roof"), coll("Furniture")
C_SITE, C_GROUND, C_BACK, C_LIGHT = coll("Site"), coll("Ground"), coll("Backdrop"), coll("Lights")

# ---------------------------------------------------------------- materials
M = {}
M["plaster"] = hb.mat_plaster()
M["ceiling"] = hb.mat_plain("ceiling", "#F3EEE3", 0.9)
M["oak_floor"] = hb.mat_oak_floor()
M["oak_x"], M["oak_y"], M["oak_z"] = hb.mat_oak("oak_x", "X"), hb.mat_oak("oak_y", "Y"), hb.mat_oak("oak_z", "Z")
M["oak_dark"] = hb.mat_oak("oak_dark", "Z", tone=-0.35)
M["stone"] = hb.mat_stone()
M["tile"] = hb.mat_stone("tile", "#DDD6C8", "#C9C0AE", 0.35, world=True, reveal=True, grid=(0.6, 0.6))
M["paver"] = hb.mat_stone("paver", "#D8D0C0", "#C4BAA6", 0.6, world=True, reveal=True, grid=(1.0, 0.85))
M["coping"] = hb.mat_stone("coping", "#E2DACB", "#CEC4B2", 0.5, world=True)
M["concrete"] = hb.mat_stone("concrete", "#BDB8AE", "#AAA498", 0.55, world=True, reveal=True)
M["steel"] = hb.mat_plain("black_steel", "#1B1B1C", 0.42)
M["glass"] = hb.mat_glass()
M["water"] = hb.mat_water()
M["pool_tile"] = hb.mat_stone("pool_tile", "#8FD0D2", "#7CC2C6", 0.3, world=True, grid=(0.3, 0.3))
_pb = [n for n in M["pool_tile"].node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]
_pb.name = "PB"; _pb.inputs["Emission Color"].default_value = srgb("#6FD8DC"); _pb.inputs["Emission Strength"].default_value = 0.0   # pool lights, switched on by render.py for eye-level shots
M["linen_terra"] = hb.mat_fabric("linen_terracotta", "#C7653A", "#9A3D1A", slub=0.55)
M["linen_cream"] = hb.mat_fabric("linen_cream", "#E9E1D1", "#D5CBB6", slub=0.4)
M["boucle"] = hb.mat_fabric("boucle_cream", "#EDE6D8", "#D9CFBC", weave=90.0, slub=0.2, bump=0.9, sheen=0.5)
M["linen_ochre"] = hb.mat_fabric("linen_ochre", "#C99A4B", "#A87A33", slub=0.5)
M["linen_sage"] = hb.mat_fabric("linen_sage", "#8C9478", "#6F775E", slub=0.5)
M["outdoor"] = hb.mat_fabric("outdoor_canvas", "#E7DFD0", "#D3C9B5", slub=0.3)
M["rug"] = hb.mat_rug()
M["leaf"] = hb.mat_leaf()
M["leaf_olive"] = hb.mat_leaf("leaf_olive", "#5F7350", "#8E9C74")
M["leaf_hedge"] = hb.mat_leaf("leaf_hedge", "#34521F", "#5C7A2E")
M["bark"] = hb.mat_plain("bark", "#5B4632", 0.8)
M["ceramic"] = hb.mat_plain("ceramic_white", "#EDE7DB", 0.35)
M["ceramic_terra"] = hb.mat_plain("ceramic_terracotta", "#B8693F", 0.6)
M["ceramic_black"] = hb.mat_plain("ceramic_black", "#232221", 0.45)
M["ceramic_sand"] = hb.mat_plain("ceramic_sand", "#CDBA9B", 0.55)
M["white_paint"] = hb.mat_plain("door_paint", "#EFEAE0", 0.5)
M["fixture_white"] = hb.mat_plain("fixture_white", "#F2EFE8", 0.35)
M["bedding"] = hb.mat_fabric("bedding", "#EEE9DF", "#DCD4C4", slub=0.2)
M["black_glass"] = hb.mat_plain("black_glass", "#0B0B0C", 0.08)
M["chrome_dark"] = hb.mat_plain("tap_black", "#151515", 0.3, 1.0)
M["brass"] = hb.mat_plain("brass", "#B08A4A", 0.3, 1.0)
M["mirror"] = hb.mat_plain("mirror", "#F2F2F2", 0.02, 1.0)
M["roof_top"] = hb.mat_plain("roof_top", "#D9D4C8", 0.8)
M["fascia"] = hb.mat_plain("fascia", "#26241F", 0.4)
M["garage"] = hb.mat_plain("garage_door", "#3A3733", 0.5)
M["felt"] = hb.mat_plain("acoustic_felt", "#4A4038", 0.95)
M["bulb"] = hb.mat_emit("bulb", srgb("#FFC784"), 60.0)
M["led"] = hb.mat_emit("led_strip", srgb("#FFD3A0"), 6.0)
M["opal"] = hb.mat_emit("opal_globe", srgb("#FFD9AE"), 9.0)
M["shade"] = hb.mat_shade()
M["lawn"] = hb.mat_lawn()
M["art"] = hb.mat_art()
M["fruit"] = hb.mat_plain("fruit", "#E08A2E", 0.45)
M["lemon"] = hb.mat_plain("lemon", "#E3C546", 0.45)
TEX = os.path.join(ROOT, "tex", "plan_paper_4800.png")
M["paper"] = hb.mat_paper("paper", TEX)
M["paper_patch"] = hb.mat_paper("paper_patch", TEX, reveal=True)
BOOKC = ["#D9CFBF", "#B5653C", "#7C8769", "#2E2C2A", "#C9A050", "#E9E3D6", "#8A4A2B", "#56606B"]
for i, hx in enumerate(BOOKC):
    M[f"book{i}"] = hb.mat_plain(f"book{i}", hx, 0.7)
M["pages"] = hb.mat_plain("pages", "#F1ECDF", 0.9)
M["ink"] = hb.mat_plain("wall_cut_ink", "#2A2826", 0.9)

# ---------------------------------------------------------------- walls
wallmap = {w["id"]: w for w in plan["walls"]}
ext_order = ["S", "E", "N2", "EN", "N1", "W"]


def wall_axis(w):
    horiz = abs(w["start"][1] - w["end"][1]) < 1e-9
    if horiz:
        return True, w["start"][1], min(w["start"][0], w["end"][0]) - w["ext_start"], max(w["start"][0], w["end"][0]) + w["ext_end"]
    return False, w["start"][0], min(w["start"][1], w["end"][1]) - w["ext_start"], max(w["start"][1], w["end"][1]) + w["ext_end"]


def wb(w, u0, u1, v0, v1, z0, z1):
    horiz, c, _, _ = wall_axis(w)
    return (u0, c + v0, z0, u1, c + v1, z1) if horiz else (c + v0, u0, z0, c + v1, u1, z1)


wall_empties = {}
centre = Vector((7.5, 8.2))
int_sorted = sorted([w for w in plan["walls"] if w["kind"] == "interior"], key=lambda w: (Vector(w["start"]) + Vector(w["end"])).length)
order_ids = ext_order + [w["id"] for w in int_sorted]
for w in plan["walls"]:
    horiz, c, u0, u1 = wall_axis(w)
    t = w["thickness"] / 2
    mid = ((u0 + u1) / 2, c, 0) if horiz else (c, (u0 + u1) / 2, 0)
    e = empty("WALL_" + w["id"], mid, C_WALL, anim="wall", order=order_ids.index(w["id"]) / (len(order_ids) - 1))
    wall_empties[w["id"]] = e
    ops = sorted([o for o in plan["openings"] if o["wall"] == w["id"]], key=lambda o: o["lo"])
    pieces = []
    cur = u0
    for o in ops:
        if o["lo"] > cur:
            pieces.append(wb(w, cur, o["lo"], -t, t, 0, H))
        if o["sill"] > 0:
            pieces.append(wb(w, o["lo"], o["hi"], -t, t, 0, o["sill"]))
        if o["head"] < H:
            pieces.append(wb(w, o["lo"], o["hi"], -t, t, o["head"], H))
        cur = o["hi"]
    if cur < u1:
        pieces.append(wb(w, cur, u1, -t, t, 0, H))
    wob = boxes("wall_" + w["id"], pieces, M["plaster"], C_WALL, e)
    sk = []
    for pc in pieces:
        if pc[2] == 0:
            if horiz: sk += [(pc[0], pc[1] - 0.012, 0.02, pc[3], pc[1], 0.09), (pc[0], pc[4], 0.02, pc[3], pc[4] + 0.012, 0.09)]
            else: sk += [(pc[0] - 0.012, pc[1], 0.02, pc[0], pc[4], 0.09), (pc[3], pc[1], 0.02, pc[3] + 0.012, pc[4], 0.09)]
    boxes("skirting_" + w["id"], sk, M["white_paint"], C_WALL, e)
    wob.data.materials.append(M["ink"])          # section-cut top, same ink as the drawing
    for pg in wob.data.polygons:
        if pg.normal.z > 0.9 and pg.center.z > H - 0.01:
            pg.material_index = 1
    for o in ops:
        lo, hi, s, hd, typ = o["lo"], o["hi"], o["sill"], o["head"], o["type"]
        nm = o["id"]
        if typ == "window":
            f = 0.045
            fr = [wb(w, lo, lo + f, -0.035, 0.035, s, hd), wb(w, hi - f, hi, -0.035, 0.035, s, hd), wb(w, lo, hi, -0.035, 0.035, s, s + f), wb(w, lo, hi, -0.035, 0.035, hd - f, hd)]
            n = max(1, round((hi - lo) / 1.0))
            for k in range(1, n):
                u = lo + (hi - lo) * k / n
                fr.append(wb(w, u - 0.018, u + 0.018, -0.03, 0.03, s, hd))
            boxes("frame_" + nm, fr, M["steel"], C_WALL, e, bevel=0.003)
            boxes("glass_" + nm, [wb(w, lo + 0.02, hi - 0.02, -0.006, 0.006, s + 0.02, hd - 0.02)], M["glass"], C_WALL, e)
            if w["kind"] == "exterior" and s > 0:   # slim stone sill inside
                boxes("sill_" + nm, [wb(w, lo - 0.02, hi + 0.02, -t - 0.015, t + 0.015, s - 0.03, s)], M["coping"], C_WALL, e, bevel=0.003)
        elif typ == "door":
            front = nm == "entry_door"
            fm = M["steel"] if front else M["white_paint"]
            j = 0.035
            boxes("jamb_" + nm, [wb(w, lo, lo + j, -t - 0.012, t + 0.012, 0, hd), wb(w, hi - j, hi, -t - 0.012, t + 0.012, 0, hd), wb(w, lo, hi, -t - 0.012, t + 0.012, hd - j, hd)], fm, C_WALL, e, bevel=0.003)
            boxes("leaf_" + nm, [wb(w, lo + j + 0.003, hi - j - 0.003, -0.022, 0.022, 0.008, hd - j - 0.003)], M["oak_z"] if front else M["white_paint"], C_WALL, e, bevel=0.002)
            hu = (hi - j - 0.09) if o["hinge"] == "lo" else (lo + j + 0.09)
            hs = [wb(w, hu - 0.012, hu + 0.012, -0.065, 0.065, 0.99, 1.015)]
            for sgn in (-1, 1):
                d = -0.11 if o["hinge"] == "lo" else 0.11
                hs.append(wb(w, min(hu, hu + d), max(hu, hu + d), sgn * 0.052, sgn * 0.066, 0.992, 1.012))
            if front:
                hs = [wb(w, hu - 0.014, hu + 0.014, -0.085, -0.06, 0.75, 1.35), wb(w, hu - 0.014, hu + 0.014, 0.06, 0.085, 0.75, 1.35)]
            boxes("handle_" + nm, hs, M["steel"], C_WALL, e, bevel=0.003)
        elif typ == "opening":
            j = 0.02
            boxes("casing_" + nm, [wb(w, lo, lo + j, -t - 0.01, t + 0.01, 0, hd), wb(w, hi - j, hi, -t - 0.01, t + 0.01, 0, hd), wb(w, lo, hi, -t - 0.01, t + 0.01, hd - j, hd)], M["white_paint"], C_WALL, e, bevel=0.003)
        elif typ == "garage_door":
            pcs = []
            n = 5
            for k in range(n):
                z0 = hd * k / n + 0.006
                pcs.append(wb(w, lo + 0.01, hi - 0.01, 0.02, 0.06, z0, hd * (k + 1) / n - 0.006))
            boxes("garage_panels", pcs, M["garage"], C_WALL, e, bevel=0.004)
            boxes("garage_back", [wb(w, lo, hi, 0.0, 0.03, 0, hd)], M["steel"], C_WALL, e)
        elif typ == "slider":
            # head + jamb frame, floor track; 4 panels: 1 and 4 fixed (outer track), 2 and 3 slid open over them (inner track)
            fr = [wb(w, lo, lo + 0.05, -0.08, 0.08, 0, hd), wb(w, hi - 0.05, hi, -0.08, 0.08, 0, hd), wb(w, lo, hi, -0.08, 0.08, hd - 0.06, hd), wb(w, lo, hi, -0.08, 0.08, 0.0, 0.012)]
            pw = (hi - lo - 0.1) / 4
            gl = []
            for (a, off) in ((lo + 0.05, -0.04), (lo + 0.11, 0.025), (hi - 0.05 - pw, -0.04), (hi - 0.11 - pw, 0.025)):
                b_ = a + pw
                st = 0.045
                fr += [wb(w, a, a + st, off - 0.022, off + 0.022, 0.012, hd - 0.06), wb(w, b_ - st, b_, off - 0.022, off + 0.022, 0.012, hd - 0.06),
                       wb(w, a, b_, off - 0.022, off + 0.022, 0.012, 0.012 + 0.06), wb(w, a, b_, off - 0.022, off + 0.022, hd - 0.06 - st, hd - 0.06)]
                gl.append(wb(w, a + st, b_ - st, off - 0.007, off + 0.007, 0.07, hd - 0.105))
            boxes("frame_slider", fr, M["steel"], C_WALL, e, bevel=0.003)
            boxes("glass_slider", gl, M["glass"], C_WALL, e)
            plan.setdefault("_slider_clear", [lo + 0.11 + pw, hi - 0.11 - pw])

# patio posts (rise with the walls)
pe = empty("WALL_posts", (10.0, -3.25, 0), C_WALL, anim="wall", order=0.15)
boxes("patio_posts", [(x - 0.05, y - 0.05, 0, x + 0.05, y + 0.05, H + 0.1) for (x, y) in plan["site"]["patio_posts"]], M["steel"], C_WALL, pe, bevel=0.004)

# ---------------------------------------------------------------- floors
FLOOR_MAT = {"oak": "oak_floor", "tile": "tile", "concrete": "concrete", "paver": "paver"}
for i, r in enumerate(plan["rooms"]):
    xs = [p[0] for p in r["polygon"]]; ys = [p[1] for p in r["polygon"]]
    ob = box("floor_" + r["name"].replace(" ", "_"), min(xs), min(ys), 0.004, max(xs), max(ys), 0.04 if r["floor"] == "paver" else 0.02, M[FLOOR_MAT[r["floor"]]], C_FLOOR)
    ob["anim"] = "floor"
    ob["order"] = ((min(ys) + max(ys)) / 2 + 3.4) / 20.0

# ---------------------------------------------------------------- roof assembly (drops as one piece in the hero shot)
RE = empty("ROOF", (7.5, 6.6, 0), C_ROOF, anim="roof")
rx0, ry0, rx1, ry1 = plan["site"]["roof"]
box("ceiling_slab", 0.0, 0.0, H, 15.0, 16.4, H + 0.1, M["ceiling"], C_ROOF, RE)
box("roof_slab", rx0, ry0, H + 0.1, rx1, ry1, H + 0.38, M["plaster"], C_ROOF, RE)
box("roof_membrane", rx0 + 0.06, ry0 + 0.06, H + 0.38, rx1 - 0.06, ry1 - 0.06, H + 0.39, M["roof_top"], C_ROOF, RE)
boxes("fascia", [(rx0 - 0.025, ry0 - 0.025, H + 0.07, rx1 + 0.025, ry0, H + 0.42), (rx0 - 0.025, ry1, H + 0.07, rx1 + 0.025, ry1 + 0.025, H + 0.42),
                 (rx0 - 0.025, ry0, H + 0.07, rx0, ry1, H + 0.42), (rx1, ry0, H + 0.07, rx1 + 0.025, ry1, H + 0.42)], M["fascia"], C_ROOF, RE, bevel=0.004)
# patio + eaves soffit in oak boards
pl = []
y = ry0 + 0.02
while y < -0.02:
    pl.append((5.0, y, H + 0.06, 15.0, min(y + 0.135, -0.01), H + 0.1)); y += 0.142
boxes("patio_soffit", pl, M["oak_x"], C_ROOF, RE)
# oak slat ceiling: kitchen/dining band of the great room and the entry hall, over black acoustic felt
box("slat_backing_a", 5.06, 0.2, H - 0.03, 14.8, 7.94, H, M["felt"], C_ROOF, RE)
box("slat_backing_b", 6.48, 7.94, H - 0.03, 8.72, 15.1, H, M["felt"], C_ROOF, RE)
sl = []
x = 5.085
while x < 14.78:
    y1 = 15.1 if 6.5 < x < 8.69 else 7.94
    sl.append((x, 0.2, H - 0.085, x + 0.055, y1, H - 0.03)); x += 0.088
boxes("oak_slats", sl, M["oak_y"], C_ROOF, RE)


def pendant(x, y, drop, r=0.15, kind="dome"):
    zb = H - 0.085 - drop
    ztop = H - 0.03
    cyl(f"pend_cord_{x}_{y}", x, y, zb + 0.16, ztop, 0.004, M["steel"], C_ROOF, RE, segs=8)
    cyl(f"pend_rose_{x}_{y}", x, y, ztop - 0.115, ztop - 0.085, 0.05, M["steel"], C_ROOF, RE, segs=24)
    if kind == "dome":
        prof = [(0.02, 0.2), (0.035, 0.19), (r * 0.6, 0.15), (r * 0.92, 0.08), (r, 0.0), (r - 0.006, 0.0), (r * 0.9, 0.075), (r * 0.58, 0.14), (0.03, 0.18)]
        lathe(f"pend_shade_{x}_{y}", prof, x, y, zb, M["steel"], C_ROOF, RE)
        lathe(f"pend_inner_{x}_{y}", [(r - 0.008, 0.002), (r * 0.9 - 0.004, 0.073), (r * 0.58, 0.136), (0.03, 0.172)], x, y, zb, M["brass"], C_ROOF, RE)
        lathe(f"pend_bulb_{x}_{y}", [(0.0, 0.03), (0.03, 0.045), (0.04, 0.075), (0.03, 0.105), (0.0, 0.12)], x, y, zb, M["bulb"], C_ROOF, RE, segs=16)
    elif kind == "drum":
        lathe(f"pend_shade_{x}_{y}", [(r * 0.86, 0.34), (r, 0.0), (r - 0.004, 0.0), (r * 0.86 - 0.004, 0.34)], x, y, zb, M["shade"], C_ROOF, RE)
        lathe(f"pend_top_{x}_{y}", [(0.0, 0.335), (r * 0.86, 0.34)], x, y, zb, M["shade"], C_ROOF, RE)
        lathe(f"pend_bulb_{x}_{y}", [(0.0, 0.1), (0.05, 0.13), (0.065, 0.18), (0.05, 0.23), (0.0, 0.26)], x, y, zb, M["bulb"], C_ROOF, RE, segs=16)
    else:
        lathe(f"pend_globe_{x}_{y}", [(0.0, 0.0)] + [(r * math.sin(math.pi * k / 12), r - r * math.cos(math.pi * k / 12)) for k in range(1, 12)] + [(0.0, 2 * r)], x, y, zb - 0.02, M["opal"], C_ROOF, RE, segs=32)


for yy in (4.9, 5.7, 6.5):
    pendant(7.4, yy, 0.95, 0.15, "dome")
pendant(7.3, 2.1, 1.05, 0.42, "drum")
pendant(7.6, 12.0, 0.28, 0.105, "globe")     # kept high and small: at eye height they filled the phone frame
pendant(7.6, 9.4, 0.28, 0.105, "globe")
boxes("patio_downlights", [(x - 0.05, -1.75, H + 0.052, x + 0.05, -1.65, H + 0.06) for x in (6.5, 8.8, 11.2, 13.5)], M["led"], C_ROOF, RE)

# ---------------------------------------------------------------- furniture helpers (local coordinates)
hb.LOCAL[0] = True


def G(name, x, y, rot=0.0, order=None):
    e = empty("FURN_" + name, (x, y, 0.04 if y < 0 else 0.02), C_FURN, anim="furn", order=order if order is not None else random.random())
    e.rotation_euler = Euler((0, 0, rot))
    return e


def face_rot(f):
    return math.atan2(f[0], -f[1])


def fix(id):
    return next(f for f in plan["fixtures"] if f["id"] == id)


def rc(id):
    x0, y0, x1, y1 = fix(id)["rect"]
    return (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0


def book(e, x, y, z, w, d, t, rot, k):
    m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rot, 4, "Z")
    bm = bmesh.new(); hb.bm_box(bm, -w / 2, -d / 2, 0, w / 2, d / 2, t, m)
    hb.mesh_obj("book", bm, M[f"book{k % len(BOOKC)}"], C_FURN, e)
    bm = bmesh.new(); hb.bm_box(bm, -w / 2 + 0.004, -d / 2 - 0.0015, 0.003, w / 2 + 0.0015, d / 2 + 0.0015, t - 0.003, m)
    hb.mesh_obj("pages", bm, M["pages"], C_FURN, e)


def book_stack(e, x, y, z, n=3, base=0):
    for i in range(n):
        t = random.uniform(0.022, 0.04)
        book(e, x + random.uniform(-0.01, 0.01), y + random.uniform(-0.01, 0.01), z, random.uniform(0.2, 0.26) - i * 0.012, random.uniform(0.27, 0.32) - i * 0.015, t, random.uniform(-0.25, 0.25), base + i)
        z += t
    return z


def bowl(e, x, y, z, r=0.16, h=0.08, mat="ceramic"):
    prof = [(0.0, 0.0), (r * 0.45, 0.0), (r * 0.8, h * 0.45), (r, h), (r - 0.008, h), (r * 0.78, h * 0.5), (r * 0.42, 0.012), (0.0, 0.012)]
    return lathe("bowl", prof, x, y, z, M[mat], C_FURN, e)


def vase(e, x, y, z, r=0.07, h=0.28, mat="ceramic", neck=0.4):
    prof = [(0.0, 0.0), (r * 0.7, 0.0), (r, h * 0.3), (r * 0.9, h * 0.6), (r * neck, h * 0.88), (r * neck * 1.15, h), (r * neck, h), (r * neck * 0.8, h * 0.9)]
    return lathe("vase", prof, x, y, z, M[mat], C_FURN, e)


def branches(e, x, y, z, n=5, h=0.6, leaf="leaf_olive", lsize=0.07):
    bm = bmesh.new()
    for i in range(n):
        a = random.uniform(0, 2 * math.pi); lean = random.uniform(0.15, 0.4)
        p1 = Vector((x, y, z)); p3 = Vector((x + math.cos(a) * lean * h, y + math.sin(a) * lean * h, z + h * random.uniform(0.75, 1.1)))
        p2 = (p1 + p3) / 2 + Vector((math.cos(a) * 0.05, math.sin(a) * 0.05, 0.05))
        tube("twig", [p1, p2, p3], 0.0035, M["bark"], C_FURN, e)
        for k in range(9):
            t = random.uniform(0.3, 1.0)
            p = p1.lerp(p2, t * 2) if t < 0.5 else p2.lerp(p3, t * 2 - 1)
            m = Matrix.Translation(p) @ Euler((random.uniform(-0.6, 0.9), 0, random.uniform(0, 6.28))).to_matrix().to_4x4()
            hb.leaf_bm(bm, m, lsize * random.uniform(0.7, 1.2), lsize * 0.42, droop=0.15)
    hb.mesh_obj("twig_leaves", bm, M[leaf], C_FURN, e)


def pot(e, r=0.24, h=0.42, mat="ceramic", taper=0.78):
    prof = [(0.0, 0.0), (r * taper, 0.0), (r, h), (r - 0.02, h), (r - 0.025, h - 0.05), (0.0, h - 0.05)]
    lathe("pot", prof, 0, 0, 0, M[mat], C_FURN, e)
    cyl("soil", 0, 0, h - 0.06, h - 0.045, r - 0.022, M["bark"], C_FURN, e, segs=24)


def plant_ficus(name, x, y, height=1.9, pot_mat="ceramic", order=None, r=0.24, c=None):
    e = G(name, x, y, order=order)
    ph = 0.42
    pot(e, r, ph, pot_mat)
    bm = bmesh.new()
    nst = 3
    for s in range(nst):
        a0 = s * 2.1 + random.uniform(-0.3, 0.3)
        top = Vector((math.cos(a0) * random.uniform(0.12, 0.3), math.sin(a0) * random.uniform(0.12, 0.3), height * random.uniform(0.8, 1.0)))
        base = Vector((math.cos(a0) * 0.04, math.sin(a0) * 0.04, ph - 0.06))
        midp = (base + top) / 2 + Vector((random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), 0))
        tube("stem", [base, midp, top], 0.011, M["bark"], C_FURN, e)
        nl = 13
        for k in range(nl):
            t = 0.28 + 0.72 * k / (nl - 1)
            p = base.lerp(midp, t * 2) if t < 0.5 else midp.lerp(top, t * 2 - 1)
            ang = k * 2.4 + s
            L = random.uniform(0.2, 0.3) * (1.0 if t < 0.9 else 0.75)
            m = Matrix.Translation(p) @ Euler((random.uniform(0.15, 0.7), 0, ang), "XYZ").to_matrix().to_4x4()
            hb.leaf_bm(bm, m, L, L * 0.55, fold=0.12, droop=random.uniform(0.15, 0.4))
    ob = hb.mesh_obj("leaves", bm, M["leaf"], C_FURN, e, smooth=True)
    return e


def plant_olive(name, x, y, height=1.7, pot_mat="ceramic_terra", order=None, r=0.25, collection=None):
    e = G(name, x, y, order=order)
    ph = 0.45
    pot(e, r, ph, pot_mat, taper=0.7)
    trunk_top = Vector((random.uniform(-0.04, 0.04), random.uniform(-0.04, 0.04), height * 0.5))
    tube("trunk", [Vector((0, 0, ph - 0.06)), Vector((0.03, -0.02, height * 0.28)), trunk_top], 0.018, M["bark"], C_FURN, e)
    bm = bmesh.new()
    for b in range(9):
        a = random.uniform(0, 6.28); el = random.uniform(0.5, 1.4)
        L = height * random.uniform(0.28, 0.5)
        tip = trunk_top + Vector((math.cos(a) * math.cos(el) * L * 0.75, math.sin(a) * math.cos(el) * L * 0.75, math.sin(el) * L))
        midp = (trunk_top + tip) / 2 + Vector((random.uniform(-0.05, 0.05), random.uniform(-0.05, 0.05), 0.03))
        tube("branch", [trunk_top, midp, tip], 0.006, M["bark"], C_FURN, e)
        for k in range(46):
            t = random.uniform(0.25, 1.05)
            p = trunk_top.lerp(midp, t * 2) if t < 0.5 else midp.lerp(tip, t * 2 - 1)
            p = p + Vector((random.uniform(-0.06, 0.06), random.uniform(-0.06, 0.06), random.uniform(-0.06, 0.06)))
            m = Matrix.Translation(p) @ Euler((random.uniform(-0.5, 1.2), random.uniform(-0.4, 0.4), random.uniform(0, 6.28))).to_matrix().to_4x4()
            l_ = random.uniform(0.06, 0.1)
            hb.leaf_bm(bm, m, l_, l_ * 0.3, fold=0.1, droop=0.1)
    hb.mesh_obj("leaves", bm, M["leaf_olive"], C_FURN, e, smooth=True)
    return e


# ---------------------------------------------------------------- kitchen
def kitchen():
    # tall units (fridge + oven tower), base run with hob, stone top and splash, oak shelf
    e = G("kitchen_run", 5.06, 6.27, order=0.05)
    L = lambda y: y - 6.27                      # local y
    d = 0.63
    box("plinth", 0.0, L(4.6), 0.0, d - 0.06, L(7.94), 0.09, M["steel"], C_FURN, e)
    # tall block carcass + door fronts with shadow gaps
    box("tall_carcass", 0.0, L(6.5), 0.09, d, L(7.94), 2.32, M["oak_dark"], C_FURN, e)
    fr = []
    g = 0.004
    for (ya, yb) in ((6.5, 7.1), (7.1, 7.52), (7.52, 7.94)):
        if ya == 6.5:
            for (za, zb) in ((0.09, 0.86), (1.98, 2.32)):
                fr.append((d, L(ya) + g, za + g, d + 0.02, L(yb) - g, zb - g))
        else:
            fr.append((d, L(ya) + g, 0.09 + g, d + 0.02, L(yb) - g, 2.32 - g))
    boxes("tall_fronts", fr, M["oak_z"], C_FURN, e, bevel=0.0015)
    boxes("ovens", [(d, L(6.5) + g, 0.86 + g, d + 0.018, L(7.1) - g, 1.42 - g), (d, L(6.5) + g, 1.42 + g, d + 0.018, L(7.1) - g, 1.98 - g)], M["black_glass"], C_FURN, e, bevel=0.002)
    boxes("oven_handles", [(d + 0.03, L(6.56), 1.36, d + 0.045, L(7.04), 1.375), (d + 0.03, L(6.56), 1.92, d + 0.045, L(7.04), 1.935)], M["steel"], C_FURN, e, bevel=0.003)
    box("tall_top_fill", 0.0, L(6.5), 2.32, d - 0.02, L(7.94), H - 0.11, M["plaster"], C_FURN, e)
    # base run
    box("base_carcass", 0.0, L(4.6), 0.09, d - 0.02, L(6.5), 0.88, M["oak_dark"], C_FURN, e)
    fr = []
    for k in range(3):
        ya = 4.6 + 1.9 * k / 3; yb = 4.6 + 1.9 * (k + 1) / 3
        for (za, zb) in ((0.09, 0.36), (0.36, 0.62), (0.62, 0.86)):
            fr.append((d - 0.02, L(ya) + g, za + g, d, L(yb) - g, zb - g))
    boxes("base_fronts", fr, M["oak_z"], C_FURN, e, bevel=0.0015)
    box("worktop", 0.0, L(4.58), 0.88, d + 0.015, L(6.5), 0.915, M["stone"], C_FURN, e, bevel=0.003)
    box("splash", 0.0, L(4.58), 0.915, 0.02, L(6.5), 1.5, M["stone"], C_FURN, e)
    box("hob", 0.1, L(5.15), 0.915, 0.56, L(5.95), 0.921, M["black_glass"], C_FURN, e, bevel=0.002)
    box("shelf", 0.0, L(4.58), 1.5, 0.26, L(6.5), 1.545, M["oak_y"], C_FURN, e, bevel=0.003)
    box("shelf_led", 0.05, L(4.7), 1.494, 0.07, L(6.4), 1.5, M["led"], C_FURN, e)
    # things on the shelf and counter
    bowl(e, 0.13, L(4.85), 1.545, 0.1, 0.06, "ceramic_sand"); bowl(e, 0.13, L(4.85), 1.56, 0.095, 0.06, "ceramic")
    vase(e, 0.13, L(5.25), 1.545, 0.055, 0.2, "ceramic_terra"); vase(e, 0.14, L(5.5), 1.545, 0.04, 0.13, "ceramic")
    for k in range(4):
        book(e, 0.13, L(5.85 + k * 0.035), 1.545 + 0.0, 0.035 - 0.004, 0.17, 0.23 - k * 0.01, 0.0, k + 2)
    vase(e, 0.14, L(6.3), 1.545, 0.06, 0.16, "ceramic_black", 0.6)
    box("board", 0.05, L(4.72), 0.915, 0.08, L(5.0), 1.25, M["oak_z"], C_FURN, e, bevel=0.004)
    cyl("crock", 0.2, L(6.2), 0.915, 1.06, 0.065, M["ceramic"], C_FURN, e, segs=24, bevel=0.004)
    for k in range(4):
        tube("utensil", [Vector((0.2, L(6.2), 1.0)), Vector((0.2 + random.uniform(-0.05, 0.05), L(6.2) + random.uniform(-0.05, 0.05), 1.22))], 0.006, M["oak_z"], C_FURN, e)

    # island: pale stone top with waterfall ends, oak body, sink + black tap
    cx, cy, w, l = rc("island")
    e = G("island", cx, cy, order=0.1)
    hw, hl = w / 2, l / 2
    box("isl_body", -hw + 0.05, -hl + 0.07, 0.09, hw - 0.36, hl - 0.07, 0.88, M["oak_dark"], C_FURN, e)
    box("isl_plinth", -hw + 0.1, -hl + 0.07, 0.0, hw - 0.42, hl - 0.07, 0.09, M["steel"], C_FURN, e)
    fr = []
    n = 4
    for k in range(n):
        ya = -hl + 0.07 + (l - 0.14) * k / n; yb = -hl + 0.07 + (l - 0.14) * (k + 1) / n
        for (za, zb) in ((0.09, 0.5), (0.5, 0.86)):
            fr.append((-hw + 0.03, ya + g, za + g, -hw + 0.05, yb - g, zb - g))
    boxes("isl_fronts", fr, M["oak_z"], C_FURN, e, bevel=0.0015)
    # fluted oak on the living side
    fl = []
    yy = -hl + 0.08
    while yy < hl - 0.1:
        fl.append((hw - 0.36, yy, 0.02, hw - 0.335, yy + 0.03, 0.88)); yy += 0.045
    boxes("isl_flutes", fl, M["oak_z"], C_FURN, e, bevel=0.004)
    sx0, sy0, sx1, sy1 = fix("island_sink")["rect"]
    sx0, sx1, sy0, sy1 = sx0 - cx, sx1 - cx, sy0 - cy, sy1 - cy
    boxes("isl_top", [(-hw, -hl, 0.88, sx0, hl, 0.94), (sx1, -hl, 0.88, hw, hl, 0.94), (sx0, -hl, 0.88, sx1, sy0, 0.94), (sx0, sy1, 0.88, sx1, hl, 0.94)], M["stone"], C_FURN, e)
    boxes("isl_waterfall", [(-hw, -hl, 0.0, hw, -hl + 0.06, 0.88), (-hw, hl - 0.06, 0.0, hw, hl, 0.88)], M["stone"], C_FURN, e)
    boxes("sink", [(sx0, sy0, 0.7, sx1, sy1, 0.72), (sx0 - 0.01, sy0 - 0.01, 0.7, sx0, sy1 + 0.01, 0.935), (sx1, sy0 - 0.01, 0.7, sx1 + 0.01, sy1 + 0.01, 0.935),
                   (sx0, sy0 - 0.01, 0.7, sx1, sy0, 0.935), (sx0, sy1, 0.7, sx1, sy1 + 0.01, 0.935)], M["chrome_dark"], C_FURN, e)
    tx, ty = sx1 + 0.07, (sy0 + sy1) / 2
    tube("tap", [Vector((tx, ty, 0.94)), Vector((tx, ty, 1.2)), Vector((tx, ty, 1.32)), Vector((tx - 0.1, ty, 1.36)), Vector((tx - 0.2, ty, 1.3)), Vector((tx - 0.2, ty, 1.22))], 0.012, M["chrome_dark"], C_FURN, e)
    cyl("tap_base", tx, ty, 0.94, 0.965, 0.024, M["chrome_dark"], C_FURN, e, segs=20)
    # styling: fruit bowl, board, vase with branches
    bowl(e, 0.12, -0.75, 0.94, 0.19, 0.085, "ceramic_sand")
    for k, (fx, fy, fm) in enumerate(((0.07, -0.78, "fruit"), (0.16, -0.72, "fruit"), (0.11, -0.68, "lemon"), (0.17, -0.82, "lemon"), (0.12, -0.75, "fruit"))):
        lathe("fruit", [(0, 0)] + [(0.04 * math.sin(math.pi * q / 8), 0.04 - 0.04 * math.cos(math.pi * q / 8)) for q in range(1, 8)] + [(0, 0.08)], fx, fy, 0.965 + (0.045 if k == 4 else 0), M[fm], C_FURN, e, segs=16)
    box("isl_board", -0.3, 0.1, 0.94, 0.02, 0.55, 0.962, M["oak_y"], C_FURN, e, bevel=0.004)
    vase(e, 0.2, -0.05, 0.94, 0.085, 0.3, "ceramic", 0.45)
    branches(e, 0.2, -0.05, 1.2, n=6, h=0.55)
    # stools
    for i in range(3):
        f = fix(f"stool{i}")
        s = G(f"stool{i}", f["c"][0], f["c"][1], rot=random.uniform(-0.3, 0.3), order=0.2 + i * 0.03)
        cyl("seat", 0, 0, 0.635, 0.675, 0.185, M["oak_z"], C_FURN, s, segs=40, bevel=0.008)
        for (ax, ay) in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            tube("leg", [Vector((ax * 0.11, ay * 0.11, 0.64)), Vector((ax * 0.17, ay * 0.17, 0.0))], 0.011, M["steel"], C_FURN, s)
        ring = [Vector((0.153 * ax, 0.153 * ay, 0.24)) for (ax, ay) in ((1, 1), (-1, 1), (-1, -1), (1, -1), (1, 1))]
        for a, b in zip(ring[:-1], ring[1:]):
            tube("ring", [a, b], 0.007, M["steel"], C_FURN, s)


kitchen()


# ---------------------------------------------------------------- dining
def dining():
    cx, cy, w, l = rc("dining")
    e = G("dining_table", cx, cy, order=0.3)
    box("top", -w / 2, -l / 2, 0.715, w / 2, l / 2, 0.755, M["oak_x"], C_FURN, e, bevel=0.006)
    boxes("legs", [(-w / 2 + 0.22, -l / 2 + 0.12, 0, -w / 2 + 0.3, l / 2 - 0.12, 0.715), (w / 2 - 0.3, -l / 2 + 0.12, 0, w / 2 - 0.22, l / 2 - 0.12, 0.715)], M["oak_z"], C_FURN, e, bevel=0.004)
    box("rail", -w / 2 + 0.3, -0.03, 0.56, w / 2 - 0.3, 0.03, 0.66, M["oak_x"], C_FURN, e, bevel=0.003)
    box("runner", -0.75, -0.17, 0.755, 0.75, 0.17, 0.758, M["linen_cream"], C_FURN, e)
    vase(e, -0.2, 0.0, 0.758, 0.1, 0.32, "ceramic_terra", 0.5)
    branches(e, -0.2, 0.0, 1.04, n=7, h=0.7)
    bowl(e, 0.35, 0.02, 0.758, 0.15, 0.06, "ceramic")
    for f in [f for f in plan["fixtures"] if f.get("detail") == "chair"]:
        x0, y0, x1, y1 = f["rect"]
        c = G(f["id"], (x0 + x1) / 2, (y0 + y1) / 2, rot=face_rot(f["facing"]) + random.uniform(-0.06, 0.06), order=0.34 + random.random() * 0.1)
        boxes("frame", [(-0.21, -0.2, 0.40, 0.21, 0.2, 0.43)], M["oak_x"], C_FURN, c, bevel=0.004)
        soft_box("pad", -0.2, -0.19, 0.43, 0.2, 0.19, 0.475, M["linen_cream"], C_FURN, c, r=0.02, level=1)
        for (ax, ay) in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            top = 0.8 if ay > 0 else 0.41
            tube("leg", [Vector((ax * 0.185, ay * 0.175, top)), Vector((ax * 0.2, ay * (0.2 if ay < 0 else 0.215), 0.0))], 0.014, M["oak_z"], C_FURN, c)
        soft_box("back", -0.2, 0.165, 0.62, 0.2, 0.2, 0.82, M["oak_x"], C_FURN, c, r=0.012, level=1)


dining()


# ---------------------------------------------------------------- living
def sofa(name, cx, cy, W, D, rot, mat, order, pillows=True, seat_n=3, leg_mat="oak_z"):
    e = G(name, cx, cy, rot=rot, order=order)
    hw, hd = W / 2, D / 2
    arm = 0.2
    boxes("legs", [(sx * (hw - 0.1) - 0.03, sy * (hd - 0.1) - 0.03, 0, sx * (hw - 0.1) + 0.03, sy * (hd - 0.1) + 0.03, 0.13) for sx in (-1, 1) for sy in (-1, 1)], M[leg_mat], C_FURN, e, bevel=0.004)
    soft_box("base", -hw, -hd + 0.03, 0.12, hw, hd, 0.3, mat, C_FURN, e, r=0.04)
    soft_box("arm_l", -hw, -hd, 0.14, -hw + arm, hd, 0.6, mat, C_FURN, e, r=0.07)
    soft_box("arm_r", hw - arm, -hd, 0.14, hw, hd, 0.6, mat, C_FURN, e, r=0.07)
    soft_box("back", -hw + arm * 0.5, hd - 0.2, 0.14, hw - arm * 0.5, hd, 0.76, mat, C_FURN, e, r=0.07)
    sw = (W - 2 * arm) / seat_n
    for i in range(seat_n):
        x0 = -hw + arm + i * sw
        soft_box(f"seat{i}", x0 + 0.004, -hd, 0.29, x0 + sw - 0.004, hd - 0.2, 0.46, mat, C_FURN, e, r=0.055, puff=0.06)
        soft_box(f"backc{i}", x0 + 0.01, hd - 0.42, 0.43, x0 + sw - 0.01, hd - 0.2, 0.86, mat, C_FURN, e, r=0.08, puff=0.12, tilt=(-0.22, 0, 0))
    return e


def living():
    f = fix("sofa"); cx, cy, w, l = rc("sofa")
    e = sofa("sofa", cx, cy, w, l, face_rot(f["facing"]), M["linen_terra"], 0.4)
    soft_box("pillow_a", -0.98, -0.2, 0.47, -0.55, -0.06, 0.9, M["linen_cream"], C_FURN, e, r=0.07, puff=0.3, tilt=(-0.3, 0, 0), rot_z=0.25)
    soft_box("pillow_b", 0.62, -0.17, 0.47, 1.02, -0.04, 0.86, M["linen_ochre"], C_FURN, e, r=0.07, puff=0.3, tilt=(-0.32, 0, 0), rot_z=-0.2)
    soft_box("pillow_c", -0.62, -0.26, 0.47, -0.3, -0.14, 0.78, M["linen_sage"], C_FURN, e, r=0.06, puff=0.3, tilt=(-0.4, 0, 0), rot_z=0.1)
    soft_box("throw", 0.86, -0.5, 0.2, 1.31, 0.3, 0.63, M["linen_cream"], C_FURN, e, r=0.03, level=1)
    # rug
    cx, cy, w, l = rc("rug")
    e = G("rug", cx, cy, order=0.36)
    box("rug", -w / 2, -l / 2, 0.0, w / 2, l / 2, 0.014, M["rug"], C_FURN, e, bevel=0.006)
    # coffee table
    f = fix("coffee")
    e = G("coffee_table", f["c"][0], f["c"][1], order=0.46)
    cyl("top", 0, 0, 0.33, 0.375, f["r"], M["oak_z"], C_FURN, e, segs=64, bevel=0.01)
    cyl("base", 0, 0, 0.0, 0.33, 0.27, M["oak_dark"], C_FURN, e, segs=48, bevel=0.006)
    z = book_stack(e, -0.14, 0.1, 0.375, 3, 0)
    bowl(e, -0.14, 0.1, z, 0.085, 0.045, "ceramic_black")
    vase(e, 0.2, -0.12, 0.375, 0.06, 0.17, "ceramic_sand", 0.55)
    bowl(e, 0.12, 0.24, 0.375, 0.12, 0.05, "ceramic")
    # armchair (cream boucle)
    f = fix("armchair"); cx, cy, w, l = rc("armchair")
    e = sofa("armchair", cx, cy, 0.86, 0.84, face_rot(f["facing"]), M["boucle"], 0.5, seat_n=1)
    soft_box("pillow", -0.2, -0.12, 0.47, 0.2, 0.0, 0.8, M["linen_terra"], C_FURN, e, r=0.06, puff=0.3, tilt=(-0.35, 0, 0))
    # pouf
    f = fix("pouf")
    e = G("pouf", f["c"][0], f["c"][1], order=0.52)
    ob = cyl("pouf", 0, 0, 0.0, 0.38, f["r"], M["boucle"], C_FURN, e, segs=24)
    ob.modifiers.clear()
    b = ob.modifiers.new("bevel", "BEVEL"); b.width = 0.09; b.segments = 4; b.limit_method = "ANGLE"; b.angle_limit = math.radians(50)
    # credenza
    cx, cy, w, l = rc("credenza")
    e = G("credenza", cx, cy, order=0.55)
    box("body", -w / 2, -l / 2, 0.16, w / 2, l / 2, 0.72, M["oak_y"], C_FURN, e, bevel=0.004)
    fr = []
    for k in range(4):
        ya = -l / 2 + l * k / 4; yb = -l / 2 + l * (k + 1) / 4
        fr.append((-w / 2 - 0.016, ya + 0.004, 0.165, -w / 2, yb - 0.004, 0.715))
    boxes("doors", fr, M["oak_z"], C_FURN, e, bevel=0.0015)
    boxes("legs", [(-w / 2 + 0.05, sy * (l / 2 - 0.12) - 0.015, 0, w / 2 - 0.05, sy * (l / 2 - 0.12) + 0.015, 0.16) for sy in (-1, 1)], M["steel"], C_FURN, e)
    # table lamp, books, bowl, leaning frame
    lathe("lamp_base", [(0, 0), (0.07, 0), (0.1, 0.08), (0.085, 0.2), (0.03, 0.27), (0.012, 0.3), (0, 0.3)], 0.0, 0.7, 0.72, M["ceramic_terra"], C_FURN, e)
    lathe("lamp_shade", [(0.12, 0.54), (0.17, 0.3), (0.166, 0.3), (0.116, 0.54)], 0.0, 0.7, 0.72, M["shade"], C_FURN, e)
    lathe("lamp_bulb", [(0, 0.34), (0.03, 0.36), (0.04, 0.4), (0.03, 0.44), (0, 0.46)], 0.0, 0.7, 0.72, M["bulb"], C_FURN, e, segs=12)
    z = book_stack(e, 0.0, 0.05, 0.72, 4, 3)
    bowl(e, 0.0, 0.05, z, 0.09, 0.05, "ceramic")
    vase(e, 0.02, -0.45, 0.72, 0.075, 0.26, "ceramic_black", 0.5)
    vase(e, 0.0, -0.68, 0.72, 0.05, 0.15, "ceramic_sand", 0.6)
    # art over the sofa (north wall) and on the east wall
    e = G("art_sofa", 11.6, 7.925, order=0.6)
    box("frame", -0.95, -0.025, 1.22, 0.95, 0.012, 2.3, M["oak_x"], C_FURN, e, bevel=0.003)
    box("canvas", -0.92, -0.03, 1.25, 0.92, -0.02, 2.27, M["art"], C_FURN, e)
    # floor lamp
    f = fix("lamp")
    e = G("floor_lamp", f["c"][0], f["c"][1], order=0.58)
    cyl("base", 0, 0, 0, 0.025, 0.15, M["steel"], C_FURN, e, segs=32, bevel=0.004)
    cyl("stem", 0, 0, 0.025, 1.45, 0.011, M["steel"], C_FURN, e, segs=12)
    lathe("shade", [(0.15, 0.34), (0.21, 0.0), (0.206, 0.0), (0.146, 0.34)], 0, 0, 1.33, M["shade"], C_FURN, e)
    lathe("bulb", [(0, 0.08), (0.035, 0.1), (0.045, 0.15), (0.035, 0.2), (0, 0.22)], 0, 0, 1.33, M["bulb"], C_FURN, e, segs=12)


living()
f = fix("plant_a"); plant_ficus("plant_a", f["c"][0], f["c"][1], 2.05, "ceramic", order=0.62, r=0.26)
f = fix("plant_b"); plant_olive("plant_b", f["c"][0], f["c"][1], 1.75, "ceramic_sand", order=0.64, r=0.23)


# ---------------------------------------------------------------- entry
def entry():
    cx, cy, w, l = rc("console")
    e = G("console", cx, cy, order=0.7)
    box("top", -w / 2, -l / 2, 0.8, w / 2, l / 2, 0.84, M["oak_y"], C_FURN, e, bevel=0.004)
    boxes("legs", [(-w / 2 + 0.03, sy * (l / 2 - 0.06) - 0.015, 0, w / 2 - 0.03, sy * (l / 2 - 0.06) + 0.015, 0.8) for sy in (-1, 1)], M["steel"], C_FURN, e)
    bowl(e, 0.0, -0.45, 0.84, 0.14, 0.06, "ceramic_sand")
    z = book_stack(e, 0.0, 0.4, 0.84, 3, 5)
    vase(e, 0.0, 0.0, 0.84, 0.08, 0.3, "ceramic", 0.45)
    branches(e, 0.0, 0.0, 1.1, n=5, h=0.5)
    # round mirror on the wall above
    m = Matrix.Translation((-w / 2 + 0.02, 0, 1.55)) @ Matrix.Rotation(math.radians(90), 4, "Y")
    for nm, r, mt, dz in (("mirror_frame", 0.42, "steel", 0.0), ("mirror", 0.4, "mirror", 0.012)):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=r, radius2=r, depth=0.02, matrix=m @ Matrix.Translation((0, 0, dz)))
        hb.mesh_obj(nm, bm, M[mt], C_FURN, e, smooth=True, sharp_angle=math.radians(40))
    cx, cy, w, l = rc("bench")
    e = G("bench", cx, cy, order=0.72)
    box("seat", -w / 2, -l / 2, 0.38, w / 2, l / 2, 0.43, M["oak_y"], C_FURN, e, bevel=0.005)
    boxes("legs", [(-w / 2 + 0.03, sy * (l / 2 - 0.1) - 0.02, 0, w / 2 - 0.03, sy * (l / 2 - 0.1) + 0.02, 0.38) for sy in (-1, 1)], M["oak_z"], C_FURN, e, bevel=0.003)
    soft_box("cushion", -w / 2 + 0.02, -l / 2 + 0.05, 0.43, w / 2 - 0.02, 0.25, 0.49, M["linen_cream"], C_FURN, e, r=0.025, level=1)
    soft_box("pillow", -0.12, 0.35, 0.44, 0.16, 0.7, 0.56, M["linen_terra"], C_FURN, e, r=0.05, puff=0.3, level=2, tilt=(0, 0.5, 0))
    cx, cy, w, l = rc("runner")
    e = G("runner", cx, cy, order=0.68)
    box("rug", -w / 2, -l / 2, 0.0, w / 2, l / 2, 0.012, M["rug"], C_FURN, e, bevel=0.005)


entry()
f = fix("plant_c"); plant_ficus("plant_c", f["c"][0], f["c"][1], 1.6, "ceramic_black", order=0.74, r=0.2)


# ---------------------------------------------------------------- patio + yard furniture
def patio():
    f = fix("p_sofa"); cx, cy, w, l = rc("p_sofa")
    e = sofa("patio_sofa", cx, cy, l, w, face_rot(f["facing"]), M["outdoor"], 0.8, leg_mat="oak_dark")
    soft_box("pillow_a", -0.7, -0.14, 0.47, -0.3, -0.02, 0.84, M["linen_terra"], C_FURN, e, r=0.06, puff=0.3, tilt=(-0.3, 0, 0), rot_z=0.15)
    soft_box("pillow_b", 0.35, -0.14, 0.47, 0.72, -0.02, 0.82, M["linen_sage"], C_FURN, e, r=0.06, puff=0.3, tilt=(-0.3, 0, 0), rot_z=-0.15)
    f = fix("p_chair"); cx, cy, w, l = rc("p_chair")
    sofa("patio_chair", cx, cy, 0.82, 0.78, face_rot(f["facing"]), M["outdoor"], 0.82, seat_n=1, leg_mat="oak_dark")
    f = fix("p_table")
    e = G("patio_table", f["c"][0], f["c"][1], order=0.84)
    cyl("top", 0, 0, 0.3, 0.36, f["r"], M["coping"], C_FURN, e, segs=48, bevel=0.01)
    cyl("base", 0, 0, 0.0, 0.3, 0.2, M["coping"], C_FURN, e, segs=32)
    bowl(e, 0.05, 0.0, 0.36, 0.13, 0.06, "ceramic_terra")
    for i in range(2):
        cx, cy, w, l = rc(f"p_lounger{i}")
        e = G(f"lounger{i}", cx, cy, order=0.86 + i * 0.02)
        boxes("frame", [(-w / 2, -l / 2, 0.2, w / 2, l / 2, 0.25)] + [(sx * (w / 2 - 0.05) - 0.025, sy * (l / 2 - 0.2) - 0.025, 0, sx * (w / 2 - 0.05) + 0.025, sy * (l / 2 - 0.2) + 0.025, 0.2) for sx in (-1, 1) for sy in (-1, 1)],
              M["oak_dark"], C_FURN, e, bevel=0.004)
        soft_box("pad", -w / 2 + 0.02, -l / 2 + 0.02, 0.25, w / 2 - 0.02, l / 2 - 0.58, 0.33, M["outdoor"], C_FURN, e, r=0.03, level=1)
        soft_box("pad_back", -w / 2 + 0.02, l / 2 - 0.62, 0.33, w / 2 - 0.02, l / 2 - 0.02, 0.41, M["outdoor"], C_FURN, e, r=0.03, level=1, tilt=(0.42, 0, 0))
        boxes("back_frame", [(-w / 2, l / 2 - 0.05, 0.2, w / 2, l / 2, 0.52)], M["oak_dark"], C_FURN, e, bevel=0.004)


patio()
for k in (0, 1):
    f = fix(f"planter{k}")
    plant_olive(f"planter{k}", f["c"][0], f["c"][1], 1.9, "ceramic_terra", order=0.9 + k * 0.02, r=0.27)


# ---------------------------------------------------------------- simple white fixtures in the unfurnished rooms (for the dollhouse view)
def plain_rooms():
    for f in plan["fixtures"]:
        if "h" not in f:
            continue
        x0, y0, x1, y1 = f["rect"]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; w, l = x1 - x0, y1 - y0
        e = G(f["id"], cx, cy, order=0.75 + random.random() * 0.2)
        det = f["detail"]
        if det == "bed":
            fx = f["facing"][0]
            box("base", -w / 2, -l / 2, 0.0, w / 2, l / 2, 0.24, M["oak_y"], C_FURN, e, bevel=0.004)
            soft_box("mattress", -w / 2 + 0.02, -l / 2 + 0.02, 0.24, w / 2 - 0.02, l / 2 - 0.02, 0.5, M["bedding"], C_FURN, e, r=0.06)
            hx = -w / 2 if fx > 0 else w / 2
            box("headboard", hx - 0.03, -l / 2 - 0.05, 0.0, hx + 0.03, l / 2 + 0.05, 1.0, M["oak_y"], C_FURN, e, bevel=0.004)
            for sy in (-1, 1):
                px = hx + (0.32 if fx > 0 else -0.32)
                soft_box("pillow", px - 0.2, sy * l / 4 - 0.33, 0.5, px + 0.2, sy * l / 4 + 0.33, 0.63, M["bedding"], C_FURN, e, r=0.06, puff=0.25)
            tx = (w / 2 - 0.5) if fx > 0 else (-w / 2 + 0.5)
            soft_box("throw", min(tx - 0.35, tx + 0.35), -l / 2, 0.44, max(tx - 0.35, tx + 0.35), l / 2, 0.52, M["linen_terra" if f["id"] == "bed1" else "linen_sage"], C_FURN, e, r=0.03, level=1)
        elif det == "tub":
            soft_box("tub", -w / 2, -l / 2, 0.0, w / 2, l / 2, f["h"], M["fixture_white"], C_FURN, e, r=0.08, level=2)
            soft_box("tub_in", -w / 2 + 0.07, -l / 2 + 0.07, f["h"] - 0.02, w / 2 - 0.07, l / 2 - 0.07, f["h"] + 0.004, M["ceramic_sand"], C_FURN, e, r=0.02, level=1)
        elif det in ("vanity", "vanity2", "counter", "wd"):
            box("unit", -w / 2, -l / 2, 0.0, w / 2, l / 2, f["h"] - 0.03, M["oak_z"] if det != "wd" else M["fixture_white"], C_FURN, e, bevel=0.004)
            box("top", -w / 2 - 0.005, -l / 2 - 0.005, f["h"] - 0.03, w / 2 + 0.005, l / 2 + 0.005, f["h"], M["stone"], C_FURN, e, bevel=0.003)
        elif det in ("wc", "wc_e"):
            soft_box("wc", -w / 2, -l / 2, 0.0, w / 2, l / 2, f["h"], M["fixture_white"], C_FURN, e, r=0.08, level=2)
        elif det == "shelf":
            box("wardrobe", -w / 2, -l / 2, 0.0, w / 2, l / 2, f["h"], M["oak_z"], C_FURN, e, bevel=0.004)


plain_rooms()
hb.LOCAL[0] = False

# ---------------------------------------------------------------- site: paper, patio, lawn, pool
site = plan["site"]
sx0, sy0, sx1, sy1 = plan["sheet"]["world_rect"]
qx0, qy0, qx1, qy1 = site["pool"]


def uv_plane(name, rects, mat, z, c):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new("UVMap")
    for (x0, y0, x1, y1) in rects:
        vs = [bm.verts.new((x, y, z)) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        fc = bm.faces.new(vs)
        for lp in fc.loops:
            lp[uv].uv = ((lp.vert.co.x - sx0) / (sx1 - sx0), (lp.vert.co.y - sy0) / (sy1 - sy0))
    return hb.mesh_obj(name, bm, mat, c)


paper = uv_plane("paper_sheet", [(sx0, sy0, sx1, qy0), (sx0, qy1, sx1, sy1), (sx0, qy0, qx0, qy1), (qx1, qy0, sx1, qy1)], M["paper"], 0.0, C_GROUND)
patch = uv_plane("paper_pool_patch", [(qx0, qy0, qx1, qy1)], M["paper_patch"], 0.0, C_GROUND)
patch["anim"] = "patch"
bm = bmesh.new()
for (x0, y0, x1, y1) in ((-400, -400, 400, sy0), (-400, sy1, 400, 400), (-400, sy0, sx0, sy1), (sx1, sy0, 400, sy1)):   # the page around the sheet
    bm.faces.new([bm.verts.new((x, y, -0.004)) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
catcher = hb.mesh_obj("page_catcher", bm, hb.mat_plain("page", "#F6F0E6", 1.0), C_GROUND)
catcher.is_shadow_catcher = True

px0, py0, px1, py1 = site["patio"]
lx0, ly0, lx1, ly1 = site["lawn"]
cop = 0.3
lawn = boxes("lawn", [(lx0, py0, 0.004, px0, ly1, 0.03), (lx0, qy1 + cop, 0.004, lx1, py0, 0.03), (lx0, ly0, 0.004, qx0 - cop, qy1 + cop, 0.03), (qx1 + cop, ly0, 0.004, lx1, qy1 + cop, 0.03), (qx0 - cop, ly0, 0.004, qx1 + cop, qy0 - cop, 0.03)], M["lawn"], C_SITE)
lawn["anim"] = "floor"; lawn["order"] = 0.0
ce = empty("WALL_coping", ((qx0 + qx1) / 2, (qy0 + qy1) / 2, 0), C_SITE, anim="wall", order=0.0)
boxes("pool_coping", [(qx0 - cop, qy0 - cop, 0, qx1 + cop, qy0, 0.05), (qx0 - cop, qy1, 0, qx1 + cop, qy1 + cop, 0.05), (qx0 - cop, qy0, 0, qx0, qy1, 0.05), (qx1, qy0, 0, qx1 + cop, qy1, 0.05)], M["coping"], C_SITE, ce, bevel=0.006)
bm = bmesh.new()
hb.bm_box(bm, qx0, qy0, -1.45, qx1, qy1, 0.0)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z > -0.01], context="FACES")
hb.mesh_obj("pool_basin", bm, M["pool_tile"], C_SITE)
bm = bmesh.new()
bm.faces.new([bm.verts.new(p) for p in ((qx0, qy0, -0.09), (qx1, qy0, -0.09), (qx1, qy1, -0.09), (qx0, qy1, -0.09))])
water = hb.mesh_obj("pool_water", bm, M["water"], C_SITE)

# ---------------------------------------------------------------- backdrop (hedges, trees): used by eye-level shots, hidden in the hero
def leaf_cloud(name, centre, radii, n, mat, c, lsize=0.16, parent=None):
    bm = bmesh.new()
    for i in range(n):
        v = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * (random.random() ** 0.35)
        p = Vector(centre) + Vector((v.x * radii[0], v.y * radii[1], v.z * radii[2]))
        m = Matrix.Translation(p) @ Euler((random.uniform(0, 6.28), random.uniform(0, 6.28), random.uniform(0, 6.28))).to_matrix().to_4x4()
        s = lsize * random.uniform(0.7, 1.3)
        hb.leaf_bm(bm, m, s, s * 0.6, droop=0.1)
    return hb.mesh_obj(name, bm, mat, c, parent)


def tree(name, x, y, h, c, crown=2.2, parent=None, dens=1.0):
    if dens >= 1.0:
        tube(name + "_trunk", [Vector((x, y, 0)), Vector((x + 0.15, y - 0.1, h * 0.35)), Vector((x - 0.1, y + 0.1, h * 0.62))], 0.13, M["bark"], c, parent)
    top = Vector((x - 0.1, y + 0.1, h * 0.62))
    for k in range(6):
        a = k * 1.05 + random.uniform(-0.3, 0.3)
        rr = crown * (0.6 if dens < 1.0 else random.uniform(0.45, 1.05))
        tip = top + Vector((math.cos(a) * rr, math.sin(a) * rr, random.uniform(0.3, 1.2) if dens < 1.0 else random.uniform(-0.3, crown * 0.9)))
        if dens >= 1.0:
            tube(name + "_branch", [top, (top + tip) / 2 + Vector((0, 0, 0.3)), tip], 0.045, M["bark"], c, parent)
        leaf_cloud(name + "_leaves", tip, (crown * 0.55, crown * 0.55, crown * 0.42), int(700 * dens), M["leaf_hedge"], c, lsize=0.26, parent=parent)
    leaf_cloud(name + "_leaves_top", top + Vector((0, 0, crown * 0.5)), (crown * 0.7, crown * 0.7, crown * 0.5), int(1200 * dens), M["leaf_hedge"], c, lsize=0.26, parent=parent)


def hedge(name, x0, y0, x1, y1, h, c):
    box(name + "_core", x0 + 0.12, y0 + 0.12, 0, x1 - 0.12, y1 - 0.12, h - 0.1, hb.mat_plain("hedge_core", "#24381A", 0.9) if "hedge_core" not in bpy.data.materials else bpy.data.materials["hedge_core"], c)
    n = int(((x1 - x0) * (y1 - y0) + 2 * h * ((x1 - x0) + (y1 - y0))) * 260)
    bm = bmesh.new()
    for i in range(n):
        p = Vector((random.uniform(x0, x1), random.uniform(y0, y1), random.uniform(0.02, h)))
        # push to the nearest shell
        side = random.choice("xyz")
        if side == "x": p.x = random.choice((x0, x1)) + random.uniform(-0.06, 0.06)
        elif side == "y": p.y = random.choice((y0, y1)) + random.uniform(-0.06, 0.06)
        else: p.z = h + random.uniform(-0.08, 0.05)
        m = Matrix.Translation(p) @ Euler((random.uniform(0, 6.28), random.uniform(0, 6.28), random.uniform(0, 6.28))).to_matrix().to_4x4()
        s = random.uniform(0.07, 0.12)
        hb.leaf_bm(bm, m, s, s * 0.6, droop=0.1)
    hb.mesh_obj(name + "_leaves", bm, M["leaf_hedge"], c)


hedge("hedge_rear", -1.2, -9.3, 16.2, -8.5, 1.25, C_BACK)
hedge("hedge_west", -1.2, -8.5, -0.5, 0.0, 1.7, C_BACK)
hedge("hedge_east", 15.5, -8.5, 16.2, 0.0, 1.7, C_BACK)
TREES = [(-3.5, -13.0, 8.0), (9.5, -14.5, 7.5), (13.5, -16.0, 9.0), (19.0, -12.5, 8.5), (-5.5, -5.0, 7.0), (21.0, -4.0, 7.5),
         (-10.0, -19.0, 11.0), (6.5, -23.0, 11.0), (15.0, -22.5, 12.5), (23.5, -20.0, 11.5), (30.0, -14.0, 11.0), (-14.0, -10.0, 10.5),
         (-13.0, 1.0, 10.0), (29.0, -2.0, 10.0)]
for i, (x, y, h) in enumerate(TREES):
    tree(f"tree{i}", x, y, h, C_BACK, crown=random.uniform(2.6, 3.6) * (1.25 if h > 10 else 1.0))
# far ground for eye-level shots (hidden in the hero, where the page catches shadows instead)
bm = bmesh.new()
for (x0, y0, x1, y1) in ((-300, -300, 300, qy0 - 0.2), (-300, qy1 + 0.2, 300, 300), (-300, qy0 - 0.2, qx0 - 0.2, qy1 + 0.2), (qx1 + 0.2, qy0 - 0.2, 300, qy1 + 0.2)):   # hole for the pool
    bm.faces.new([bm.verts.new((x, y, 0.001)) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
hb.mesh_obj("far_ground", bm, hb.mat_plain("far_ground", "#8A8F6C", 0.9), C_BACK)

# shadow-only trees: invisible to the camera, they throw dappled golden-hour shadows through the slider (grown in by the hero script)
C_GOBO = coll("ShadowTrees")
ge = empty("GOBO", (2.0, -12.0, 0), C_GOBO, anim="gobo")
for i, (x, y, h) in enumerate(((2.3, -13.0, 6.2), (7.6, -13.6, 6.6))):
    tree(f"gobo{i}", x, y, h, C_GOBO, crown=2.4, parent=ge, dens=0.3)
for ob in C_GOBO.objects:
    ob.visible_camera = False
    ob.visible_glossy = False
    ob.visible_transmission = False
    ob.visible_diffuse = False

# ---------------------------------------------------------------- lights + world
sun = bpy.data.lights.new("SUN", "SUN")
sun.energy = 5.0
sun.angle = math.radians(1.2)
sun_ob = bpy.data.objects.new("SUN", sun)
C_LIGHT.objects.link(sun_ob)
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
sky = wt.nodes.new("ShaderNodeTexSky"); sky.name = "SKY"
sky.sky_type = "MULTIPLE_SCATTERING"
sky.sun_disc = False
bg = wt.nodes.new("ShaderNodeBackground"); bg.name = "BG"
bg.inputs["Strength"].default_value = 0.045
wo = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(sky.outputs[0], bg.inputs["Color"])
wt.links.new(bg.outputs[0], wo.inputs["Surface"])

# ---------------------------------------------------------------- render defaults
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = True
cy = scene.cycles
cy.device = "GPU"
cy.samples = 128
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 8
cy.diffuse_bounces = 5
cy.glossy_bounces = 4
cy.transmission_bounces = 8
cy.transparent_max_bounces = 12
cy.sample_clamp_indirect = 6.0
cy.caustics_reflective = False
cy.caustics_refractive = False
scene.view_settings.view_transform = "Khronos PBR Neutral"
scene.view_settings.look = "None"
scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
scene.render.fps = 30
scene.unit_settings.system = "METRIC"
cam = bpy.data.cameras.new("CAM")
cam_ob = bpy.data.objects.new("CAM", cam)
scene.collection.objects.link(cam_ob)
scene.camera = cam_ob
cam.sensor_fit = "VERTICAL"
cam.sensor_height = 36.0
cam.clip_start = 0.05
cam.clip_end = 600

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "house.blend"))
tris = 0
print("BUILD OK objects:", len(bpy.data.objects), "materials:", len(bpy.data.materials))
