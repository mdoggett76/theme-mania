"""The coral reef for the Blender backdrop, modelled from code: encrusted rocks, brain coral, staghorn and table
coral, tube sponges, sea fans, an anemone, seagrass and kelp.

Swaying parts use a Displace modifier whose texture is sampled through an Empty that travels round a circle a whole
number of times per loop, weighted by height, so the sway repeats exactly every N frames.
"""
import math
import random

import bpy
from mathutils import Vector

import scene as S

R = random.Random()


# ------------------------------------------------------------------ materials
def coral_material(name, col, tip=None, sss=0.35, rough=0.5, caustic=0.6, bump=(40, 0.35)):
    """coral: subsurface glow, fine polyp bump, optional paler tips (by height within the object)"""
    m, nt = S.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Subsurface Radius"].default_value = (0.5, 0.25, 0.15)
    b.inputs["Subsurface Scale"].default_value = 0.05
    colour = None
    if tip:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        S.link(nt, tc.outputs["Generated"], sep.inputs[0])
        rmp = nt.nodes.new("ShaderNodeMapRange")
        rmp.inputs["From Min"].default_value = 0.55
        rmp.inputs["From Max"].default_value = 1.0
        S.link(nt, sep.outputs["Z"], rmp.inputs["Value"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = (*col, 1)
        mix.inputs[7].default_value = (*tip, 1)
        S.link(nt, rmp.outputs[0], mix.inputs["Factor"])
        colour = mix.outputs[2]
        S.link(nt, colour, b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*col, 1)
    if bump:
        nz = nt.nodes.new("ShaderNodeTexVoronoi")
        nz.inputs["Scale"].default_value = bump[0]
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump[1]
        bn.inputs["Distance"].default_value = 0.01
        S.link(nt, nz.outputs["Distance"], bn.inputs["Height"])
        S.link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    if caustic:
        cg = nt.nodes.new("ShaderNodeGroup")
        cg.node_tree = bpy.data.node_groups["CausticLight"]
        cg.inputs["Strength"].default_value = caustic
        if colour is not None:
            S.link(nt, colour, b.inputs["Emission Color"])
        else:
            b.inputs["Emission Color"].default_value = (*col, 1)
        S.link(nt, cg.outputs["Light"], b.inputs["Emission Strength"])
    return m


def rock_material():
    """dark reef rock, encrusted: pink coralline algae and green turf in noisy patches, rough bump"""
    m, nt = S.node_mat("Rock")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.9
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 1.6
    n1.inputs["Detail"].default_value = 6
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 3.1
    n2.inputs["Detail"].default_value = 6
    stone = (0.11, 0.12, 0.13)
    pink = (0.42, 0.22, 0.3)
    turf = (0.14, 0.2, 0.1)
    mixa = nt.nodes.new("ShaderNodeMix")
    mixa.data_type = "RGBA"
    mixa.inputs[6].default_value = (*stone, 1)
    mixa.inputs[7].default_value = (*pink, 1)
    ra = nt.nodes.new("ShaderNodeMapRange")
    ra.inputs["From Min"].default_value = 0.52
    ra.inputs["From Max"].default_value = 0.6
    S.link(nt, n1.outputs["Fac"], ra.inputs["Value"])
    S.link(nt, ra.outputs[0], mixa.inputs["Factor"])
    mixb = nt.nodes.new("ShaderNodeMix")
    mixb.data_type = "RGBA"
    S.link(nt, mixa.outputs[2], mixb.inputs[6])
    mixb.inputs[7].default_value = (*turf, 1)
    rb = nt.nodes.new("ShaderNodeMapRange")
    rb.inputs["From Min"].default_value = 0.55
    rb.inputs["From Max"].default_value = 0.62
    S.link(nt, n2.outputs["Fac"], rb.inputs["Value"])
    S.link(nt, rb.outputs[0], mixb.inputs["Factor"])
    S.link(nt, mixb.outputs[2], b.inputs["Base Color"])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 18
    bn = nt.nodes.new("ShaderNodeBump")
    bn.inputs["Strength"].default_value = 0.6
    S.link(nt, vor.outputs["Distance"], bn.inputs["Height"])
    S.link(nt, bn.outputs["Normal"], b.inputs["Normal"])
    cg = nt.nodes.new("ShaderNodeGroup")
    cg.node_tree = bpy.data.node_groups["CausticLight"]
    cg.inputs["Strength"].default_value = 0.5
    S.link(nt, mixb.outputs[2], b.inputs["Emission Color"])
    S.link(nt, cg.outputs["Light"], b.inputs["Emission Strength"])
    return m


# ------------------------------------------------------------------ shapes
def tube(points, radii, mat, name="tube", res=8):
    """a tapered tube along points (a bevelled curve)"""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    cu.resolution_u = res
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, p, r in zip(sp.bezier_points, points, radii):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        bp.radius = r
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat)
    return o


def rock(x, y, size, mat, flat=0.6):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=size, location=(x, y, size * 0.05))
    o = bpy.context.object
    o.scale = (1.3 + R.random() * 0.4, 1.0, flat)
    # big lumps, then smaller knobs, then pitting - each sized to the rock so nothing folds over itself
    for tex_type, scale, strength in (("CLOUDS", 0.55, 0.28), ("CLOUDS", 0.22, 0.1), ("VORONOI", 0.12, 0.05)):
        t = bpy.data.textures.new(f"rock_{tex_type}", tex_type)
        t.noise_scale = scale * size
        d = o.modifiers.new(tex_type, "DISPLACE")
        d.texture = t
        d.strength = size * strength
        d.texture_coords = "GLOBAL"
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return o


