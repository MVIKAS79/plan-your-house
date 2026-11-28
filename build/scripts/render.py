"""Shot renderer for house.blend. All animation is computed per frame here (no keyframes in the .blend).
  blender -b house.blend -P scripts/render.py -- --shot hero --frames 1-210 [--scale 100] [--samples 96] [--out hero/rgba] [--step 1]
Shots: hero (210 f), walk (180 f), living / kitchen / patio / dollhouse (stills, frame 1).
Existing frames are skipped, so a render can be resumed or split across processes."""
import bpy, math, os, sys, time
from mathutils import Vector, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default
SHOT = arg("--shot", "hero")
SCALE = int(arg("--scale", "100"))
SAMPLES = int(arg("--samples", "96"))
STEP = int(arg("--step", "1"))
FR = arg("--frames", "1-1")
FRLIST = arg("--list")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, arg("--out", SHOT))
os.makedirs(OUT, exist_ok=True)
FPS = 30.0
scene = bpy.context.scene
cam_ob = bpy.data.objects["CAM"]; cam = cam_ob.data
sun_ob = bpy.data.objects["SUN"]; sun = sun_ob.data
sky = scene.world.node_tree.nodes["SKY"]; bgn = scene.world.node_tree.nodes["BG"]
ROOF = bpy.data.objects["ROOF"]
walls = [o for o in bpy.data.objects if o.get("anim") == "wall"]
furn = [o for o in bpy.data.objects if o.get("anim") == "furn"]
floors = [o for o in bpy.data.objects if o.get("anim") == "floor"]
patch = bpy.data.objects["paper_pool_patch"]
gobo = bpy.data.objects["GOBO"]
BACK = bpy.data.collections["Backdrop"]; GOBO_C = bpy.data.collections["ShadowTrees"]
catcher = bpy.data.objects["page_catcher"]
ROOF_HOME = ROOF.location.copy()
SUN_LOW = float(arg("--sunlow", "16"))
SUN_AZ = math.radians(25)          # sun sits behind-left of the rear (patio) side


def clamp01(x): return max(0.0, min(1.0, x))
def smooth(x): x = clamp01(x); return x * x * (3 - 2 * x)
def ease_io(x): x = clamp01(x); return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2      # cubic in-out, no overshoot
def ease_out(x): x = clamp01(x); return 1 - (1 - x) ** 3
def lerp(a, b, t): return a + (b - a) * t


def hermite(keys, t, end_flat=True, start_flat=False):
    """keys: [(time, value)], value float or Vector. C1 spline with finite-difference tangents; flat tangent at the end."""
    if t <= keys[0][0]: return keys[0][1]
    if t >= keys[-1][0]: return keys[-1][1]
    for i in range(len(keys) - 1):
        if keys[i][0] <= t <= keys[i + 1][0]: break
    t0, p0 = keys[i]; t1, p1 = keys[i + 1]
    def tan(j):
        if j == 0: return (keys[1][1] - keys[0][1]) * ((0.0 if start_flat else 1.0) / (keys[1][0] - keys[0][0]))
        if j == len(keys) - 1: return (keys[j][1] - keys[j][1]) if end_flat else (keys[j][1] - keys[j - 1][1]) * (1.0 / (keys[j][0] - keys[j - 1][0]))
        return (keys[j + 1][1] - keys[j - 1][1]) * (1.0 / (keys[j + 1][0] - keys[j - 1][0]))
    m0, m1 = tan(i), tan(i + 1)
    h = t1 - t0; s = (t - t0) / h
    return (2 * s ** 3 - 3 * s ** 2 + 1) * p0 + (s ** 3 - 2 * s ** 2 + s) * h * m0 + (-2 * s ** 3 + 3 * s ** 2) * p1 + (s ** 3 - s ** 2) * h * m1


def set_camera(pos, tgt, lens, roll=0.0, yaw=None):
    d = Vector(tgt) - Vector(pos)
    hd = math.hypot(d.x, d.y)
    tilt = math.atan2(hd, -d.z)                       # 0 = straight down, 90 deg = level
    if yaw is None:
        yaw = math.atan2(-d.x, d.y) if hd > 1e-6 else 0.0
    cam_ob.location = pos
    cam_ob.rotation_euler = Euler((tilt, roll, yaw), "XYZ")
    cam.lens = lens


