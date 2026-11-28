"""Helpers for build_house.py: geometry primitives and procedural materials (Blender 5.2)."""
import bpy, bmesh, math, random
from mathutils import Vector, Matrix, Euler


def srgb(hexstr):
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((v / 12.92) if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c) + (1.0,)


# ------------------------------------------------------------------ collections / objects
def coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def link(obj, c):
    c.objects.link(obj)
    return obj


def empty(name, loc, c, **props):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.2
    e.location = loc
    c.objects.link(e)
    for k, v in props.items():
        e[k] = v
    return e


LOCAL = [False]   # when True, coordinates passed to the primitives are local to the parent empty (furniture)


def parent_keep(child, parent):
    child.parent = parent
    if not LOCAL[0]:
        child.matrix_parent_inverse = Matrix.Translation(-Vector(parent.location))


def mesh_obj(name, bm, mat, c, parent=None, smooth=False, sharp_angle=None):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        if sharp_angle is not None:
            try:
                me.set_sharp_from_angle(angle=sharp_angle)
            except Exception:
                pass
    ob = bpy.data.objects.new(name, me)
    if mat is not None:
        me.materials.append(mat)
    c.objects.link(ob)
    if parent is not None:
        parent_keep(ob, parent)
    return ob


def bm_box(bm, x0, y0, z0, x1, y1, z1, m=None):
    vs = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    if m is not None:
        for v in vs:
            v.co = m @ v.co
    for idx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[i] for i in idx])


def box(name, x0, y0, z0, x1, y1, z1, mat, c, parent=None, bevel=0.0, seg=2):
    bm = bmesh.new()
    bm_box(bm, min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1))
    ob = mesh_obj(name, bm, mat, c, parent)
    if bevel > 0:
        b = ob.modifiers.new("bevel", "BEVEL")
        b.width = bevel
        b.segments = seg
        b.limit_method = "ANGLE"
    return ob


def boxes(name, lst, mat, c, parent=None, bevel=0.0, seg=2):
    """Many boxes in one mesh. lst = [(x0,y0,z0,x1,y1,z1), ...]"""
    bm = bmesh.new()
    for (x0, y0, z0, x1, y1, z1) in lst:
        bm_box(bm, min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1))
    ob = mesh_obj(name, bm, mat, c, parent)
    if bevel > 0:
        b = ob.modifiers.new("bevel", "BEVEL")
        b.width = bevel
        b.segments = seg
        b.limit_method = "ANGLE"
    return ob


def soft_box(name, x0, y0, z0, x1, y1, z1, mat, c, parent=None, r=0.06, puff=0.0, rot_z=0.0, level=2, tilt=None):
    """Cushion-like rounded box. Built around its centre so it can be rotated."""
    cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    sx, sy, sz = abs(x1 - x0) / 2, abs(y1 - y0) / 2, abs(z1 - z0) / 2
    bm = bmesh.new()
    bm_box(bm, -sx, -sy, -sz, sx, sy, sz)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    ob = mesh_obj(name, bm, mat, c, None, smooth=True)
    ob.location = (cx, cy, cz)
    ob.rotation_euler = Euler((tilt[0] if tilt else 0, tilt[1] if tilt else 0, rot_z))
    b = ob.modifiers.new("bevel", "BEVEL")
    b.width = min(r, sx * 0.9, sy * 0.9, sz * 0.9)
    b.segments = 3
    b.limit_method = "ANGLE"
    b.angle_limit = math.radians(60)
    if puff > 0:
        cst = ob.modifiers.new("cast", "CAST")
        cst.cast_type = "SPHERE"
        cst.factor = puff
        cst.use_radius_as_size = False
    s = ob.modifiers.new("sub", "SUBSURF")
    s.levels = level
    s.render_levels = level
    if parent is not None:
        parent_keep(ob, parent)
    return ob