def brain_coral(x, y, z, r, col):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=r, location=(x, y, z))
    o = bpy.context.object
    o.scale = (1, 1, 0.6)
    m, nt = S.node_mat("Brain")
    b = nt.nodes["Principled BSDF"]
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.inputs["Scale"].default_value = 5.5
    wave.inputs["Distortion"].default_value = 12
    wave.inputs["Detail"].default_value = 4
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.03
    S.link(nt, wave.outputs["Fac"], bump.inputs["Height"])
    S.link(nt, bump.outputs["Normal"], b.inputs["Normal"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (*[c * 0.5 for c in col], 1)
    mix.inputs[7].default_value = (*col, 1)
    S.link(nt, wave.outputs["Fac"], mix.inputs["Factor"])
    S.link(nt, mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.5
    b.inputs["Subsurface Weight"].default_value = 0.3
    b.inputs["Subsurface Radius"].default_value = (0.5, 0.25, 0.15)
    b.inputs["Subsurface Scale"].default_value = 0.05
    cg = nt.nodes.new("ShaderNodeGroup")
    cg.node_tree = bpy.data.node_groups["CausticLight"]
    cg.inputs["Strength"].default_value = 0.6
    S.link(nt, mix.outputs[2], b.inputs["Emission Color"])
    S.link(nt, cg.outputs["Light"], b.inputs["Emission Strength"])
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o


def staghorn(x, y, z, size, mat, depth=4):
    """branching coral: tapered branches splitting upwards, each a tube"""
    def grow(p, d, length, radius, level):
        pts, rads = [p], [radius]
        cur = Vector(p)
        dirn = Vector(d).normalized()
        for _ in range(3):
            dirn = (dirn + Vector((R.uniform(-0.25, 0.25), R.uniform(-0.25, 0.25), 0.18))).normalized()
            cur = cur + dirn * (length / 3)
            pts.append(cur.copy())
            rads.append(radius * (0.8 if level else 0.7))
        tube(pts, rads, mat, "staghorn")
        if level > 0:
            for _ in range(R.choice((2, 2, 3))):
                nd = (dirn + Vector((R.uniform(-0.8, 0.8), R.uniform(-0.8, 0.8), R.uniform(0.1, 0.6)))).normalized()
                grow(cur, nd, length * R.uniform(0.6, 0.8), radius * 0.72, level - 1)
    for _ in range(R.choice((3, 4, 5))):
        d0 = Vector((R.uniform(-0.6, 0.6), R.uniform(-0.6, 0.6), 1.0))
        grow((x, y, z), d0, size * R.uniform(0.35, 0.5), size * 0.06, depth - 1)


def table_coral(x, y, r, mat):
    tube([(x, y, 0), (x + 0.05, y, r * 0.25), (x, y, r * 0.42)], [r * 0.14, r * 0.1, r * 0.12], mat, "stalk")
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r, depth=r * 0.08, location=(x, y, r * 0.45))
    o = bpy.context.object
    t = bpy.data.textures.new("tabletop", "CLOUDS")
    t.noise_scale = 0.3
    d = o.modifiers.new("ripple", "DISPLACE")
    d.texture = t
    d.strength = r * 0.08
    o.modifiers.new("bevel", "BEVEL").width = r * 0.03
    o.data.materials.append(mat)
    bpy.ops.object.shade_smooth()


def sponges(x, y, h, mat):
    inner = S.lit_material("SpongeInside", (0.03, 0.02, 0.03), rough=0.9, caustic=0)
    for i in range(R.choice((3, 4, 5))):
        px, py = x + R.uniform(-0.35, 0.35) * h, y + R.uniform(-0.3, 0.3) * h
        hh = h * R.uniform(0.5, 1.0)
        rr = h * R.uniform(0.09, 0.13)
        bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=rr, depth=hh, location=(px, py, hh / 2))
        o = bpy.context.object
        sol = o.modifiers.new("wall", "SOLIDIFY")
        sol.thickness = rr * 0.25
        bm = o.data
        o.data.materials.append(mat)
        o.data.materials.append(inner)
        # open the top: delete the top cap face
        import bmesh
        bmm = bmesh.new()
        bmm.from_mesh(bm)
        tops = [f for f in bmm.faces if f.normal.z > 0.9]
        bmesh.ops.delete(bmm, geom=tops, context="FACES")
        bmm.to_mesh(bm)
        bmm.free()
        o.rotation_euler = (R.uniform(-0.12, 0.12), R.uniform(-0.12, 0.12), 0)
        bpy.ops.object.shade_smooth()


def sea_fan(x, y, size, mat, face=0.0):
    """a flat fan of fine branches; light shows through it"""
    def br(p, ang, length, radius, level):
        q = (p[0] + math.cos(face) * length * math.cos(ang), p[1] + math.sin(face) * length * math.cos(ang),
             p[2] + length * math.sin(ang))
        tube([p, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2 + length * 0.05), q], [radius, radius * 0.9, radius * 0.8],
             mat, "fan", res=4)
        if level:
            for da in (-0.33, 0.33):
                br(q, ang + da + R.uniform(-0.1, 0.1), length * 0.78, radius * 0.75, level - 1)
    br((x, y, 0), math.pi / 2, size * 0.3, size * 0.02, 6)