def set_sun(elev_deg, strength, warm, sky_strength, az=None):
    e = math.radians(elev_deg)
    az = SUN_AZ if az is None else az
    S = Vector((-math.sin(az) * math.cos(e), -math.cos(az) * math.cos(e), math.sin(e)))   # direction towards the sun
    sun_ob.rotation_euler = S.to_track_quat("Z", "Y").to_euler()
    sun.energy = strength
    sun.color = (1.0, lerp(0.95, 0.89, warm), lerp(0.86, 0.74, warm))
    sky.sun_elevation = e
    sky.sun_rotation = math.atan2(S.x, S.y)          # verified against a panorama probe (see NOTES)
    bgn.inputs["Strength"].default_value = sky_strength


def set_build(t_walls, t_floor, t_furn, roof_z, roof_on, gobo_s):
    """t_* are functions order->0..1 progress."""
    for e in walls:
        p = t_walls(e["order"])
        e.scale = (1, 1, max(p, 0.0005))
        for c in e.children: c.hide_render = p <= 0.0
    for o in floors:
        a = t_floor(o["order"])
        o.color = (1, 1, 1, a)
        o.hide_render = a <= 0.0
    patch.color = (1, 1, 1, 1.0 - t_floor(0.05))
    for e in furn:
        p = t_furn(e["order"])
        e.scale = (max(p, 0.0005),) * 3
        for c in e.children_recursive: c.hide_render = p <= 0.0
    ROOF.location = ROOF_HOME + Vector((0, 0, roof_z))
    for c in ROOF.children: c.hide_render = not roof_on
    gobo.scale = (max(gobo_s, 0.001),) * 3
    for c in gobo.children: c.hide_render = gobo_s <= 0.0


def env(hero_like):
    """hero_like: ivory page (transparent film + shadow catcher), no backdrop. Otherwise real sky + hedges/trees."""
    scene.render.film_transparent = hero_like
    for o in BACK.objects: o.hide_render = hero_like
    bpy.data.materials["pool_tile"].node_tree.nodes["PB"].inputs["Emission Strength"].default_value = 0.0 if hero_like else 0.22
    catcher.hide_render = not hero_like
    bpy.data.objects["paper_sheet"].hide_render = not hero_like
    patch.hide_render = not hero_like


ALL = lambda o: 1.0
HERO_CAM_P = [(0.0, Vector((7.5, 4.2, 43.5))), (1.5, Vector((7.5, 4.2, 42.7))), (2.7, Vector((6.4, -8.5, 31.0))), (3.9, Vector((4.4, -20.0, 17.5))),
              (5.2, Vector((9.6, -14.0, 4.6))), (6.1, Vector((11.2, -4.8, 1.8))), (7.0, Vector((11.0, 0.55, 1.5)))]
HERO_CAM_T = [(0.0, Vector((7.5, 4.2, 0.0))), (1.5, Vector((7.5, 4.2, 0.0))), (2.7, Vector((7.6, 4.4, 0.5))), (3.9, Vector((7.7, 2.2, 1.0))),
              (5.2, Vector((10.0, 1.0, 1.3))), (6.1, Vector((10.0, 6.0, 1.3))), (7.0, Vector((9.9, 8.0, 0.85)))]
HERO_LENS = [(0.0, 50.0), (1.5, 50.0), (2.7, 42.0), (3.9, 32.0), (5.2, 26.0), (6.1, 21.0), (7.0, 19.0)]
HERO_YAW = [(1.5, 0.0)] + [(tp, math.atan2(-(tt.x - p.x), tt.y - p.y)) for (tp, p), (_, tt) in zip(HERO_CAM_P[2:], HERO_CAM_T[2:])]
EXPO = {"out_low": float(arg("--eol", "0.1")), "out": float(arg("--eo", "0.1")), "in": float(arg("--ei", "1.0"))}
if arg("--vt"):
    scene.view_settings.look = "None"; scene.view_settings.view_transform = arg("--vt")


