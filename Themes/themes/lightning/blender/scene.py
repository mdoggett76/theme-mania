"""Lightning backdrop in Blender: a thunderstorm at night over a town.

    python engine/blender/run.py lightning build [--res 1280x720]     build + save the scene
    python engine/blender/run.py lightning still 303 out.png          one frame;  ... check / preview

The picture: seen from a hillside, a town on both banks of a river climbs the far slope (about 2,000 houses with
pitched roofs, a church spire, a town hall with a lit clock, street lamps, lit windows, wet roofs and streets, trees),
with dark hills behind. Above it stands a towering storm: a cumulonimbus wall a few kilometres off with a flat dark
base, rain curtains under it and low ragged scud drifting towards the viewer. Eight forked lightning strikes and ten
soft sheet-lightning glows light the clouds from inside and the town below. Each strike lights the town from where
the bolt is (lights on the channel: direction, cast shadows, fall-off) and fades over about nine frames; see lightning().

Files: town.py (land and town as numpy data), clouds.py (the two OpenVDB cloud grids), bolts.py (fractal bolts and
the timetable), this file (materials, lights, keyframes, render settings).

Seamless loop (N = 1200 frames, 40 s):
  * every strike and glow is keyframed (CONSTANT keys, one per frame) and lies wholly inside the loop, so frames 0
    and N are both quiet (bolts.timetable checks it);
  * the scud field repeats every clouds.SCUD_TILE metres along its drift and moves exactly one tile per loop; the
    near end of its row is overhead (above the view) and the far end is behind the storm's rain core;
  * the river's ripples use two cross-faded drifting copies (gnkit S.flow), windows that switch off and on use
    sin(whole cycles), and the storm wall, the town and the camera stand still.

Render: Cycles (OptiX, denoised), 20 samples, 2 volume bounces, no motion blur, bloom in the compositor.
Light: between strikes a dim blue sky, a weak cold fill light from the front left ("StormGlow") and the town's own
lights; the 260 nearest street lamps are real lights, the windows and the other lamps only glow.
Test switches (environment): LT_SAMPLES, LT_VOX (wall voxel, m), LT_SCUD_VOX (must divide 1200),
LT_DENSITY, LT_EXPOSURE, LT_FLASH (strike power), LT_SHEET, LT_TOWNFLASH (the flash on the town), LT_TOWNFILL (its
soft part), LT_LOW, LT_KEYSIZE, LT_LAMPS (number of real lamp lights), LT_PARTS (comma list: town,trees,wall,scud,bolts).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import bltools as B  # noqa: E402
import bolts as BO  # noqa: E402
import clouds as CL  # noqa: E402
import town as TW  # noqa: E402
from gnkit import S  # noqa: E402

N = B.N
TAU = 2 * math.pi
WORK = os.path.join(LIB, "build", "lightning", "blender")


def envf(name, default):
    return float(os.environ.get(name, default))


PARTS = os.environ.get("LT_PARTS", "town,trees,wall,scud,bolts").split(",")
VOX = envf("LT_VOX", "25")
SCUD_VOX = envf("LT_SCUD_VOX", "12.5")
DENSITY = envf("LT_DENSITY", "0.012")
FLASH = envf("LT_FLASH", "1.0") * 3.0e7          # watts of one channel light at a strike's peak
SHEET = envf("LT_SHEET", "1.0") * 1.5e8
TOWN_FLASH = envf("LT_TOWNFLASH", "8.0")       # the flash on the town: the key lights' strength at the middle of the town (as a sun's, W/m2) at a full-power stroke
TOWN_FILL = envf("LT_TOWNFILL", "0.3")         # the soft fill from above, as a fraction of TOWN_FLASH
LOW = envf("LT_LOW", "0.5")                    # the light under the cloud base beside a distant ground strike, as a fraction of FLASH
KEY_SIZE = envf("LT_KEYSIZE", "60.0")          # radius of a key light, m (the edge of a shadow 20 m long is about 1 m wide)
KEY_RGB = (0.70, 0.80, 1.0)                    # the flash on the town: blue-white
TOWN_MID = (0.0, 700.0, 45.0)                  # the middle of the town in view
LAMP_W = envf("LT_LAMP_W", "5000")
HIGH_Z = 820.0                                    # the bottom of the second, higher scud layer
SCUD_RGB = (0.17, 0.15, 0.27)                     # dark: the scud shows as dark shreds against the storm, not pale puffs
WALL = None                                       # clouds.Coarse, once the wall is made
CAM = (0.0, -100.0, float(TW.height(0.0, -100.0)) + 6.5)


# ------------------------------------------------------------------ small tools
def make_mesh(name, verts, loops, starts, smooth=False):
    """a mesh from flat arrays: verts (n, 3), loops (vertex index per corner), starts (first corner of each face)"""
    me = bpy.data.meshes.new(name)
    verts = np.asarray(verts, np.float32)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(len(loops))
    me.loops.foreach_set("vertex_index", np.asarray(loops, np.int32))
    me.polygons.add(len(starts))
    me.polygons.foreach_set("loop_start", np.asarray(starts, np.int32))
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(starts), bool))
    me.update(calc_edges=True)
    me.validate()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


def from_town_mesh(name, m):
    sizes = np.array([len(f) for f in m.f], np.int32)
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    o = make_mesh(name, np.array(m.v, np.float32), np.arange(len(m.v), dtype=np.int32), starts)
    me = o.data
    col = me.attributes.new("col", "FLOAT_COLOR", "FACE")
    col.data.foreach_set("color", np.concatenate([np.array(m.col, np.float32), np.ones((len(m.col), 1), np.float32)], 1).ravel())
    for k, vals in m.extra.items():
        me.attributes.new(k, "FLOAT", "FACE").data.foreach_set("value", np.array(vals, np.float32))
    return o, np.array(m.mat, np.int32)


def keys(idb, path, pairs, index=0, id_type="OBJECT", interpolation="CONSTANT"):
    """keyframes on an ID (Blender 5 slotted actions)"""
    ad = idb.animation_data or idb.animation_data_create()
    if ad.action is None:
        act = bpy.data.actions.new(idb.name + "Act")
        ad.action = act
        ad.action_slot = act.slots.new(id_type=id_type, name=idb.name)
        act.layers.new("L").strips.new(type="KEYFRAME")
    bag = ad.action.layers[0].strips[0].channelbag(ad.action_slot, ensure=True)
    fc = bag.fcurves.new(path, index=index)
    fc.keyframe_points.add(len(pairs))
    fc.keyframe_points.foreach_set("co", [float(a) for p in pairs for a in p])
    for kp in fc.keyframe_points:
        kp.interpolation = interpolation
    fc.update()
    return fc


def flash_keys(frame, values):
    """(frame, value) pairs: 0 until `frame`, then one value per frame, then 0 again"""
    return [(0, 0.0)] + [(frame + i, v) for i, v in enumerate(values)] + [(frame + len(values), 0.0)]


def principled(name, base=(0.5, 0.5, 0.5), rough=0.5, spec=0.5):
    m, nt = B.node_mat(name)
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*base, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    return m, nt, bsdf, S(nt)


def noise(s, vec, scale, detail=3.0, rough=0.55):
    n = s.n("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    s.link(vec, n.inputs["Vector"])
    return n.outputs["Fac"]


def ramp(s, fac, stops):
    r = s.n("ShaderNodeValToRGB")
    el = r.color_ramp.elements
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, col) in zip(el, stops):
        e.position = pos
        e.color = (*col, 1) if len(col) == 3 else col
    s.link(fac, r.inputs["Fac"])
    return r.outputs["Color"]


# ------------------------------------------------------------------ land and water
def grid(name, x0, x1, y0, y1, step, drop=0.0):
    xs = np.arange(x0, x1 + step, step)
    ys = np.arange(y0, y1 + step, step)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Z = TW.height(X, Y) - drop
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    nx, ny = len(xs), len(ys)
    i, j = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="ij")
    a = (i * ny + j).ravel()
    loops = np.stack([a, a + ny, a + ny + 1, a + 1], -1).ravel()
    return make_mesh(name, verts, loops, np.arange(len(a)) * 4, smooth=True)


def land():
    m, nt, bsdf, s = principled("Land", rough=0.5, spec=0.12)   # (little sheen: at a grazing angle it mirrored the sky and looked pale)
    P = s.pos()
    big = noise(s, P, 0.004, 4.0)
    fine = noise(s, P, 0.09, 3.0)
    col = ramp(s, big, [(0.25, (0.004, 0.007, 0.005)), (0.42, (0.008, 0.014, 0.008)), (0.55, (0.013, 0.019, 0.010)),
                        (0.66, (0.018, 0.018, 0.011)), (0.8, (0.007, 0.012, 0.007))])
    mx = s.n("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 0.6
    s.link(col, mx.inputs[6])
    s.link(ramp(s, fine, [(0.3, (0.5, 0.5, 0.5)), (0.7, (1.2, 1.2, 1.2))]), mx.inputs[7])
    s.link(mx.outputs[2], bsdf.inputs["Base Color"])
    s.link(ramp(s, fine, [(0.3, (0.45, 0.45, 0.45)), (0.7, (0.75, 0.75, 0.75))]), bsdf.inputs["Roughness"])   # wet ground
    for o in (grid("Land", -3400, 3400, -200, 1500, 6.0), grid("Hills", -15000, 15000, 1440, 14000, 60.0, drop=1.5)):
        o.data.materials.append(m)


def water():
    m, nt, bsdf, s = principled("Water", base=(0.004, 0.006, 0.010), rough=0.035)
    P = s.pos()

    def ripples(vec):
        st = s.n("ShaderNodeMapping")
        st.inputs["Scale"].default_value = (0.35, 0.9, 1.0)       # stretched along the flow (x)
        s.link(vec, st.inputs["Vector"])
        return noise(s, st.outputs[0], 0.55, 3.0, 0.6)

    h = s.flow(ripples, P, (1.0, 0.15, 0.0), 14.0, 4)             # drifts 14 m per cycle, 4 cycles per loop
    bump = s.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.6
    s.link(h, bump.inputs["Height"])
    s.link(bump.outputs[0], bsdf.inputs["Normal"])
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 150.0, TW.WATER_Z))
    o = bpy.context.object
    o.name = "River"
    o.scale = (6800.0, 1200.0, 1.0)
    o.data.materials.append(m)


# ------------------------------------------------------------------ the town
def window_material():
    m, nt = B.node_mat("Windows")
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputMaterial")
    lit, k, ph, thr = (s.attr(a) for a in ("lit", "k", "phase", "thr"))
    col = nt.nodes.new("ShaderNodeAttribute")
    col.attribute_name = "col"
    wave = s.m("SINE", s.m("MULTIPLY", s.m("ADD", s.m("MULTIPLY", k, s.f), ph), TAU))
    on = s.m("MULTIPLY", s.m("GREATER_THAN", wave, thr), lit)     # k = 0, phase 0.25: always on
    em = s.n("ShaderNodeEmission")
    s.link(col.outputs["Color"], em.inputs["Color"])
    s.link(s.m("MULTIPLY", on, envf("LT_WINDOWS", "9.0")), em.inputs["Strength"])
    glass = s.n("ShaderNodeBsdfPrincipled")
    glass.inputs["Base Color"].default_value = (0.01, 0.012, 0.016, 1)
    glass.inputs["Roughness"].default_value = 0.06
    mix = s.n("ShaderNodeMixShader")
    s.link(s.m("MULTIPLY", on, 20.0, clamp=True), mix.inputs["Fac"])
    s.link(glass.outputs[0], mix.inputs[1])
    s.link(em.outputs[0], mix.inputs[2])
    s.link(mix.outputs[0], out.inputs["Surface"])
    m.cycles.emission_sampling = "NONE"        # thousands of tiny lamps would only add noise; the street lights stand in
    return m


def town():
    data = TW.build_town()
    hm, win, roads = data["houses"], data["windows"], data["roads"]
    # street lamps: a post with a lit head; the nearest ones also carry a real light
    lamps = data["lamps"]
    for (x, y, z, rx, ry) in lamps:
        T = TW._frame(x, y, 0.0)
        TW.box(hm, T, 0.18, 0.18, z - 1.0, z + 6.6, (0.03, 0.03, 0.035))
        dx, dy = rx - x, ry - y
        ln = math.hypot(dx, dy) or 1.0
        Th = TW._frame(x + dx / ln * 0.7, y + dy / ln * 0.7, 0.0)
        a = 0.28
        for zz in (z + 6.55,):
            win.face([Th(-a, -a, zz), Th(a, -a, zz), Th(a, a, zz), Th(-a, a, zz)], (1.0, 0.78, 0.40), 0,
                     lit=4.0, k=0.0, phase=0.25, thr=0.0)
        for i in range(4):
            c = [(-a, -a), (a, -a), (a, a), (-a, a)]
            (x0, y0), (x1, y1) = c[i], c[(i + 1) % 4]
            win.face([Th(x0, y0, z + 6.55), Th(x1, y1, z + 6.55), Th(x1, y1, z + 6.85), Th(x0, y0, z + 6.85)],
                     (1.0, 0.78, 0.40), 0, lit=4.0, k=0.0, phase=0.25, thr=0.0)
    # far lights: farms and villages on the hills behind the town
    rng = np.random.default_rng(31)
    for _ in range(16):
        cx, cy = rng.uniform(-3800, 3800), rng.uniform(1700, 6500)
        for _ in range(int(rng.integers(6, 30))):
            x, y = cx + rng.normal(0, 130), cy + rng.normal(0, 130)
            z = float(TW.height(x, y)) + rng.uniform(2, 6)
            a = 1.2 + (y / 2600.0)
            win.face([(x - a, y, z), (x + a, y, z), (x + a, y, z + 2 * a), (x - a, y, z + 2 * a)],
                     TW.WARM[int(rng.integers(len(TW.WARM)))], 0, lit=float(rng.uniform(0.6, 1.6)), k=0.0, phase=0.25, thr=0.0)

    o, mats = from_town_mesh("Town", hm)
    walls, _, wb, ws = principled("Walls", rough=0.62)
    roofs, _, rb, rs = principled("Roofs", rough=0.25)
    for mat, bsdf, s, r0, r1 in ((walls, wb, ws, 0.5, 0.8), (roofs, rb, rs, 0.22, 0.5)):
        a = s.n("ShaderNodeAttribute")
        a.attribute_name = "col"
        s.link(a.outputs["Color"], bsdf.inputs["Base Color"])
        s.link(ramp(s, noise(s, s.pos(), 0.6, 3.0), [(0.3, (r0,) * 3), (0.7, (r1,) * 3)]), bsdf.inputs["Roughness"])
        o.data.materials.append(mat)
    o.data.polygons.foreach_set("material_index", mats)

    o, _ = from_town_mesh("Windows", win)
    o.data.materials.append(window_material())
    o.visible_shadow = False

    o, _ = from_town_mesh("Roads", roads)
    road, _, bsdf, s = principled("Road", base=(0.018, 0.018, 0.02), rough=0.2)
    puddle = noise(s, s.pos(), 0.25, 3.0, 0.6)
    s.link(ramp(s, puddle, [(0.38, (0.03,) * 3), (0.62, (0.35,) * 3)]), bsdf.inputs["Roughness"])
    o.data.materials.append(road)

    # real lights for the nearest lamps (a shared light: they are all the same)
    lamp = bpy.data.lights.new("StreetLamp", "POINT")
    lamp.energy, lamp.color, lamp.shadow_soft_size = LAMP_W, (1.0, 0.74, 0.38), 0.35
    order = sorted(lamps, key=lambda p: math.hypot(p[0] - CAM[0], p[1] - CAM[1]))
    for i, (x, y, z, rx, ry) in enumerate(order[:int(envf("LT_LAMPS", "260"))]):
        lo = bpy.data.objects.new(f"Lamp{i:03d}", lamp)
        bpy.context.collection.objects.link(lo)
        dx, dy = rx - x, ry - y
        ln = math.hypot(dx, dy) or 1.0
        lo.location = (x + dx / ln * 0.7, y + dy / ln * 0.7, z + 6.2)
    print(f"town: {len(hm.f)} faces, {len(win.f)} windows and lamp heads, {len(lamps)} lamps")
    return data


def trees(data):
    """crowns only: at night that is all that shows. Near the camera each tree is three or four lumpy lobes (a canopy
    with some form); far ones are single balls or cones, very dark, so the woods read as a dark textured mass and
    do not sparkle when a strike lights them."""
    import bmesh
    t_all = np.array(data["trees"], np.float32)                 # x, y, z, r, h, kind
    near = np.hypot(t_all[:, 0] - CAM[0], t_all[:, 1] - CAM[1]) < 900.0
    rng = np.random.default_rng(3)
    t_near = t_all[near]
    lobes = [t_near]
    for _ in range(3):                                           # extra lobes round each near tree
        e = t_near.copy()
        round_ = e[:, 5] < 0.5
        e[:, 0] += rng.normal(0, 0.55, len(e)) * e[:, 3] * round_
        e[:, 1] += rng.normal(0, 0.55, len(e)) * e[:, 3] * round_
        e[:, 2] += rng.uniform(0.0, 0.35, len(e)) * e[:, 4] * round_
        e[:, 3] *= rng.uniform(0.5, 0.8, len(e))
        e[:, 4] *= rng.uniform(0.5, 0.8, len(e))
        lobes.append(e[round_])
    t_near = np.concatenate(lobes)
    for name, t, sub, shade in (("TreesNear", t_near, 2, 1.0), ("TreesFar", t_all[~near], 1, 0.8)):
        m, nt, bsdf, s = principled(name, rough=0.7, spec=0.1)
        s.link(ramp(s, noise(s, s.pos(), 0.05, 2.0), [(0.3, tuple(c * shade for c in (0.005, 0.011, 0.006))),
                                                      (0.7, tuple(c * shade for c in (0.011, 0.020, 0.009)))]),
               bsdf.inputs["Base Color"])
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        tv = np.array([v.co[:] for v in bm.verts], np.float32)
        tf = np.array([[v.index for v in f.verts] for f in bm.faces], np.int32)
        bm.free()
        n, nv = len(t), len(tv)
        v = np.repeat(tv[None], n, 0) * (1 + rng.normal(0, 0.17, (n, nv, 1)).astype(np.float32))
        up = np.clip((v[:, :, 2] + 1) / 2, 0, 1)                 # 0 at the bottom of the crown, 1 at the top
        conifer = t[:, 5:6] > 0.5
        wide = np.where(conifer, 0.75 * np.clip(1.05 - up, 0.02, 2) ** 0.8, 1.0)
        v[:, :, 0] = v[:, :, 0] * t[:, 3:4] * wide + t[:, 0:1]
        v[:, :, 1] = v[:, :, 1] * t[:, 3:4] * wide + t[:, 1:2]
        v[:, :, 2] = t[:, 2:3] - 0.3 + up * t[:, 4:5] * np.where(conifer, 1.35, 1.0)
        loops = (tf[None] + (np.arange(n) * nv)[:, None, None]).ravel()
        o = make_mesh(name, v.reshape(-1, 3), loops, np.arange(n * len(tf)) * 3, smooth=True)
        o.data.materials.append(m)
    print(f"trees: {len(t_all)} ({int(near.sum())} near)")


# ------------------------------------------------------------------ clouds
def cloud_material(name, density, glow=0.0, colour=(0.90, 0.84, 1.0)):
    m, nt = B.node_mat(name)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*colour, 1)
    vol.inputs["Anisotropy"].default_value = envf("LT_ANISO", "0.35")
    vol.inputs["Density Attribute"].default_value = "density"
    vol.inputs["Density"].default_value = density
    vol.inputs["Emission Strength"].default_value = glow
    vol.inputs["Emission Color"].default_value = (0.32, 0.18, 0.6, 1)
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return m


def volume(name, path, mat, location):
    vol = bpy.data.volumes.new(name)
    vol.filepath = path
    vol.materials.append(mat)
    o = bpy.data.objects.new(name, vol)
    bpy.context.collection.objects.link(o)
    o.location = location
    return o


def clouds():
    if "wall" in PARTS:
        path = os.path.join(WORK, f"wall_{VOX:g}m_v9.vdb")       # bump the name when the field changes
        if not (os.path.exists(path) and os.path.exists(CL.coarse_path(path))):
            CL.make_wall(path, VOX)
        global WALL
        WALL = CL.Coarse(path, VOX)
        volume("StormWall", path, cloud_material("StormWall", DENSITY, envf("LT_GLOW", "0.0")), (CL.WX0, CL.WY0, 0.0))
    if "scud" in PARTS:
        path = os.path.join(WORK, f"scud_{SCUD_VOX:g}m_v8.vdb")
        if not os.path.exists(path):
            CL.make_scud(path, SCUD_VOX)
        o = volume("Scud", path, cloud_material("Scud", DENSITY * envf("LT_SCUD", "2.0"), colour=SCUD_RGB), (CL.SCUD_X0, CL.SCUD_Y0, CL.SCUD_Z0))
        # no shadows from the scud: as it moves, the noise in everything lit through its box changed from frame to
        # frame (the town's lights twinkled, and frame N was not quite frame 0)
        o.visible_shadow = o.visible_glossy = o.visible_diffuse = False      # (nor in reflections or bounced light)
        fc = keys(o, "location", [(0, CL.SCUD_Y0), (N, CL.SCUD_Y0 - CL.SCUD_TILE)], index=1, interpolation="LINEAR")
        fc.extrapolation = "LINEAR"
        if os.environ.get("LT_HIGH", "1") != "0":
            # a second drifting layer, higher: the same field mirrored, in front of the towers' lower flanks (beyond
            # the leading edge it is inside the storm wall, where its far end is hidden)
            o = volume("ScudHigh", path, cloud_material("ScudHigh", DENSITY * 1.4, colour=(0.34, 0.30, 0.50)),
                       (-CL.SCUD_X0, CL.SCUD_Y0, HIGH_Z))
            o.scale = (-1.0, 1.0, 1.0)
            o.visible_shadow = o.visible_glossy = o.visible_diffuse = False
            fc = keys(o, "location", [(0, CL.SCUD_Y0), (N, CL.SCUD_Y0 - CL.SCUD_TILE)], index=1, interpolation="LINEAR")
            fc.extrapolation = "LINEAR"


# ------------------------------------------------------------------ lightning
def bolt_material():
    m, nt = B.node_mat("Bolt")
    nt.nodes.clear()
    s = S(nt)
    out = s.n("ShaderNodeOutputMaterial")
    info = s.n("ShaderNodeObjectInfo")
    em = s.n("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.86, 0.76, 1.0, 1)      # white-violet
    sep = s.n("ShaderNodeSeparateColor")
    s.link(info.outputs["Color"], sep.inputs[0])
    s.link(s.m("MULTIPLY", sep.outputs[0], envf("LT_BOLT", "70.0")), em.inputs["Strength"])
    s.link(em.outputs[0], out.inputs["Surface"])
    m.cycles.emission_sampling = "NONE"                          # the point lights along the channel do the lighting
    return m


def curve_object(name, lines, mat):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 1
    cu.use_fill_caps = True
    for pts, radii in lines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        sp.points.foreach_set("co", np.concatenate([pts, np.ones((len(pts), 1))], 1).ravel())
        sp.points.foreach_set("radius", np.asarray(radii, float))
    cu.materials.append(mat)
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    o.visible_diffuse = o.visible_volume_scatter = o.visible_shadow = False
    o.visible_transmission = False
    return o


def point_light(name, pos, colour, size):
    d = bpy.data.lights.new(name, "POINT")
    d.color, d.shadow_soft_size, d.energy = colour, size, 0.0
    o = bpy.data.objects.new(name, d)
    bpy.context.collection.objects.link(o)
    o.location = pos
    return d


def town_set(wet=True):
    """the collection of everything the 'flash on the town' lights reach. The key lights leave out the river and the
    roads (wet=False): both are near-mirrors, and the mirror image of a light that strong is a blazing white ball on
    the water and on the bridge deck. They still show the flash: they reflect the bolt, the lit clouds and the lit
    houses, and the soft fill light reaches them."""
    name = "TownLit" if wet else "TownLitDry"
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        for o in bpy.data.objects:
            if o.name in ("Town", "TreesNear", "Windows") or (wet and o.name in ("River", "Roads")):   # (not the land or the woods: they went pale)
                coll.objects.link(o)
    return coll


def air_set():
    """the collection of what a light under the cloud base beside a distant strike reaches: the clouds and the rain"""
    coll = bpy.data.collections.get("AirLit")
    if coll is None:
        coll = bpy.data.collections.new("AirLit")
        for o in bpy.data.objects:
            if o.name in ("StormWall", "Scud", "ScudHigh"):
                coll.objects.link(o)
    return coll


def sheet_spots(i, pos, count=6):
    """where the lights of one sheet-lightning glow go: a loose cluster near (x, leading edge + back, z), inside the
    cloud, in view, and each with enough cloud between it and the camera (optical depth about 4 to 6) that it shows as a
    broad glow, not as a bright ball"""
    x, back, z = pos
    nominal = (x, float(CL.y_edge(x)) + back, z)
    if WALL is None:
        return [nominal]
    rng = np.random.default_rng(900 + i)

    def ok(p):
        dist = math.hypot(p[0] - CAM[0], p[1] - CAM[1])
        return (WALL.at(p) > 0.3 and (p[2] - CAM[2]) / dist < 0.47 and abs(math.atan2(p[0], p[1] - CAM[1])) < 0.56)

    best, best_err = None, 1e9
    for _ in range(400):
        px = x + rng.uniform(-700, 700)
        p = (px, float(CL.y_edge(px)) + rng.uniform(100, 2600), rng.uniform(900, 2300))
        if ok(p):
            err = abs(WALL.depth(CAM, p, DENSITY) - 4.5)
            if err < best_err:
                best, best_err = p, err
    if best is None:
        return [nominal]
    spots = [best]
    for _ in range(400):
        if len(spots) >= count:
            break
        p = tuple(np.array(best) + rng.uniform(-1, 1, 3) * (800.0, 500.0, 350.0))
        if ok(p) and 3.8 < WALL.depth(CAM, p, DENSITY) < 6.5 and all(math.dist(p, q) > 180.0 for q in spots):
            spots.append(p)
    print(f"sheet {i}: {len(spots)} lights round {tuple(round(v) for v in best)}")
    return spots


def lightning():
    BO.timetable(N)
    mat = bolt_material()
    colour = (0.70, 0.56, 1.0)                                  # violet
    floor = lambda x, y: float(TW.height(x, y))                 # noqa: E731
    for i, e in enumerate(BO.EVENTS):
        f0 = e["frame"]
        big = bool(e.get("big"))
        if e["kind"] == "cc":                                    # out of the cloud, along under the base, back in
            top = np.array((*e["top"], CL.BASE + 280.0), float)
            end = np.array((*e["end"], CL.BASE + 280.0), float)
            dist = math.hypot(end[0] - CAM[0], end[1] - CAM[1]) / 1000.0
            radius = 0.5 + 1.0 * dist
            (main, radii), forks = BO.bolt(40 + i, top, end, radius, e["forks"], crawler=True, dip=CL.BASE - 120.0)
        else:
            top = np.array(CL.anchor(e["top"][0], e["top"][1], e["top"][2] - 350.0, e["top"][2] + 350.0), float)
            end = np.array((*e["end"], floor(*e["end"])), float)
            dist = math.hypot(end[0] - CAM[0], end[1] - CAM[1]) / 1000.0
            radius = (0.5 + 1.0 * dist) * (1.5 if big else 1.0)
            (main, radii), forks = BO.bolt(40 + i, top, end, radius, e["forks"], floor=floor, fine=1 if big else 0)
        vals, first = BO.strokes(1000 + i, e["strokes"])
        shine = BO.channel(vals)                                 # the visible channel fades faster than its light
        for name, lines, lit in ((f"Bolt{i}", [(main, radii)], [v * (1.6 if big else 1.0) for v in shine]),
                                 (f"Forks{i}", forks, [v * f for v, f in zip(shine, first)])):
            o = curve_object(name, lines, mat)
            for c in range(3):
                keys(o, "color", flash_keys(f0, lit), index=c)
            shown = [k for k, v in enumerate(lit) if v > 0.0]
            keys(o, "hide_render", [(0, 1.0), (f0, 0.0), (f0 + (shown[-1] + 1 if shown else 0), 1.0)])
        # lights along the channel: inside the cloud (it glows from within) and below it (the town and the base)
        seg = np.linalg.norm(np.diff(main, axis=0), axis=1)
        along = np.concatenate([[0], np.cumsum(seg)]) / seg.sum()
        at = lambda u: main[min(int(np.searchsorted(along, u)), len(main) - 1)].copy()   # noqa: E731
        if e["kind"] == "cg":
            spots = [(u, 0.42 if u < 0.5 else 0.12) for u in np.linspace(0.08, 0.80, 8)]
        else:
            spots = [(u, 0.4) for u in np.linspace(0.08, 0.92, 6)]
        where = []
        for u, w in spots:
            p = at(u)
            p[2] = max(p[2], floor(p[0], p[1]) + (650.0 if e["kind"] == "cg" else 0.0))
            p[1] += 150.0 if (u < 0.5 and e["kind"] == "cg") else -25.0   # in the cloud: behind the channel, deeper in (a glow, not a ball); below: just in front
            where.append((p, w))
        if e["kind"] == "cg":                                    # and one higher up, deep in the tower above the channel
            where += [(top + (0.0, 150.0, 350.0), 0.35)]
        for j, (p, w) in enumerate(where):
            d = point_light(f"Strike{i}_{j}", p, colour, 35.0)
            keys(d, "energy", flash_keys(f0, [FLASH * e["power"] * w * v for v in vals]), id_type="LIGHT")
        if e["kind"] == "cg" and not big:
            # the far and middle-distance ground strikes: the lights above are all up inside the cloud, where the
            # camera cannot see them, so the sky did not answer the strike at all. This one hangs beside the channel
            # in the clear air under the base and lights the rain, the underside of the base and the scud round the
            # bolt; the land is left out (it is 150 to 300 m from it and would burn white).
            p = at(0.72)
            p[2] = max(p[2], floor(p[0], p[1]) + 220.0)
            p[1] -= 60.0
            d = point_light(f"StrikeLow{i}", p, colour, 35.0)
            bpy.data.objects[f"StrikeLow{i}"].light_linking.receiver_collection = air_set()
            keys(d, "energy", flash_keys(f0, [FLASH * LOW * e["power"] * v for v in vals]), id_type="LIGHT")
        # The flash on the town. The channel's own lights are kilometres from the town and would have to burn the
        # hills white to reach it, so the town has lights of its own that reach only the town, the river and the
        # riverside trees (light linking). Until 30 Dec 2026 this was one soft parallel light, steeply down, the same
        # on every roof: with no direction, no shadows and no fall-off the town did not look lit by the bolt, it
        # looked as if the picture's brightness had been turned up for a frame. Now:
        #   * the KEY: point lights ON the channel below the cloud (two for a ground strike, three along a crawler).
        #     The light really comes from the bolt: roofs and walls facing it catch it, the others stay dark, houses
        #     and chimneys throw sharp shadows away from it, the near side of the town is brighter than the far side,
        #     and the hills shadow the town from a strike that lands behind them. Blue-white, against warm windows.
        #     (They reach the houses and the riverside trees, not the river or the roads: see town_set.)
        #   * the FILL: the old parallel light at a fraction of its strength, wide and soft, from steeply above on
        #     the strike's side: the cloud base lit by the strike. It keeps the shadow sides from going black and
        #     puts a sheen on the river and the wet roads.
        # TOWN_FLASH is the key's strength at the middle of the town (as a sun's, W/m2) for a full-power stroke
        # within 2 km of it; `far` takes it down with the square of the strike's distance beyond that.
        # Every light of a strike uses the same values per frame (bolts.strokes), so the sky and the town brighten
        # and fade together.
        from mathutils import Vector
        mid = main[len(main) // 2]
        dist = math.hypot(mid[0] - TOWN_MID[0], mid[1] - TOWN_MID[1])
        far = min(1.0, (2000.0 / dist) ** 2)
        us = (0.45, 0.72) if e["kind"] == "cg" else (0.2, 0.5, 0.8)
        for j, u in enumerate(us):
            p = at(u)
            p[2] = max(p[2], floor(p[0], p[1]) + 150.0)
            d = point_light(f"TownKey{i}_{j}", p, KEY_RGB, KEY_SIZE)
            bpy.data.objects[f"TownKey{i}_{j}"].light_linking.receiver_collection = town_set(wet=False)
            watts = TOWN_FLASH * e["power"] * far * 4 * math.pi ** 2 * math.dist(p, TOWN_MID) ** 2 / len(us)
            keys(d, "energy", flash_keys(f0, [watts * v for v in vals]), id_type="LIGHT")
        d = bpy.data.lights.new(f"TownFill{i}", "SUN")
        d.color, d.angle, d.energy = KEY_RGB, math.radians(40.0), 0.0
        o = bpy.data.objects.new(f"TownFill{i}", d)
        bpy.context.collection.objects.link(o)
        to_light = Vector((mid[0] * 0.75, 1300.0, 1500.0)).normalized()
        o.rotation_euler = to_light.to_track_quat("Z", "Y").to_euler()
        o.light_linking.receiver_collection = town_set()
        keys(d, "energy", flash_keys(f0, [TOWN_FLASH * TOWN_FILL * e["power"] * far * v for v in vals]), id_type="LIGHT")
    for i, e in enumerate(BO.SHEETS):
        spots = sheet_spots(i, e["pos"])
        for j, p in enumerate(spots):
            d = point_light(f"Sheet{i}_{j}", p, (0.74, 0.44, 1.0), 120.0)   # magenta-violet
            keys(d, "energy", flash_keys(e["frame"], [SHEET * e["power"] * v * 2.0 / len(spots) for v in e["flicker"]]),
                 id_type="LIGHT")


# ------------------------------------------------------------------ sky, standing light, compositor
def world():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    s = S(nt)
    co = s.n("ShaderNodeTexCoord")
    z = s.sep(co.outputs["Generated"])[2]
    col = ramp(s, z, [(0.0, (0.016, 0.010, 0.034)), (0.12, (0.012, 0.008, 0.030)), (0.5, (0.006, 0.004, 0.019)),
                      (1.0, (0.003, 0.002, 0.012))])
    bg = s.n("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = envf("LT_SKY", "12.0")
    s.link(col, bg.inputs["Color"])
    s.link(bg.outputs[0], s.n("ShaderNodeOutputWorld").inputs["Surface"])
    # the storm's own faint glow: a dim cold light from behind and to the left that rims the towers
    from mathutils import Vector
    sun = bpy.data.lights.new("StormGlow", "SUN")
    sun.energy, sun.color, sun.angle = envf("LT_RIM", "0.5"), (0.42, 0.34, 1.0), math.radians(8)
    o = bpy.data.objects.new("StormGlow", sun)
    bpy.context.collection.objects.link(o)
    el, az = math.radians(42.0), math.radians(215.0)      # (from the front left: it is the picture's fill light)
    o.rotation_euler = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()
    # the town's glow on the cloud base and the scud
    glow = bpy.data.lights.new("TownGlow", "AREA")
    glow.shape, glow.size = "DISK", 2600.0
    glow.energy, glow.color = envf("LT_TOWNGLOW", "1.2e7"), (0.95, 0.50, 0.72)       # warm magenta: light pollution
    o = bpy.data.objects.new("TownGlow", glow)
    bpy.context.collection.objects.link(o)
    o.location = (0.0, 1500.0, 140.0)
    o.rotation_euler = (math.pi, 0.0, 0.0)                       # facing up
    o.visible_camera = False
    # the same glow further back, under the cloud base beyond the hills: a wide dim disk just above the hill tops,
    # facing up. It shows the underside of the base and the rain shafts hanging from it in the quiet frames.
    back = bpy.data.lights.new("BaseGlow", "AREA")
    back.shape, back.size = "DISK", 5600.0
    back.energy, back.color = envf("LT_BASEGLOW", "2.2e7"), (0.80, 0.42, 0.85)
    o = bpy.data.objects.new("BaseGlow", back)
    bpy.context.collection.objects.link(o)
    o.location = (0.0, 3900.0, 425.0)
    o.rotation_euler = (math.pi, 0.0, 0.0)
    o.visible_camera = False
    # a low, weak violet light from the viewer's side: it reaches in under the cloud base, where the fill light from
    # above cannot, and shows the rain shafts, the hanging cloud and the rain core between the hills and the base
    low = bpy.data.lights.new("UnderGlow", "SUN")
    low.energy, low.color, low.angle = envf("LT_UNDER", "0.6"), (0.55, 0.32, 0.95), math.radians(25)
    o = bpy.data.objects.new("UnderGlow", low)
    bpy.context.collection.objects.link(o)
    el, az = math.radians(5.0), math.radians(262.0)
    o.rotation_euler = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))).to_track_quat("Z", "Y").to_euler()


def compositor():
    sc = bpy.context.scene
    ng = bpy.data.node_groups.new("LightningComp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 1.5
    gl.inputs["Strength"].default_value = envf("LT_BLOOM", "0.15")
    gl.inputs["Size"].default_value = 0.5
    halo = ng.nodes.new("CompositorNodeGlare")                  # a wide soft halo round the lightning channels only
    halo.inputs["Type"].default_value = "Bloom"
    halo.inputs["Quality"].default_value = "High"
    halo.inputs["Threshold"].default_value = 25.0
    halo.inputs["Strength"].default_value = envf("LT_HALO", "0.5")
    halo.inputs["Size"].default_value = 0.85
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs[0], halo.inputs["Image"])
    ng.links.new(halo.outputs[0], out.inputs[0])
    sc.compositing_node_group = ng
    sc.render.use_compositing = True


def build(res):
    B.clear()
    B.camera(CAM, (envf("LT_PITCH", "98.0"), 0, 0), lens=envf("LT_LENS", "24"), clip_end=40000)
    B.render_settings(res, engine="CYCLES", samples=int(envf("LT_SAMPLES", "20")), exposure=envf("LT_EXPOSURE", "0.0"),
                      look="AgX - Medium High Contrast", motion_blur=False)
    c = bpy.context.scene.cycles
    c.volume_bounces = int(envf("LT_VBOUNCES", "2"))
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = 6, 2, 3, 2
    c.sample_clamp_indirect = 8.0
    c.adaptive_threshold = envf("LT_NOISE", "0.02")
    for attr, val in (("volume_step_rate", envf("LT_VSTEP", "1.0")), ("volume_max_steps", 512)):
        if hasattr(c, attr):
            setattr(c, attr, val)
    world()
    compositor()
    land()
    water()
    if "town" in PARTS:
        data = town()
        if "trees" in PARTS:
            trees(data)
    clouds()
    if "bolts" in PARTS:
        lightning()


if __name__ == "__main__":
    B.main(build)