# ------------------------------------------------------------------ swaying plants
def sway_driver_empty(name, radius, k, phase):
    """an Empty circling (whole number k of turns per loop) used as the texture coordinates of a sway"""
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    S.theta_driver(e, "location", f"{radius}*cos({k}*t+{phase})", 0)
    S.theta_driver(e, "location", f"{radius}*sin({k}*t+{phase})", 1)
    return e


def add_sway(o, empty, strength, scale=0.4):
    vg = o.vertex_groups.new(name="sway")
    zs = [v.co.z for v in o.data.vertices]
    lo, hi = min(zs), max(zs)
    for v in o.data.vertices:
        vg.add([v.index], ((v.co.z - lo) / max(hi - lo, 1e-6)) ** 1.6, "REPLACE")
    t = bpy.data.textures.new("swaytex", "CLOUDS")
    t.noise_scale = scale
    for axis in ("X", "Y"):
        d = o.modifiers.new("sway" + axis, "DISPLACE")
        d.texture = t
        d.texture_coords = "OBJECT"
        d.texture_coords_object = empty
        d.direction = axis
        d.strength = strength
        d.mid_level = 0.5
        d.vertex_group = "sway"


def to_mesh(o):
    bpy.context.view_layer.objects.active = o
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    o.select_set(True)
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def seagrass(cx, cy, spread, count, mat, empty):
    blades = []
    for _ in range(count):
        x, y = cx + R.uniform(-spread, spread), cy + R.uniform(-spread * 0.6, spread * 0.6)
        h = R.uniform(0.35, 0.9)
        lean = Vector((R.uniform(-0.1, 0.1), R.uniform(-0.1, 0.1), 1)).normalized()
        pts = [(x, y, 0), tuple(Vector((x, y, 0)) + lean * h * 0.5), tuple(Vector((x, y, 0)) + lean * h)]
        blades.append(tube(pts, [0.012, 0.01, 0.003], mat, "blade", res=4))
    meshes = [to_mesh(b) for b in blades]
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for m_ in meshes:
        m_.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    o = bpy.context.object
    add_sway(o, empty, 0.18)
    return o


