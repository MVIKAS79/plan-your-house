"""Bakes the lighting of house.blend into a few texture atlases and exports web/house.glb for the three.js walkthrough.
  blender -b house.blend -P scripts/bake_web.py -- [--samples 48] [--quick]
Nothing is saved back to house.blend."""
import bpy, bmesh, math, os, sys, time, random
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in argv
REUSE = argv[argv.index("--reuse") + 1].split(",") if "--reuse" in argv else []   # smart-project is deterministic, so untouched groups can keep their atlas
SAMPLES = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 48
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web"); os.makedirs(WEB, exist_ok=True)
TMP = os.path.join(ROOT, "tex", "bake"); os.makedirs(TMP, exist_ok=True)
sys.argv = sys.argv[:sys.argv.index("--") + 1] + ["--shot", "living", "--out", "tests/_tmp"]
src = open(os.path.join(ROOT, "scripts", "render.py")).read().split("# ------------------------------------------------------------------ run")[0]
exec(src.replace("os.path.dirname(os.path.dirname(os.path.abspath(__file__)))", repr(ROOT)))
scene = bpy.context.scene
env(False)
state_final()
for c in gobo.children: c.hide_render = True
scene.view_settings.exposure = 0.95
random.seed(5)
t00 = time.time()

# ---- drop what the viewer does not need, lighten heavy modifiers
for name in ("paper_sheet", "paper_pool_patch", "page_catcher"):   # (hidden by env(False) anyway)
    bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
for o in list(bpy.data.collections["ShadowTrees"].objects):
    bpy.data.objects.remove(o, do_unlink=True)
for o in bpy.data.objects:
    o.hide_render = False
    for m in o.modifiers:
        if m.type == "SUBSURF": m.levels = 1; m.render_levels = 1
        if m.type == "BEVEL" and m.segments > 2: m.segments = 2
bpy.context.view_layer.update()

SKIP_MATS = ("leaf", "glass", "water", "far_ground")
def mat_kind(o):
    ms = [s.material.name for s in o.material_slots if s.material]
    for k in SKIP_MATS:
        if any(m.startswith(k) for m in ms): return k
    return "bake"

def group_of(o):
    k = mat_kind(o)
    if k != "bake": return {"leaf": "LEAVES", "glass": "GLASS", "water": "WATER", "far_ground": "GROUND"}[k]
    cols = [c.name for c in o.users_collection]
    wp = o.matrix_world.translation
    top = o
    while top.parent: top = top.parent
    tp = top.matrix_world.translation
    if "Floors" in cols or "Site" in cols: return "BAKED_floor"
    if "Walls" in cols: return "BAKED_walls"
    if "Roof" in cols: return "BAKED_ceiling"
    if "Backdrop" in cols: return "BAKED_outdoor"
    if "Furniture" in cols:
        inside = 5.0 <= tp.x <= 15.0 and 0.0 <= tp.y <= 8.0 or (6.4 <= tp.x <= 8.8 and 8.0 <= tp.y <= 15.2)
        return "BAKED_furniture" if inside else "BAKED_outdoor"
    return None

groups = {}
for o in list(bpy.data.objects):
    if o.type not in ("MESH", "CURVE"): continue
    g = group_of(o)
    if g: groups.setdefault(g, []).append(o)
print("GROUPS", {k: len(v) for k, v in groups.items()})