def state_hero(f):
    t = (f - 1) / FPS
    env(True)
    if t <= 1.5:      # straight top-down hold with a very slow push-in
        set_camera(HERO_CAM_P[0][1].lerp(HERO_CAM_P[1][1], t / 1.5), HERO_CAM_T[0][1], 50.0, yaw=0.0)
    else:
        set_camera(hermite(HERO_CAM_P[1:], t, start_flat=True), hermite(HERO_CAM_T[1:], t, start_flat=True), hermite(HERO_LENS[1:], t, start_flat=True), yaw=hermite(HERO_YAW, t, start_flat=True))
    low = smooth((t - 3.9) / 1.5)
    set_sun(lerp(44, SUN_LOW, low), lerp(5.0, 11.0, low), low, lerp(0.04, 0.12, low))
    set_build(lambda o: ease_io((t - 1.5 - o * 1.1) / 0.9),
              lambda o: smooth((t - 1.5 - o * 0.8) / 0.8),
              lambda o: ease_out((t - 2.55 - o * 0.95) / 0.45),
              roof_z=lerp(9.0, 0.0, ease_out((t - 4.0) / 0.95)), roof_on=t >= 4.0, gobo_s=smooth((t - 4.2) / 1.0))
    scene.view_settings.exposure = lerp(lerp(EXPO["out"], EXPO["out_low"], low), EXPO["in"], smooth((t - 5.75) / 0.9))
    cam.dof.use_dof = False


WALK_P = [(0.0, Vector((8.75, 7.7, 1.58))), (2.0, Vector((9.1, 4.6, 1.58))), (4.2, Vector((10.2, 0.6, 1.58))), (6.0, Vector((10.7, -2.5, 1.58)))]
WALK_T = [(0.0, Vector((9.6, 0.0, 1.3))), (2.0, Vector((10.2, -3.0, 1.25))), (4.2, Vector((10.6, -6.0, 1.1))), (6.0, Vector((10.2, -9.0, 1.0)))]


def state_final(sun_elev=None, roof=True):
    sun_elev = sun_elev or SUN_LOW
    low = 1.0 if sun_elev < 30 else 0.0
    set_sun(sun_elev, lerp(5.0, 11.0, low), low, lerp(0.04, 0.12, low))
    set_build(ALL, ALL, ALL, 0.0, roof, 1.0 if roof else 0.0)


def state_walk(f):
    t = (f - 1) / FPS
    env(False)
    state_final()
    gobo.scale = (0.001,) * 3
    for c in gobo.children: c.hide_render = True          # the real trees do the job here
    bob = 0.012 * math.sin(t * 2 * math.pi * 1.7)
    p = hermite(WALK_P, t, end_flat=False) + Vector((0, 0, bob))
    set_camera(p, hermite(WALK_T, t, end_flat=False), 19.0)
    scene.view_settings.exposure = lerp(1.3, 0.7, smooth((t - 2.6) / 2.6))


def ease_back(x):
    x = clamp01(x); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def state_sweep(f):
    """Static camera, sun travels from early afternoon (high, from the east side) to golden hour (low, south-west)."""
    u = (f - 1) / 119.0
    env(False)
    state_final()
    for c in gobo.children: c.hide_render = True
    elev = lerp(23.0, 11.0, u)
    az = math.radians(lerp(-34.0, 38.0, u))
    warm = smooth(0.15 + 0.85 * u)
    set_sun(elev, lerp(7.5, 11.0, warm), warm, lerp(0.09, 0.12, warm), az=az)
    set_camera(Vector((9.2, 0.6, 1.38)), Vector((11.2, 7.4, 0.9)), 19.0)
    for o in BACK.objects:
        if o.name.startswith("tree"): o.visible_shadow = False        # a clean, continuous sweep: only the house, hedges and patio cast shadows
    scene.view_settings.exposure = 1.7 - 0.95 * smooth(u * 2.0) + 0.25 * smooth((u - 0.6) / 0.4)
    scene.cycles.diffuse_bounces = 3; scene.cycles.max_bounces = 6; scene.cycles.adaptive_threshold = 0.03