def kelp(x, y, h, mat, empty):
    pts = [(x + 0.15 * math.sin(i * 0.9), y, h * i / 8) for i in range(9)]
    stipe = to_mesh(tube(pts, [0.03] * 8 + [0.01], mat, "kelp"))
    add_sway(stipe, empty, 0.9, scale=1.2)


def anemone(x, y, r, mat_body, mat_tent, empty):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=r * 0.5, location=(x, y, r * 0.25))
    body = bpy.context.object
    body.data.materials.append(mat_body)
    bpy.ops.object.shade_smooth()
    tents = []
    for i in range(70):
        a = R.uniform(0, math.tau)
        rr = R.uniform(0.15, 0.95) * r
        base = Vector((x + rr * math.cos(a), y + rr * math.sin(a), r * 0.5))
        out = Vector((math.cos(a), math.sin(a), 0)) * R.uniform(0.2, 0.6)
        up = Vector((0, 0, 1))
        ln = r * R.uniform(0.7, 1.1)
        pts = [tuple(base), tuple(base + (up * 0.6 + out * 0.4) * ln * 0.5), tuple(base + (up * 0.7 + out) * ln)]
        tents.append(tube(pts, [r * 0.05, r * 0.045, r * 0.035], mat_tent, "tentacle", res=4))
    meshes = [to_mesh(t_) for t_ in tents]
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for m_ in meshes:
        m_.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    o = bpy.context.object
    add_sway(o, empty, r * 0.35, scale=r * 1.2)