dg = bpy.context.evaluated_depsgraph_get()
joined = {}
out_coll = bpy.data.collections.new("WEB"); scene.collection.children.link(out_coll)
for g, objs in groups.items():
    bm = bmesh.new(); mats = [];
    for o in objs:
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
        me.transform(o.matrix_world)
        if g == "LEAVES" and any(c.name == "Backdrop" for c in o.users_collection) and len(me.polygons) > 3000:
            pass
        # remap material indices into the joined slot list
        idx = []
        for s in o.material_slots:
            if s.material not in mats: mats.append(s.material)
            idx.append(mats.index(s.material))
        if not idx:
            idx = [0]
        b2 = bmesh.new(); b2.from_mesh(me)
        for f in b2.faces: f.material_index = idx[min(f.material_index, len(idx) - 1)]
        if g == "LEAVES" and any(c.name == "Backdrop" for c in o.users_collection):
            kill = [f for i, f in enumerate(b2.faces) if (i // 6) % 5 >= 2]       # keep 40 % of backdrop leaves (whole leaves: 6 faces each)
            bmesh.ops.delete(b2, geom=kill, context="FACES")
        b2.to_mesh(me); b2.free()
        bm.from_mesh(me)   # appends; material indices kept
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(g); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(g, me); out_coll.objects.link(ob); joined[g] = ob
    print("JOINED", g, len(me.polygons), "faces", len(mats), "materials", flush=True)
for objs in groups.values():
    for o in objs: bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()

# ---- UV unwrap + bake
SIZES = {"BAKED_floor": 4096, "BAKED_walls": 4096, "BAKED_ceiling": 2048, "BAKED_furniture": 2048, "BAKED_outdoor": 2048}
scene.cycles.samples = 8 if QUICK else SAMPLES
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = True
bk = scene.render.bake
bk.use_pass_direct = True; bk.use_pass_indirect = True
bk.use_pass_diffuse = True; bk.use_pass_glossy = False; bk.use_pass_transmission = True; bk.use_pass_emit = True
bk.margin = 6
bk.use_clear = True
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 86
scene.render.image_settings.color_mode = "RGB"
vl = bpy.context.view_layer
for g, ob in joined.items():
    if not g.startswith("BAKED"): continue
    t0 = time.time()
    size = SIZES[g] // (4 if QUICK else 1)
    for o in bpy.data.objects: o.select_set(False)
    ob.select_set(True); vl.objects.active = ob
    while ob.data.uv_layers: ob.data.uv_layers.remove(ob.data.uv_layers[0])      # curve-derived parts bring their own UV layer; start clean
    ob.data.uv_layers.new(name="bake")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.0015, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    print("UV", g, f"{time.time() - t0:.0f}s", flush=True)
    path = os.path.join(TMP, g + ".jpg")
    ob["bake_path"] = path
    if g.replace("BAKED_", "") in REUSE and os.path.exists(path):
        print("REUSED", g, flush=True); continue
    img = bpy.data.images.new("bake_" + g, size, size, alpha=False, float_buffer=True)
    for s in ob.material_slots:
        nt = s.material.node_tree
        n = nt.nodes.get("BAKE") or nt.nodes.new("ShaderNodeTexImage"); n.name = "BAKE"
        n.image = img
        for q in nt.nodes: q.select = False
        n.select = True; nt.nodes.active = n
    bpy.ops.object.bake(type="COMBINED")
    path = os.path.join(TMP, g + ".jpg")
    img.save_render(path, scene=scene)
    print("BAKED", g, size, f"{time.time() - t0:.0f}s", flush=True)
    ob["bake_path"] = path

# ---- swap to simple export materials
def simple(name, col, alpha=1.0, tex=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = col; b.inputs["Roughness"].default_value = 1.0; b.inputs["Alpha"].default_value = alpha
    if tex:
        t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(tex)
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if alpha < 1:
        try: m.surface_render_method = "BLENDED"
        except Exception: pass
    return m

LEAFCOL = {"leaf": (0.10, 0.20, 0.06, 1), "leaf_olive": (0.16, 0.22, 0.12, 1), "leaf_hedge": (0.07, 0.14, 0.04, 1)}
for g, ob in joined.items():
    me = ob.data
    if g.startswith("BAKED"):
        m = simple("M_" + g, (1, 1, 1, 1), tex=ob["bake_path"])
        me.materials.clear(); me.materials.append(m)
        for p in me.polygons: p.material_index = 0
        for uv in list(me.uv_layers):
            if uv.name != "bake": me.uv_layers.remove(uv)
    elif g == "LEAVES":
        names = [s.material.name for s in ob.material_slots]
        new = [simple("M_" + n, LEAFCOL.get(n, (0.1, 0.2, 0.06, 1))) for n in names]
        me.materials.clear()
        for m in new: me.materials.append(m)
    elif g == "GLASS":
        me.materials.clear(); me.materials.append(simple("M_glass", (0.8, 0.9, 0.9, 1), 0.14))
        for p in me.polygons: p.material_index = 0
    elif g == "WATER":
        me.materials.clear(); me.materials.append(simple("M_water", (0.16, 0.55, 0.6, 1), 0.82))
        # keep only the top face of the water volume
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < 0.9], context="FACES"); bm.to_mesh(me); bm.free()
    elif g == "GROUND":
        me.materials.clear(); me.materials.append(simple("M_ground", (0.25, 0.28, 0.16, 1)))
for o in list(bpy.data.objects):
    if o.name not in joined:
        if o.type in ("MESH", "CURVE", "EMPTY", "LIGHT", "CAMERA"): bpy.data.objects.remove(o, do_unlink=True)
for o in bpy.data.objects: o.select_set(True)
glb = os.path.join(WEB, "house.glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=False, export_apply=True, export_yup=True, export_normals=True, export_tangents=False,
                          export_image_format="JPEG", export_jpeg_quality=84, export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                          export_draco_position_quantization=14, export_draco_texcoord_quantization=12, export_draco_normal_quantization=8,
                          export_cameras=False, export_lights=False, export_animations=False, export_extras=False)
print("EXPORTED", glb, f"{os.path.getsize(glb) / 1e6:.1f} MB", f"total {time.time() - t00:.0f}s", flush=True)