KB_ITEMS = [("FURN_kitchen_run", 0.30), ("FURN_island", 0.70), ("FURN_stool0", 1.10), ("FURN_stool1", 1.24), ("FURN_stool2", 1.38)]
KB_PEND = [("_7.4_4.9", 1.60), ("_7.4_5.7", 1.74), ("_7.4_6.5", 1.88)]


def state_kitchen_build(f):
    t = (f - 1) / FPS
    env(False)
    state_final()
    for c in gobo.children: c.hide_render = True
    for name, t0 in KB_ITEMS:
        e = bpy.data.objects[name]; p = ease_back((t - t0) / 0.5) if t > t0 else 0.0
        e.scale = (max(p, 0.0005),) * 3
        for c in e.children_recursive: c.hide_render = p <= 0.0
    for suf, t0 in KB_PEND:
        p = ease_back((t - t0) / 0.55) if t > t0 else 0.0
        for o in ROOF.children:
            if o.name.startswith("pend_") and o.name.endswith(suf):
                o.location.z = (1.0 - p) * 1.6
                o.hide_render = t <= t0
    set_camera(Vector((10.35, 3.2, 1.4)).lerp(Vector((10.15, 3.45, 1.4)), smooth(t / 3.0)), Vector((6.25, 6.3, 1.2)), 21.0)
    scene.view_settings.exposure = 1.65
    scene.cycles.diffuse_bounces = 3; scene.cycles.max_bounces = 6; scene.cycles.adaptive_threshold = 0.03


STILLS = {
    "living": dict(pos=(9.35, 0.75, 1.32), tgt=(11.9, 7.4, 1.05), lens=21, expo=1.0),
    "kitchen": dict(pos=(10.3, 3.35, 1.38), tgt=(6.2, 6.3, 1.12), lens=25, expo=1.1),
    "patio": dict(pos=(3.6, -8.0, 1.7), tgt=(10.6, -0.8, 1.25), lens=24, expo=0.2, sky=True),
    "dollhouse": dict(pos=(3.2, -19.5, 19.5), tgt=(7.9, 2.6, 0.8), lens=41, expo=0.1, hero_like=True, sun=44, roof=False),
}


def state_still(name):
    s = STILLS[name]
    env(s.get("hero_like", False))
    state_final(s.get("sun"), s.get("roof", True))
    if not s.get("hero_like"):
        for c in gobo.children: c.hide_render = True
    set_camera(Vector(s["pos"]), Vector(s["tgt"]), s["lens"])
    scene.view_settings.exposure = s["expo"]


# ------------------------------------------------------------------ run
if SHOT in ("hero", "walk", "sweep", "kitchen_build"):
    W, Hh = 1080, 1920
else:
    W, Hh = 1080, 1350
scene.render.resolution_x, scene.render.resolution_y = W, Hh
scene.render.resolution_percentage = SCALE
scene.cycles.samples = SAMPLES
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.color_depth = "8"
scene.render.image_settings.compression = 15
scene.render.use_persistent_data = False
if FRLIST:
    frames = [int(x) for x in FRLIST.split(",")]
else:
    a, b = FR.split("-"); frames = list(range(int(a), int(b) + 1, STEP))
t_all = time.time()
for f in frames:
    path = os.path.join(OUT, f"{SHOT}_{f:04d}.png")
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        continue
    open(path, "wb").close()                       # claim the frame so parallel workers skip it
    t0 = time.time()
    scene.frame_set(f)
    if SHOT == "hero": state_hero(f)
    elif SHOT == "walk": state_walk(f)
    elif SHOT == "sweep": state_sweep(f)
    elif SHOT == "kitchen_build": state_kitchen_build(f)
    else: state_still(SHOT)
    bpy.context.view_layer.update()
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {SHOT} {f} done in {time.time() - t0:.1f}s", flush=True)
print(f"ALL DONE {SHOT} {len(frames)} frames in {time.time() - t_all:.0f}s", flush=True)