# ------------------------------------------------------------------ layout
def build(seed=4):
    R.seed(seed)
    rockm = rock_material()
    corals = {
        "pink": coral_material("CoralPink", (0.62, 0.26, 0.3), tip=(0.95, 0.75, 0.7)),
        "purple": coral_material("CoralPurple", (0.32, 0.2, 0.55), tip=(0.7, 0.6, 0.9)),
        "ochre": coral_material("CoralOchre", (0.55, 0.38, 0.18), tip=(0.9, 0.8, 0.55)),
        "teal": coral_material("CoralTeal", (0.15, 0.4, 0.38), tip=(0.55, 0.85, 0.75)),
        "orange": coral_material("CoralOrange", (0.75, 0.32, 0.12), tip=(0.98, 0.7, 0.4)),
    }
    table = coral_material("TableCoral", (0.38, 0.42, 0.3), bump=(60, 0.4))
    fan_red = coral_material("FanRed", (0.55, 0.08, 0.15), sss=0.6, bump=None)
    fan_purple = coral_material("FanPurple", (0.35, 0.1, 0.45), sss=0.6, bump=None)
    sponge_cols = [coral_material("SpongePurple", (0.3, 0.12, 0.38), bump=(30, 0.5)),
                   coral_material("SpongeYellow", (0.6, 0.5, 0.12), bump=(30, 0.5)),
                   coral_material("SpongeOrange", (0.6, 0.25, 0.1), bump=(30, 0.5))]
    grass = coral_material("Seagrass", (0.08, 0.28, 0.12), sss=0.5, bump=None, caustic=0.3)
    kelpm = coral_material("Kelp", (0.18, 0.22, 0.06), sss=0.5, bump=None, caustic=0.2)
    anem_body = coral_material("AnemoneBody", (0.45, 0.12, 0.3), bump=None)
    anem_tent = coral_material("AnemoneTentacle", (0.8, 0.45, 0.6), tip=(1.0, 0.85, 0.9), sss=0.6, bump=None)

    sway_a = sway_driver_empty("SwayA", 0.8, 3, 0.0)
    sway_b = sway_driver_empty("SwayB", 1.2, 1, 1.3)

    # reef clusters across the frame (camera at y=-9 looking +y); each: x, y, scale
    clusters = [(-6.5, 0.5, 1.3), (-2.5, 2.5, 1.1), (1.5, 0.8, 1.4), (5.5, 2.2, 1.2), (8.0, -0.5, 1.2), (-8.5, 5, 1.2),
                (-3.5, 7, 1.3), (1.5, 6.5, 1.2), (6.5, 7.5, 1.3), (0, 12, 1.5), (-8, 12, 1.4), (8, 13, 1.4),
                (-4.5, -2.5, 0.9), (4.0, -2.8, 0.9)]
    for cx, cy, sc in clusters:
        rock(cx, cy, 1.6 * sc, rockm)
        rock(cx + 1.4 * sc, cy + 0.6, 1.0 * sc, rockm, flat=0.5)
        for _ in range(2):
            brain_coral(cx + R.uniform(-1.6, 1.6) * sc, cy + R.uniform(-1.0, 0.2), R.uniform(0.6, 1.0) * sc,
                        R.uniform(0.3, 0.55) * sc, R.choice([(0.7, 0.45, 0.35), (0.6, 0.5, 0.3), (0.5, 0.35, 0.55)]))
        for _ in range(2):
            staghorn(cx + R.uniform(-1.3, 1.3) * sc, cy + R.uniform(-0.6, 0.4), 0.8 * sc, R.uniform(1.2, 1.8) * sc,
                     R.choice(list(corals.values())))
        if R.random() < 0.6:
            table_coral(cx + R.uniform(-1.5, 1.5) * sc, cy + R.uniform(0.5, 1.5), 0.8 * sc, table)
        sponges(cx + R.uniform(-2, 2) * sc, cy - R.uniform(0.6, 1.4), 1.0 * sc, R.choice(sponge_cols))
        if R.random() < 0.8:
            sea_fan(cx + R.uniform(-1.8, 1.8) * sc, cy + R.uniform(0.6, 1.6), 2.2 * sc, R.choice((fan_red, fan_purple)),
                    face=R.uniform(-0.3, 0.3))
    anemone(0.2, -1.4, 0.6, anem_body, anem_tent, sway_a)
    for gx, gy in ((-4.5, -0.8), (-0.8, -2.2), (2.8, -1.6), (6.2, -1.2), (-8.5, 2), (9.5, 3)):
        seagrass(gx, gy, 1.1, 110, grass, sway_a)
    for kx in (-9.0, -8.3, -7.6, 7.8, 8.6, 9.3):
        kelp(kx, R.uniform(1, 4), R.uniform(7, 11), kelpm, sway_b)
    # far reef silhouettes (the water haze does the rest)
    for i in range(18):
        rock(R.uniform(-40, 40), R.uniform(22, 45), R.uniform(2.5, 5.5), rockm, flat=0.5)