def cyl(name, x, y, z0, z1, r, mat, c, parent=None, r2=None, segs=32, cap=True, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, segments=segs, radius1=r, radius2=r if r2 is None else r2, depth=abs(z1 - z0),
                          matrix=Matrix.Translation((x, y, (z0 + z1) / 2)))
    ob = mesh_obj(name, bm, mat, c, parent, smooth=True, sharp_angle=math.radians(50))
    if bevel > 0:
        b = ob.modifiers.new("bevel", "BEVEL")
        b.width = bevel
        b.segments = 2
        b.limit_method = "ANGLE"
        b.angle_limit = math.radians(50)
    return ob


def lathe(name, profile, x, y, z, mat, c, parent=None, segs=40):
    """Revolve profile [(r, z), ...] around the vertical axis at (x, y, z)."""
    bm = bmesh.new()
    rings = []
    for (r, h) in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((x, y, z + h))])
        else:
            rings.append([bm.verts.new((x + r * math.cos(2 * math.pi * i / segs), y + r * math.sin(2 * math.pi * i / segs), z + h)) for i in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], b[0], a[j]))
            else:
                bm.faces.new((a[i], b[i], b[j], a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return mesh_obj(name, bm, mat, c, parent, smooth=True, sharp_angle=math.radians(60))


def tube(name, pts, r, mat, c, parent=None, res=8, smooth_curve=True):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 3
    cu.resolution_u = res
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS" if smooth_curve and len(pts) > 2 else "POLY")
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (co[0], co[1], co[2], 1.0)
    if sp.type == "NURBS":
        sp.use_endpoint_u = True
        sp.order_u = min(4, len(pts))
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(mat)
    c.objects.link(ob)
    if parent is not None:
        parent_keep(ob, parent)
    return ob


def leaf_bm(bm, m, length, width, fold=0.18, droop=0.0):
    """One leaf (6 verts, 4 tris-ish quads) with base at origin pointing +Y, transformed by m."""
    pts = [(0, 0, 0), (-width / 2, length * 0.42, fold * width), (-width * 0.3, length * 0.82, fold * width * 0.6 - droop * length * 0.5),
           (0, length, -droop * length), (width * 0.3, length * 0.82, fold * width * 0.6 - droop * length * 0.5), (width / 2, length * 0.42, fold * width),
           (0, length * 0.45, -droop * length * 0.15), (0, length * 0.8, -droop * length * 0.55)]
    vs = [bm.verts.new(m @ Vector(p)) for p in pts]
    bm.faces.new((vs[0], vs[6], vs[1]))
    bm.faces.new((vs[1], vs[6], vs[7], vs[2]))
    bm.faces.new((vs[2], vs[7], vs[3]))
    bm.faces.new((vs[0], vs[5], vs[6]))
    bm.faces.new((vs[5], vs[4], vs[7], vs[6]))
    bm.faces.new((vs[4], vs[3], vs[7]))


# ------------------------------------------------------------------ materials
class NT:
    def __init__(self, name):
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.t = self.m.node_tree
        self.t.nodes.clear()
        self.out = self.t.nodes.new("ShaderNodeOutputMaterial")

    def n(self, typ, **kw):
        nd = self.t.nodes.new(typ)
        ins = kw.pop("ins", {})
        for k, v in kw.items():
            setattr(nd, k, v)
        for k, v in ins.items():
            self.set(nd, k, v)
        return nd

    def set(self, nd, key, v):
        sock = nd.inputs[key]
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        else:
            sock.default_value = v

    def link(self, a, b):
        self.t.links.new(a, b)

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.t.nodes.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, nd.inputs[i])
            else:
                nd.inputs[i].default_value = v
        return nd.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        nd = self.t.nodes.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = blend
        nd.clamp_factor = True
        sock = {s.identifier: s for s in nd.inputs}
        for key, v in (("Factor_Float", fac), ("A_Color", a), ("B_Color", b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sock[key])
            else:
                sock[key].default_value = v
        return [o for o in nd.outputs if o.identifier == "Result_Color"][0]

    def ramp(self, fac, stops, interp="LINEAR"):
        nd = self.t.nodes.new("ShaderNodeValToRGB")
        cr = nd.color_ramp
        cr.interpolation = interp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for e, (p, col) in zip(cr.elements, stops):
            e.position = p
            e.color = col
        self.t.links.new(fac, nd.inputs[0])
        return nd.outputs[0]

    def noise(self, vec, scale, detail=3.0, rough=0.55, dist=0.0, dims="3D"):
        nd = self.t.nodes.new("ShaderNodeTexNoise")
        nd.noise_dimensions = dims
        if vec is not None:
            self.t.links.new(vec, nd.inputs["Vector"])
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        nd.inputs["Distortion"].default_value = dist
        return nd.outputs[0]

    def coords(self, kind="Object"):
        if kind == "World":
            return self.t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]
        return self.t.nodes.new("ShaderNodeTexCoord").outputs[kind]

    def scale_vec(self, vec, s):
        nd = self.t.nodes.new("ShaderNodeMapping")
        nd.inputs["Scale"].default_value = s
        self.t.links.new(vec, nd.inputs["Vector"])
        return nd.outputs[0]

    def bump(self, height, strength=0.2, dist=0.01, normal=None):
        nd = self.t.nodes.new("ShaderNodeBump")
        nd.inputs["Strength"].default_value = strength
        nd.inputs["Distance"].default_value = dist
        self.t.links.new(height, nd.inputs["Height"])
        if normal is not None:
            self.t.links.new(normal, nd.inputs["Normal"])
        return nd.outputs[0]

    def pbsdf(self, **ins):
        nd = self.t.nodes.new("ShaderNodeBsdfPrincipled")
        for k, v in ins.items():
            self.set(nd, k, v)
        return nd

    def finish(self, shader, reveal=False, inverse=False):
        """reveal: object colour alpha (0..1) drives an organic noise dissolve (used by floors in the hero shot)."""
        if reveal:
            oi = self.t.nodes.new("ShaderNodeObjectInfo")
            n = self.noise(self.coords("World"), 1.4, 3.0, 0.6)
            a = oi.outputs["Alpha"]
            gen = self.t.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
            vm = self.t.nodes.new("ShaderNodeVectorMath"); vm.operation = "SUBTRACT"
            self.t.links.new(gen, vm.inputs[0]); vm.inputs[1].default_value = (0.5, 0.5, 0.5)
            sp = self.t.nodes.new("ShaderNodeSeparateXYZ"); self.t.links.new(vm.outputs[0], sp.inputs[0])
            d = self.math("SQRT", self.math("ADD", self.math("MULTIPLY", sp.outputs[0], sp.outputs[0]), self.math("MULTIPLY", sp.outputs[1], sp.outputs[1])))
            d = self.math("ADD", self.math("MULTIPLY", d, 2.0), self.math("MULTIPLY", n, 0.22))      # radial wipe from the room centre, slightly organic edge
            f = self.math("DIVIDE", self.math("SUBTRACT", self.math("MULTIPLY", a, 1.75), d), 0.05, clamp=True)
            if inverse:
                f = self.math("SUBTRACT", 1.0, f)
            tr = self.t.nodes.new("ShaderNodeBsdfTransparent")
            mx = self.t.nodes.new("ShaderNodeMixShader")
            self.t.links.new(f, mx.inputs[0])
            self.t.links.new(tr.outputs[0], mx.inputs[1])
            self.t.links.new(shader, mx.inputs[2])
            shader = mx.outputs[0]
        self.t.links.new(shader, self.out.inputs["Surface"])
        return self.m


def mat_plain(name, col, rough=0.5, metallic=0.0, **extra):
    nt = NT(name)
    b = nt.pbsdf(**{"Base Color": col if len(col) == 4 else srgb(col), "Roughness": rough, "Metallic": metallic, **extra})
    return nt.finish(b.outputs[0])


def mat_plaster(name="plaster", col="#EFE8DA"):
    nt = NT(name)
    p = nt.coords("World")
    n1 = nt.noise(p, 9.0, 4.0, 0.6)
    n2 = nt.noise(p, 160.0, 2.0, 0.5)
    base = nt.mix(nt.math("MULTIPLY", n1, 0.5), srgb(col), tuple(c * 0.9 for c in srgb(col)[:3]) + (1,))
    h = nt.math("ADD", nt.math("MULTIPLY", n1, 0.6), nt.math("MULTIPLY", n2, 0.4))
    b = nt.pbsdf(**{"Base Color": base, "Roughness": 0.86, "Normal": nt.bump(h, 0.12, 0.004)})
    return nt.finish(b.outputs[0])


def _oak_cols():
    return [(0.0, srgb("#A47B4E")), (0.45, srgb("#C39A68")), (1.0, srgb("#D9B988"))]


def mat_oak_floor(name="oak_floor"):
    nt = NT(name)
    p = nt.coords("World")
    sep = nt.n("ShaderNodeSeparateXYZ")
    nt.link(p, sep.inputs[0])
    sw = nt.n("ShaderNodeCombineXYZ")           # planks run along world Y
    nt.link(sep.outputs["Y"], sw.inputs["X"]); nt.link(sep.outputs["X"], sw.inputs["Y"])
    br = nt.n("ShaderNodeTexBrick", offset=0.37, offset_frequency=2)
    nt.link(sw.outputs[0], br.inputs["Vector"])
    for k, v in (("Color1", (0, 0, 0, 1)), ("Color2", (1, 1, 1, 1)), ("Mortar", (0.5, 0.5, 0.5, 1)), ("Scale", 1.0), ("Mortar Size", 0.0018), ("Mortar Smooth", 0.3),
                 ("Bias", 0.0), ("Brick Width", 1.7), ("Row Height", 0.14)):
        br.inputs[k].default_value = v
    v = nt.n("ShaderNodeSeparateColor")
    nt.link(br.outputs["Color"], v.inputs[0])
    plank = v.outputs[0]
    # grain: stretched noise, shifted per plank
    gv = nt.n("ShaderNodeCombineXYZ")
    nt.link(nt.math("MULTIPLY", sep.outputs["Y"], 1.6), gv.inputs["X"])
    nt.link(nt.math("MULTIPLY", sep.outputs["X"], 34.0), gv.inputs["Y"])
    nt.link(nt.math("MULTIPLY", plank, 37.0), gv.inputs["Z"])
    g = nt.noise(gv.outputs[0], 1.0, 5.0, 0.62, 0.6)
    g2 = nt.noise(nt.scale_vec(gv.outputs[0], (0.6, 9.0, 1.0)), 1.0, 3.0, 0.6)
    gg = nt.math("ADD", nt.math("MULTIPLY", g, 0.6), nt.math("MULTIPLY", g2, 0.4))
    colr = nt.ramp(nt.math("ADD", nt.math("MULTIPLY", gg, 0.8), nt.math("MULTIPLY", plank, 0.3)), [(0.22, srgb("#A27C4E")), (0.5, srgb("#C29D6E")), (0.8, srgb("#D8BC92"))])
    colr = nt.mix(nt.math("MULTIPLY", br.outputs["Fac"], 0.6), colr, srgb("#5A4128"))
    rough = nt.math("ADD", 0.26, nt.math("MULTIPLY", gg, 0.22))
    h = nt.math("SUBTRACT", nt.math("MULTIPLY", gg, 0.15), br.outputs["Fac"])
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": rough, "Normal": nt.bump(h, 0.25, 0.0015)})
    return nt.finish(b.outputs[0], reveal=True)


def mat_oak(name="oak", axis="X", tone=0.0, scale=1.0):
    nt = NT(name)
    p = nt.coords("Object")
    s = {"X": (2.0, 40.0, 40.0), "Y": (40.0, 2.0, 40.0), "Z": (40.0, 40.0, 2.0)}[axis]
    v = nt.scale_vec(p, tuple(q * scale for q in s))
    g = nt.noise(v, 1.0, 5.0, 0.62, 0.8)
    stops = [(0.25, srgb("#A8814F")), (0.55, srgb("#C39C69")), (0.85, srgb("#D6B585"))]
    if tone:
        stops = [(q, tuple(c * (1 + tone) for c in col[:3]) + (1,)) for q, col in stops]
    colr = nt.ramp(g, stops)
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": nt.math("ADD", 0.38, nt.math("MULTIPLY", g, 0.15)), "Normal": nt.bump(g, 0.12, 0.001)})
    return nt.finish(b.outputs[0])


def mat_stone(name="stone", base="#E6DFD2", vein="#BFB4A2", rough=0.28, world=False, reveal=False, grid=None):
    nt = NT(name)
    p = nt.coords("World" if world else "Object")
    n1 = nt.noise(p, 1.6, 6.0, 0.6, 1.4)
    n2 = nt.noise(p, 22.0, 3.0, 0.6)
    veins = nt.math("SUBTRACT", 1.0, nt.math("MULTIPLY", nt.math("ABSOLUTE", nt.math("SUBTRACT", n1, 0.5)), 14.0), clamp=True)
    colr = nt.mix(nt.math("MULTIPLY", veins, 0.5), srgb(base), srgb(vein))
    colr = nt.mix(nt.math("MULTIPLY", n2, 0.25), colr, tuple(c * 0.86 for c in srgb(base)[:3]) + (1,))
    h = n2
    if grid:
        br = nt.n("ShaderNodeTexBrick", offset=0.0)
        nt.link(nt.coords("World"), br.inputs["Vector"])
        for k, v in (("Scale", 1.0), ("Mortar Size", 0.004), ("Mortar Smooth", 0.2), ("Brick Width", grid[0]), ("Row Height", grid[1]), ("Color1", (1, 1, 1, 1)), ("Color2", (0.9, 0.9, 0.9, 1))):
            br.inputs[k].default_value = v
        colr = nt.mix(nt.math("MULTIPLY", br.outputs["Fac"], 0.6), nt.mix(1.0, colr, br.outputs["Color"], "MULTIPLY"), srgb("#8E877A"))
        h = nt.math("SUBTRACT", nt.math("MULTIPLY", n2, 0.2), br.outputs["Fac"])
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": nt.math("ADD", rough, nt.math("MULTIPLY", n2, 0.1)), "Normal": nt.bump(h, 0.15, 0.002)})
    return nt.finish(b.outputs[0], reveal=reveal)


def mat_fabric(name, col, col2=None, rough=0.92, sheen=0.35, weave=260.0, slub=0.5, bump=0.35):
    nt = NT(name)
    p = nt.coords("Object")
    c1 = srgb(col) if isinstance(col, str) else col
    c2 = srgb(col2) if col2 else tuple(c * 0.72 for c in c1[:3]) + (1,)
    n_big = nt.noise(p, 5.0, 3.0, 0.6)
    n_slub_a = nt.noise(nt.scale_vec(p, (220.0, 14.0, 220.0)), 1.0, 2.0, 0.5)
    n_slub_b = nt.noise(nt.scale_vec(p, (14.0, 220.0, 220.0)), 1.0, 2.0, 0.5)
    n_weave = nt.noise(p, weave, 2.0, 0.6)
    sl = nt.math("MULTIPLY", nt.math("ADD", n_slub_a, n_slub_b), 0.5)
    f = nt.math("ADD", nt.math("MULTIPLY", nt.math("SUBTRACT", n_big, 0.5), 0.5), nt.math("MULTIPLY", nt.math("SUBTRACT", sl, 0.5), slub * 1.6))
    colr = nt.mix(nt.math("ADD", 0.38, f, clamp=True), c1, c2)
    h = nt.math("ADD", nt.math("MULTIPLY", n_weave, 0.6), nt.math("MULTIPLY", sl, 0.8))
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": rough, "Sheen Weight": sheen, "Sheen Roughness": 0.5, "Specular IOR Level": 0.2, "Normal": nt.bump(h, bump, 0.002)})
    return nt.finish(b.outputs[0])


def mat_rug(name="rug"):
    nt = NT(name)
    p = nt.coords("Object")
    n = nt.noise(p, 420.0, 2.0, 0.7)
    n2 = nt.noise(p, 3.0, 3.0, 0.6)
    wv = nt.n("ShaderNodeTexWave", wave_type="BANDS", bands_direction="X")
    nt.link(p, wv.inputs["Vector"])
    wv.inputs["Scale"].default_value = 5.2
    wv.inputs["Distortion"].default_value = 1.2
    wv.inputs["Detail"].default_value = 1.0
    stripe = nt.math("GREATER_THAN", wv.outputs["Fac"], 0.86)
    colr = nt.mix(nt.math("MULTIPLY", n2, 0.5), srgb("#E4DCCB"), srgb("#D2C7B2"))
    colr = nt.mix(nt.math("MULTIPLY", stripe, 0.55), colr, srgb("#A89A82"))
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": 0.97, "Sheen Weight": 0.5, "Specular IOR Level": 0.1, "Normal": nt.bump(n, 0.8, 0.004)})
    return nt.finish(b.outputs[0])


def mat_glass(name="glass", tint=(0.93, 0.97, 0.95, 1), ior=1.5, rough=0.0, bump_scale=None):
    nt = NT(name)
    g = nt.n("ShaderNodeBsdfGlass")
    g.inputs["Color"].default_value = tint
    g.inputs["IOR"].default_value = ior
    g.inputs["Roughness"].default_value = rough
    if bump_scale:
        n = nt.noise(nt.coords("World"), bump_scale, 2.0, 0.5, 0.3)
        nt.link(nt.bump(n, 0.12, 0.02), g.inputs["Normal"])
    tr = nt.n("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = tint
    lp = nt.n("ShaderNodeLightPath")
    mx = nt.n("ShaderNodeMixShader")
    nt.link(nt.math("MAXIMUM", lp.outputs["Is Shadow Ray"], lp.outputs["Is Diffuse Ray"]), mx.inputs[0])
    nt.link(g.outputs[0], mx.inputs[1])
    nt.link(tr.outputs[0], mx.inputs[2])
    return nt.finish(mx.outputs[0])


def mat_leaf(name="leaf", a="#3F6B2C", b="#6E8F3A"):
    nt = NT(name)
    p = nt.coords("World")
    n = nt.noise(p, 9.0, 2.0, 0.5)
    colr = nt.mix(n, srgb(a), srgb(b))
    d = nt.pbsdf(**{"Base Color": colr, "Roughness": 0.42, "Specular IOR Level": 0.4})
    tl = nt.n("ShaderNodeBsdfTranslucent")
    nt.link(nt.mix(0.5, colr, srgb("#B7C94A")), tl.inputs["Color"])
    mx = nt.n("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.3
    nt.link(d.outputs[0], mx.inputs[1])
    nt.link(tl.outputs[0], mx.inputs[2])
    return nt.finish(mx.outputs[0])


def mat_emit(name, col, strength):
    nt = NT(name)
    e = nt.n("ShaderNodeEmission")
    e.inputs["Color"].default_value = col
    e.inputs["Strength"].default_value = strength
    return nt.finish(e.outputs[0])


def mat_shade(name="lampshade", col="#EFE3CC", glow=1.2):
    """Linen lamp shade: translucent + a little emission so it glows without relying on caustic paths."""
    nt = NT(name)
    p = nt.coords("Object")
    n = nt.noise(p, 300.0, 2.0, 0.6)
    d = nt.pbsdf(**{"Base Color": srgb(col), "Roughness": 0.9, "Normal": nt.bump(n, 0.3, 0.002), "Emission Color": srgb("#FFC98A"), "Emission Strength": glow})
    tl = nt.n("ShaderNodeBsdfTranslucent")
    tl.inputs["Color"].default_value = srgb(col)
    mx = nt.n("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.45
    nt.link(d.outputs[0], mx.inputs[1])
    nt.link(tl.outputs[0], mx.inputs[2])
    return nt.finish(mx.outputs[0])


def mat_lawn(name="lawn"):
    nt = NT(name)
    p = nt.coords("World")
    n1 = nt.noise(p, 1.3, 4.0, 0.6)
    n2 = nt.noise(p, 90.0, 3.0, 0.7)
    n3 = nt.noise(nt.scale_vec(p, (500.0, 500.0, 40.0)), 1.0, 1.0, 0.5)
    colr = nt.ramp(nt.math("ADD", nt.math("MULTIPLY", n1, 0.6), nt.math("MULTIPLY", n2, 0.4)), [(0.3, srgb("#55702F")), (0.55, srgb("#6F8B3C")), (0.8, srgb("#8CA24C"))])
    colr = nt.mix(nt.math("MULTIPLY", n3, 0.35), colr, srgb("#3E5522"))
    h = nt.math("ADD", n2, n3)
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": 0.85, "Sheen Weight": 0.4, "Specular IOR Level": 0.25, "Normal": nt.bump(h, 0.9, 0.02)})
    return nt.finish(b.outputs[0], reveal=True)


def mat_paper(name, image_path, reveal=False, inverse=False):
    nt = NT(name)
    img = bpy.data.images.load(image_path)
    tex = nt.n("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    nt.link(nt.coords("UV"), tex.inputs["Vector"])
    b = nt.pbsdf(**{"Base Color": tex.outputs["Color"], "Roughness": 1.0, "Specular IOR Level": 0.0})
    return nt.finish(b.outputs[0], reveal=reveal, inverse=inverse)


def mat_art(name="art"):
    nt = NT(name)
    p = nt.coords("Object")
    n = nt.noise(nt.scale_vec(p, (1.0, 1.0, 1.6)), 1.15, 1.5, 0.45, 1.6)
    colr = nt.ramp(n, [(0.0, srgb("#E9E1D0")), (0.40, srgb("#E9E1D0")), (0.43, srgb("#C8693C")), (0.53, srgb("#C8693C")), (0.56, srgb("#D9A65A")), (0.62, srgb("#D9A65A")),
                       (0.65, srgb("#EDE6D8")), (0.74, srgb("#EDE6D8")), (0.77, srgb("#5E6B4E")), (0.84, srgb("#5E6B4E")), (0.87, srgb("#2E2B28"))], interp="LINEAR")
    n2 = nt.noise(p, 180.0, 2.0, 0.6)
    b = nt.pbsdf(**{"Base Color": colr, "Roughness": 0.9, "Normal": nt.bump(n2, 0.25, 0.002)})
    return nt.finish(b.outputs[0])


def mat_water(name="water", tint=(0.72, 0.94, 0.95, 1)):
    """Art-directed pool water: tinted see-through + Fresnel reflection with soft ripples (no refraction, so the lit basin always reads)."""
    nt = NT(name)
    n = nt.noise(nt.coords("World"), 2.4, 2.0, 0.5, 0.4)
    nrm = nt.bump(n, 0.1, 0.02)
    tr = nt.n("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = tint
    gl = nt.n("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.02
    nt.link(nrm, gl.inputs["Normal"])
    fr = nt.n("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.33
    nt.link(nrm, fr.inputs["Normal"])
    lp = nt.n("ShaderNodeLightPath")
    cam = nt.math("MULTIPLY", fr.outputs[0], lp.outputs["Is Camera Ray"])
    mx = nt.n("ShaderNodeMixShader")
    nt.link(cam, mx.inputs[0])
    nt.link(tr.outputs[0], mx.inputs[1])
    nt.link(gl.outputs[0], mx.inputs[2])
    return nt.finish(mx.outputs[0])
