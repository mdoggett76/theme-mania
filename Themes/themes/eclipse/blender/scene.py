"""Eclipse backdrop in Blender: a total solar eclipse over a city, seen with a long lens across a wide river.

    python engine/blender/run.py eclipse build [--res 1280x720]     build + save the scene
    python engine/blender/run.py eclipse still 570 out.png          one frame;  ... check / preview

The picture: a modern skyline (towers with setbacks, crowns, spires and antennas, lower blocks, far hills) across the
lower third, a suspension bridge in front of it, and the river in the foreground mirroring the sky. The Sun sits large
in the upper middle. Once per loop the Moon crosses it: a shrinking crescent, Baily's beads and the diamond ring, then
about 13 s of totality with the corona (rays shaped like the Sun's magnetic field, a pink chromosphere rim and small
prominences), a deep blue-black sky with an orange glow all along the horizon, a few planets and stars, and the city
in silhouette with its street lights and windows switching on. Then the second diamond ring and daylight returns.

How it is made
  * Sun, Moon, corona and glare are one additive (emission + transparent) plane far behind the city. The Moon is never
    drawn: it only hides the Sun's disc and corona, exactly as in the real sky, where the daylight in front of the
    Moon makes it invisible until it bites the Sun.
  * The sky is the world shader (three-colour gradient, glow round the Sun, thin cloud streaks, stars and planets).
  * City, bridge and hills are plain meshes; windows are drawn by the shader (a grid on each wall, each window with
    its own switch-on point); distance haze is mixed in by the shader, so there is no volume to render.
  * A Sun lamp gives the direct light and the glitter on the water; a second, broad lamp from the right (sunlit haze)
    gives the buildings a lit side and a shaded side in daylight. The water is a glossy plane with looping ripples;
    the corona's path of light and a few lamp reflections are drawn on it (corona_reflection, streaks) instead of
    traced, which keeps them free of noise.

Seamless loop (N frames): ecl_timeline.py works out every animated number for each frame from the Moon's position and
they are stored as keyframes in one node group (EclipseCtl) used by every shader. With the Moon clear of the Sun the
numbers are constant, so frame N (Moon gone off one side) equals frame 0 (Moon not yet arrived on the other). Water,
clouds, star twinkle, the beacons and the corona's shimmer run on whole cycles per loop.
The exposure change a camera would make is built into those numbers (daylight fades while corona and lights come up).

Render: Cycles, 80 samples, OptiX denoiser, no motion blur, a light bloom in the compositor.
Test switches (environment):  EC_SAMPLES=80  EC_BLOOM=1  EC_TEX=2048
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import bltools as B  # noqa: E402
import ecl_corona  # noqa: E402
import ecl_timeline as TL  # noqa: E402
from gnkit import S  # noqa: E402

N = B.N
TAU = 2 * math.pi
WORK = os.path.join(LIB, "build", "eclipse", "blender")

CAM = (0.0, 0.0, 70.0)
LENS, SHIFT_Y = 72.0, 0.163                       # level camera, lens shifted up: verticals stay vertical
SUN_AZ, SUN_EL = math.radians(2.0), math.radians(8.0)
SUN_R = math.radians(0.90)                        # shown larger than life (long-lens look)
SUN_DIR = Vector((math.sin(SUN_AZ) * math.cos(SUN_EL), math.cos(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL)))
PLANE_DIST, PLANE_HALF = 30000.0, 9.0             # the Sun plane: distance (m) and half-size (solar radii)
HAZE_START, HAZE_LEN = 3200.0, 5200.0             # haze begins beyond the bridge and thickens over this distance (m)
SCALARS = ("mx", "my", "gx", "gy", "glare", "corona", "aureole", "stars", "street", "windows", "V", "dia")
COLOURS = ("H", "M", "T", "cloud", "haze")


# ------------------------------------------------------------------ the keyed controls
def make_ctl():
    """one node group holding every animated number as a keyframed Value/RGB node; returns (group, controls)"""
    os.makedirs(WORK, exist_ok=True)
    c = TL.controls(N, WORK)
    g = bpy.data.node_groups.new("EclipseCtl", "ShaderNodeTree")
    out = g.nodes.new("NodeGroupOutput")
    chans = []
    for name in SCALARS:
        g.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketFloat")
        nd = g.nodes.new("ShaderNodeValue")
        nd.name = name
        g.links.new(nd.outputs[0], out.inputs[name])
        chans.append((f'nodes["{name}"].outputs[0].default_value', 0, c[name]))
    for name in COLOURS:
        g.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketColor")
        nd = g.nodes.new("ShaderNodeRGB")
        nd.name = name
        g.links.new(nd.outputs[0], out.inputs[name])
        for i in range(3):
            chans.append((f'nodes["{name}"].outputs[0].default_value', i, c[name][:, i]))
    keyframes(g, "NODETREE", chans)
    return g, c


def keyframes(idblock, id_type, chans):
    """store arrays (one value per frame 0..N) as linear keyframes on a datablock"""
    ad = idblock.animation_data_create()
    act = bpy.data.actions.new(idblock.name + "Keys")
    ad.action = act
    slot = act.slots.new(id_type=id_type, name=idblock.name)
    ad.action_slot = slot
    bag = act.layers.new("Keys").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    frames = np.arange(N + 1, dtype=np.float64)
    for path, idx, vals in chans:
        fc = bag.fcurves.new(path, index=idx)
        fc.keyframe_points.add(N + 1)
        fc.keyframe_points.foreach_set("co", np.stack([frames, np.asarray(vals, np.float64)], 1).ravel())
        fc.keyframe_points.foreach_set("interpolation", [lin] * (N + 1))
        fc.update()


def ctl_node(nt, ctl):
    nd = nt.nodes.new("ShaderNodeGroup")
    nd.node_tree = ctl
    return nd.outputs


def sstep(s, x, a, b):
    """smoothstep(a, b, x) as a Map Range node (a < b)"""
    nd = s.n("ShaderNodeMapRange")
    nd.interpolation_type = "SMOOTHSTEP"
    for i, v in ((0, x), (1, a), (2, b)):
        if isinstance(v, bpy.types.NodeSocket):
            s.link(v, nd.inputs[i])
        else:
            nd.inputs[i].default_value = v
    return nd.outputs[0]


def col(s, v, rgb):
    """a colour (as a vector socket) scaled by a value socket"""
    return s.v("SCALE", (rgb[0], rgb[1], rgb[2]), scale=v)


def lerp3(s, a, b, t):
    """a + (b - a) * t for colours/vectors"""
    return s.v("ADD", a, s.v("SCALE", s.v("SUBTRACT", b, a), scale=t))


def loop_noise(s, vec, scale, detail, cycles=1, radius=1.0, rough=0.55):
    """4D noise whose 4th coordinate and one offset go round a circle: it evolves and returns exactly"""
    th = s.m("MULTIPLY", s.f, TAU * cycles)
    n = s.n("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    s.link(s.v("ADD", vec, s.xyz(0.0, 0.0, s.m("MULTIPLY", s.m("COSINE", th), radius))), n.inputs["Vector"])
    s.link(s.m("MULTIPLY", s.m("SINE", th), radius), n.inputs["W"])
    return n.outputs["Fac"]


# ------------------------------------------------------------------ sky
PLANETS = [(-7.6, 9.6, 1.0, (1.0, 0.97, 0.9)), (9.2, 5.9, 0.35, (1.0, 0.9, 0.75)), (-11.0, 4.9, 0.18, (1.0, 0.8, 0.7))]


def sky(ctl):
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    s = S(nt)
    c = ctl_node(nt, ctl)
    d = s.n("ShaderNodeTexCoord").outputs["Generated"]
    dx, dy, dz = s.sep(d)
    el = s.m("MAXIMUM", dz, 0.0)
    # three-colour gradient: horizon glow, middle, top of frame
    g = lerp3(s, c["T"], c["M"], s.m("EXPONENT", s.m("MULTIPLY", el, -1 / 0.087)))
    g = s.v("ADD", g, s.v("SCALE", s.v("SUBTRACT", c["H"], c["M"]), scale=s.m("EXPONENT", s.m("MULTIPLY", el, -1 / 0.030))))
    # glow round the Sun (daylight only)
    ang = s.m("ARCCOSINE", s.v("DOT_PRODUCT", d, tuple(SUN_DIR)))
    au = s.m("ADD", s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", ang, -1 / 0.085)), 0.6),
             s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", ang, -1 / 0.30)), 0.22))
    g = s.v("ADD", g, col(s, s.m("MULTIPLY", au, c["aureole"]), (1.0, 0.66, 0.28)))
    # thin cloud streaks low in the sky, clear round the Sun
    az = s.m("ARCTAN2", dx, dy)
    n1 = loop_noise(s, s.xyz(s.m("MULTIPLY", az, 5.0), s.m("MULTIPLY", dz, 95.0), 0.0), 1.0, 5.0, radius=0.22)
    n2 = loop_noise(s, s.xyz(s.m("MULTIPLY", az, 2.2), s.m("MULTIPLY", dz, 30.0), 7.0), 1.0, 2.0, radius=0.15)
    dens = sstep(s, s.m("ADD", s.m("MULTIPLY", n1, 0.7), s.m("MULTIPLY", n2, 0.45)), 0.56, 0.78)
    band = s.m("MULTIPLY", sstep(s, dz, 0.012, 0.04), s.m("SUBTRACT", 1.0, sstep(s, dz, 0.07, 0.15)))
    clear = s.m("SUBTRACT", 1.0, s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", ang, -1 / 0.07)), 0.9))
    dens = s.m("MULTIPLY", s.m("MULTIPLY", dens, band), s.m("MULTIPLY", clear, 0.62))
    cloud = s.v("ADD", c["cloud"], col(s, s.m("MULTIPLY", au, c["aureole"]), (0.8, 0.6, 0.3)))
    g = lerp3(s, g, cloud, dens)
    # stars (sparse Voronoi points) and three planets
    v = s.n("ShaderNodeTexVoronoi")
    v.feature = "F1"
    v.inputs["Scale"].default_value = 70.0
    v.inputs["Randomness"].default_value = 1.0
    s.link(d, v.inputs["Vector"])
    rnd = s.sep(v.outputs["Color"])
    pt = s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", v.outputs["Distance"], v.outputs["Distance"]), -1.0 / (0.016 ** 2)))
    tw = s.m("ADD", 0.8, s.m("MULTIPLY", s.m("SINE", s.m("ADD", s.m("MULTIPLY", s.f, TAU * 23.0), s.m("MULTIPLY", rnd[1], TAU))), 0.2))
    st = s.m("MULTIPLY", s.m("MULTIPLY", pt, s.m("POWER", rnd[0], 9.0)), s.m("MULTIPLY", tw, 9.0))
    stars = col(s, st, (0.9, 0.93, 1.0))
    for azd, eld, mag, rgb in PLANETS:
        a, e = math.radians(azd) + SUN_AZ, math.radians(eld)
        p = (math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))
        dist = s.v("DISTANCE", d, p)
        stars = s.v("ADD", stars, col(s, s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", dist, dist), -1.0 / (0.00042 ** 2))), 60.0 * mag), rgb))
    stars = s.v("SCALE", stars, scale=s.m("MULTIPLY", c["stars"], s.m("SUBTRACT", 1.0, s.m("MULTIPLY", dens, 1.5, clamp=True))))
    stars = s.v("SCALE", stars, scale=sstep(s, dz, 0.03, 0.09))
    bg = s.n("ShaderNodeBackground", Strength=1.0)
    s.link(s.v("ADD", g, stars), bg.inputs["Color"])
    s.link(bg.outputs[0], s.n("ShaderNodeOutputWorld").inputs["Surface"])


# ------------------------------------------------------------------ Sun, Moon, corona, glare
def corona_image():
    size = int(os.environ.get("EC_TEX", "2048"))
    path = os.path.join(WORK, "corona.exr")
    arr = ecl_corona.corona_maps(size)
    img = bpy.data.images.new("EclipseCorona", size, size, alpha=False, float_buffer=True)
    img.pixels.foreach_set(arr.ravel())
    img.filepath_raw = path
    img.file_format = "OPEN_EXR"
    img.save()
    img.colorspace_settings.name = "Non-Color"
    return img


def sun_plane(ctl):
    rs = PLANE_DIST * math.tan(SUN_R)                                 # one solar radius on the plane, in metres
    h = PLANE_HALF * rs
    me = bpy.data.meshes.new("SunPlane")
    me.from_pydata([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new("SunPlane", me)
    bpy.context.collection.objects.link(o)
    zl = -SUN_DIR
    xl = Vector((0, 0, 1)).cross(zl).normalized()
    yl = zl.cross(xl)
    m = Matrix((xl, yl, zl)).transposed().to_4x4()
    m.translation = Vector(CAM) + SUN_DIR * PLANE_DIST
    o.matrix_world = m
    o.visible_shadow = False
    o.visible_diffuse = False

    mat, nt = B.node_mat("SunCorona")
    nt.nodes.clear()
    s = S(nt)
    c = ctl_node(nt, ctl)
    q = s.v("SCALE", s.n("ShaderNodeTexCoord").outputs["Object"], scale=1.0 / rs)        # position in solar radii
    qx, qy, _ = s.sep(q)
    r = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", qx, qx), s.m("MULTIPLY", qy, qy)))
    # the Moon: a disc with a slightly rough limb (valleys make Baily's beads); 0 where it covers
    ddx, ddy = s.m("SUBTRACT", qx, c["mx"]), s.m("SUBTRACT", qy, c["my"])
    dm = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", ddx, ddx), s.m("MULTIPLY", ddy, ddy)))
    phi = s.m("ARCTAN2", ddy, ddx)
    rm = TL.RM
    for k, ph, a in TL.BUMPS:
        rm = s.m("ADD", rm, s.m("MULTIPLY", s.m("SINE", s.m("ADD", s.m("MULTIPLY", phi, float(k)), ph)), a))
    e = 0.005
    open_ = sstep(s, s.m("SUBTRACT", dm, rm), -e, e)
    # Sun's disc (camera only: the lamp lights the scene), limb darkened
    mu = s.m("SQRT", s.m("SUBTRACT", 1.0, s.m("MINIMUM", s.m("MULTIPLY", r, r), 1.0)))
    disc = s.m("MULTIPLY", s.m("SUBTRACT", 1.0, sstep(s, r, 1.0 - e, 1.0 + e)), s.m("ADD", 0.5, s.m("MULTIPLY", mu, 0.5)))
    disc = s.m("MULTIPLY", s.m("MULTIPLY", disc, open_), s.n("ShaderNodeLightPath").outputs["Is Camera Ray"])
    total = col(s, s.m("MULTIPLY", disc, s.m("ADD", 45.0, s.m("MULTIPLY", c["corona"], 250.0))), (1.0, 0.93, 0.80))   # beads flare
    # corona and prominences from the picture
    tex = s.n("ShaderNodeTexImage")
    tex.image = corona_image()
    tex.extension = "CLIP"
    tex.interpolation = "Cubic"
    k = 0.5 / ecl_corona.EXT
    s.link(s.xyz(s.m("ADD", s.m("MULTIPLY", qx, k), 0.5), s.m("ADD", s.m("MULTIPLY", qy, k), 0.5), 0.0), tex.inputs["Vector"])
    ca, cb, pr = s.sep(tex.outputs["Color"])
    shim = s.m("ADD", 0.2, s.m("MULTIPLY", s.m("SINE", s.m("MULTIPLY", s.f, TAU * 3.0)), 0.2))
    cor = s.m("ADD", s.m("MULTIPLY", ca, s.m("SUBTRACT", 1.0, shim)), s.m("MULTIPLY", cb, shim))
    vis = s.m("MULTIPLY", c["corona"], open_)
    fade = s.m("SUBTRACT", 1.0, sstep(s, r, ecl_corona.EXT * 0.5, ecl_corona.EXT * 0.98))
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", s.m("MULTIPLY", cor, vis), s.m("MULTIPLY", fade, 1.5)), (1.0, 0.92, 0.78)))
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", s.m("MULTIPLY", pr, vis), 18.0), (1.0, 0.14, 0.24)))
    # glare of whatever part of the Sun is uncovered, centred on it
    gx, gy = s.m("SUBTRACT", qx, c["gx"]), s.m("SUBTRACT", qy, c["gy"])
    rg2 = s.m("ADD", s.m("MULTIPLY", gx, gx), s.m("MULTIPLY", gy, gy))
    rg = s.m("SQRT", rg2)
    core = s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", rg2, -1 / 0.40 ** 2)), 30.0)
    halo = s.m("MULTIPLY", s.m("POWER", s.m("ADD", 1.0, s.m("MULTIPLY", rg2, 1 / 0.70 ** 2)), -1.5), 3.4)
    wide = s.m("MULTIPLY", s.m("EXPONENT", s.m("MULTIPLY", rg, -1 / 2.4)), 0.75)
    edge = s.m("SUBTRACT", 1.0, sstep(s, r, PLANE_HALF * 0.3, PLANE_HALF * 0.97))
    gl = s.m("MULTIPLY", c["glare"], edge)
    gd = s.m("MULTIPLY", s.m("ADD", c["glare"], c["dia"]), edge)                 # the diamond ring has no wide veil
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", core, s.m("MULTIPLY", c["dia"], edge)), (1.0, 0.95, 0.85)))
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", halo, gd), (1.0, 0.87, 0.66)))
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", wide, gl), (1.0, 0.74, 0.40)))
    # the whole Sun dazzles: a broad glare that fades quickly once the Moon bites, so the crescent stays clean
    flare = s.m("MULTIPLY", s.m("POWER", s.m("ADD", 1.0, s.m("MULTIPLY", rg2, 1 / 1.5 ** 2)), -1.5), 2.6)
    total = s.v("ADD", total, col(s, s.m("MULTIPLY", flare, s.m("MULTIPLY", s.m("POWER", c["glare"], 3.0), edge)), (1.0, 0.82, 0.50)))
    em = s.n("ShaderNodeEmission", Strength=1.0)
    s.link(total, em.inputs["Color"])
    add = s.n("ShaderNodeAddShader")
    s.link(em.outputs[0], add.inputs[0])
    # in totality the Moon's disc is shown truly black: the little sky light in front of it is taken out
    tr = s.n("ShaderNodeBsdfTransparent")
    dark = s.m("SUBTRACT", 1.0, s.m("MULTIPLY", s.m("MULTIPLY", c["corona"], s.m("SUBTRACT", 1.0, open_)), 0.9))
    s.link(s.xyz(dark, dark, dark), tr.inputs["Color"])
    s.link(tr.outputs[0], add.inputs[1])
    s.link(add.outputs[0], s.n("ShaderNodeOutputMaterial").inputs["Surface"])
    me.materials.append(mat)


def sun_lamp(c):
    li = bpy.data.lights.new("Sun", "SUN")
    li.angle = 2 * SUN_R
    li.color = (1.0, 0.76, 0.48)
    o = bpy.data.objects.new("Sun", li)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = (-SUN_DIR).to_track_quat("-Z", "Y").to_euler()
    keyframes(li, "LIGHT", [("energy", 0, c["lamp"] * 3.2)])
    # sunlit haze and cloud to the right act as a broad soft light: buildings get a lit side and a shaded side
    fl = bpy.data.lights.new("SkyFill", "SUN")
    fl.angle = math.radians(25.0)
    fl.color = (1.0, 0.70, 0.38)
    fo = bpy.data.objects.new("SkyFill", fl)
    bpy.context.collection.objects.link(fo)
    fo.rotation_euler = (-Vector((0.9, 0.22, 0.32)).normalized()).to_track_quat("-Z", "Y").to_euler()
    fo.visible_glossy = False
    keyframes(fl, "LIGHT", [("energy", 0, c["lamp"] * 6.0)])


# ------------------------------------------------------------------ meshes
class Soup:
    """boxes and beams gathered into one mesh, each face carrying float attributes"""

    def __init__(self, *attrs):
        self.v, self.f, self.names = [], [], attrs
        self.a = {k: [] for k in attrs}

    def _add(self, pts, top=True, **at):
        c = len(self.v)
        self.v += pts
        faces = [(c + i, c + (i + 1) % 4, c + 4 + (i + 1) % 4, c + 4 + i) for i in range(4)]
        if top:
            faces.append((c + 4, c + 5, c + 6, c + 7))
        self.f += faces
        for k in self.names:
            self.a[k] += [at.get(k, 0.0)] * len(faces)

    def box(self, x, y, z0, w, d, h, rot=0.0, taper=1.0, **at):
        cr, sr = math.cos(rot), math.sin(rot)
        pts = []
        for zz, k in ((z0, 1.0), (z0 + h, taper)):
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                lx, ly = sx * w / 2 * k, sy * d / 2 * k
                pts.append((x + lx * cr - ly * sr, y + lx * sr + ly * cr, zz))
        self._add(pts, **at)

    def beam(self, p0, p1, t, **at):
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        side = ax.cross(Vector((0, 0, 1)))
        side = side.normalized() if side.length > 1e-4 else Vector((1, 0, 0))
        up = side.cross(ax)
        pts = [tuple(p + side * sx * t / 2 + up * sy * t / 2) for p in (p0, p1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self._add(pts, **at)

    def obj(self, name, mat):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        for k in self.names:
            me.attributes.new(k, "FLOAT", "FACE").data.foreach_set("value", self.a[k])
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(o)
        return o


def clear_air(s, pos):
    """how much of a surface shows through the haze: 1 up to HAZE_START from the camera, then falling"""
    dist = s.m("MAXIMUM", s.m("SUBTRACT", s.v("DISTANCE", pos, CAM), HAZE_START), 0.0)
    return s.m("EXPONENT", s.m("MULTIPLY", dist, -1.0 / HAZE_LEN))


def haze_mix(s, c, shader, pos):
    """mix a surface towards the haze colour with distance from the camera"""
    f = s.m("SUBTRACT", 1.0, clear_air(s, pos))
    hz = s.n("ShaderNodeEmission", Strength=1.0)
    s.link(c["haze"], hz.inputs["Color"])
    mix = s.n("ShaderNodeMixShader")
    s.link(f, mix.inputs[0])
    s.link(shader, mix.inputs[1])
    s.link(hz.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def city_material(ctl):
    """walls with a window grid drawn in the shader. Face attributes: seed (per building), win (1 = has windows),
    shade (wall brightness). Each window has its own switch-on point as the 'windows' control rises."""
    mat, nt = B.node_mat("City")
    s = S(nt)
    c = ctl_node(nt, ctl)
    bsdf = nt.nodes["Principled BSDF"]
    geo = s.n("ShaderNodeNewGeometry")
    P, Nn = geo.outputs["Position"], geo.outputs["True Normal"]
    seed, win, shade = s.attr("seed"), s.attr("win"), s.attr("shade")
    _, _, pz = s.sep(P)
    _, _, nz = s.sep(Nn)
    tan = s.v("NORMALIZE", s.v("CROSS_PRODUCT", Nn, (0.0, 0.0, 1.0)))
    u = s.v("DOT_PRODUCT", P, tan)
    wu = s.m("ADD", 2.8, s.m("MULTIPLY", s.m("FRACT", s.m("MULTIPLY", seed, 7.3)), 2.2))
    fh = s.m("ADD", 3.6, s.m("MULTIPLY", s.m("FRACT", s.m("MULTIPLY", seed, 3.7)), 0.8))
    cu, cv = s.m("DIVIDE", u, wu), s.m("DIVIDE", pz, fh)
    iu, iv, fu, fv = s.m("FLOOR", cu), s.m("FLOOR", cv), s.m("FRACT", cu), s.m("FRACT", cv)
    inwin = s.m("MULTIPLY", s.m("MULTIPLY", s.m("GREATER_THAN", fu, 0.24), s.m("LESS_THAN", fu, 0.76)),
                s.m("MULTIPLY", s.m("GREATER_THAN", fv, 0.30), s.m("LESS_THAN", fv, 0.74)))
    inwin = s.m("MULTIPLY", s.m("MULTIPLY", inwin, win), s.m("LESS_THAN", s.m("ABSOLUTE", nz), 0.5))
    wn = s.n("ShaderNodeTexWhiteNoise")
    s.link(s.xyz(iu, iv, s.m("MULTIPLY", seed, 57.0)), wn.inputs["Vector"])
    r1 = wn.outputs["Value"]
    r2, r3, r4 = s.sep(wn.outputs["Color"])
    wf = s.n("ShaderNodeTexWhiteNoise")
    s.link(s.xyz(0.5, iv, s.m("MULTIPLY", seed, 91.0)), wf.inputs["Vector"])
    # how many windows are lit: most buildings nearly dark, a few busy; lit windows gather on some floors and in
    # blocks of neighbouring rooms rather than being sprinkled evenly
    b1 = s.m("FRACT", s.m("MULTIPLY", seed, 13.7))
    litfrac = s.m("ADD", 0.012, s.m("MULTIPLY", s.m("POWER", b1, 3.0), 0.60))
    wb = s.n("ShaderNodeTexWhiteNoise")
    s.link(s.xyz(s.m("FLOOR", s.m("DIVIDE", iu, 4.0)), s.m("FLOOR", s.m("DIVIDE", iv, 3.0)), s.m("MULTIPLY", seed, 31.0)), wb.inputs["Vector"])
    rf, rb = wf.outputs["Value"], wb.outputs["Value"]
    crowd = s.m("MULTIPLY", s.m("ADD", 0.15, s.m("MULTIPLY", s.m("MULTIPLY", rf, rf), 2.2)), s.m("ADD", 0.1, s.m("MULTIPLY", s.m("MULTIPLY", rb, rb), 2.6)))
    lit = s.m("LESS_THAN", r1, s.m("MULTIPLY", litfrac, crowd))
    lit = s.m("MAXIMUM", lit, s.m("MULTIPLY", s.m("LESS_THAN", rf, 0.035), s.m("GREATER_THAN", b1, 0.55)))     # a whole floor
    on = s.m("DIVIDE", s.m("SUBTRACT", c["windows"], s.m("MULTIPLY", r2, 0.8)), 0.2, clamp=True)
    em = s.m("MULTIPLY", s.m("MULTIPLY", inwin, lit), s.m("MULTIPLY", on, s.m("ADD", 0.12, s.m("MULTIPLY", s.m("MULTIPLY", r3, r3), 0.88))))
    warm = lerp3(s, (1.0, 0.47, 0.15), (1.0, 0.78, 0.42), s.m("ADD", s.m("MULTIPLY", s.m("FRACT", s.m("MULTIPLY", seed, 5.1)), 0.75), s.m("MULTIPLY", r4, 0.25)))
    cool = s.m("GREATER_THAN", s.m("FRACT", s.m("MULTIPLY", seed, 9.7)), 0.87)
    ecol = lerp3(s, warm, (0.74, 0.87, 1.0), cool)
    s.link(s.v("SCALE", ecol, scale=s.m("MULTIPLY", em, 1.7)), bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    wall = lerp3(s, (0.56, 0.50, 0.44), (0.32, 0.40, 0.50), s.m("FRACT", s.m("MULTIPLY", seed, 2.3)))
    wall = lerp3(s, s.v("SCALE", wall, scale=shade), (0.30, 0.33, 0.37), inwin)          # glass mirrors the sky
    s.link(wall, bsdf.inputs["Base Color"])
    s.link(s.m("MULTIPLY", inwin, 0.6), bsdf.inputs["Metallic"])
    s.link(s.m("SUBTRACT", 0.7, s.m("MULTIPLY", inwin, 0.55)), bsdf.inputs["Roughness"])
    s.link(haze_mix(s, c, bsdf.outputs[0], P), nt.nodes["Material Output"].inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    return mat


def lamp_colour(s, kind, x):
    """colour and brightness factor of a lamp from its kind (0 sodium, 1 white, 2 red beacon, pulsing by position x)"""
    colr = lerp3(s, (1.0, 0.56, 0.20), (1.0, 0.88, 0.70), s.m("MINIMUM", kind, 1.0))
    red = s.m("SUBTRACT", s.m("MAXIMUM", kind, 1.0), 1.0)
    colr = lerp3(s, colr, (1.0, 0.05, 0.03), red)
    pulse = s.m("ADD", 0.55, s.m("MULTIPLY", s.m("SINE", s.m("ADD", s.m("MULTIPLY", s.f, TAU * 20.0), s.m("MULTIPLY", x, 0.013))), 0.45))
    return colr, s.m("ADD", 1.0, s.m("MULTIPLY", red, s.m("SUBTRACT", pulse, 1.0)))


def streak_material(ctl):
    """the lamps' reflections on the water, drawn rather than traced (traced, hundreds of tiny lamps in rippled water
    sparkle differently in every frame). Each is a long thin additive quad lying on the water from under its lamp
    towards the camera; the shader gives it a soft cross-section, a brightest point where the mirror image would be,
    and a slow wobble and break-up from looping noise. Face attributes: lx, ly, lz (the lamp), kind."""
    mat, nt = B.node_mat("Streaks")
    nt.nodes.clear()
    s = S(nt)
    c = ctl_node(nt, ctl)
    P = s.n("ShaderNodeNewGeometry").outputs["Position"]
    px, py, _ = s.sep(P)
    lx, ly, lz = s.attr("lx"), s.attr("ly"), s.attr("lz")
    D = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", lx, lx), s.m("MULTIPLY", ly, ly)))
    ax, ay = s.m("DIVIDE", s.m("MULTIPLY", lx, -1.0), D), s.m("DIVIDE", s.m("MULTIPLY", ly, -1.0), D)
    rx, ry = s.m("SUBTRACT", px, lx), s.m("SUBTRACT", py, ly)
    along = s.m("ADD", s.m("MULTIPLY", rx, ax), s.m("MULTIPLY", ry, ay))
    lat = s.m("SUBTRACT", s.m("MULTIPLY", rx, ay), s.m("MULTIPLY", ry, ax))
    a0 = s.m("DIVIDE", s.m("MULTIPLY", D, lz), s.m("ADD", lz, CAM[2]))
    before = s.m("LESS_THAN", along, a0)
    sp = s.m("ADD", s.m("MULTIPLY", before, s.m("ADD", s.m("MULTIPLY", a0, 0.45), 20.0)),
             s.m("MULTIPLY", s.m("SUBTRACT", 1.0, before), s.m("MULTIPLY", s.m("ADD", s.m("MULTIPLY", a0, 1.0), 140.0), s.attr("ln"))))
    q = s.m("DIVIDE", s.m("SUBTRACT", along, a0), sp)
    i_al = s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", q, q), -1.0))
    wob = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 14.0), s.m("MULTIPLY", py, 1 / 45.0), 0.0), 1.0, 2.0, cycles=2, radius=0.9)
    lat = s.m("ADD", lat, s.m("MULTIPLY", s.m("SUBTRACT", wob, 0.5), s.m("ADD", 0.8, s.m("MULTIPLY", along, 1 / 350.0))))
    wd = s.m("ADD", 0.9, s.m("MULTIPLY", along, 1 / 900.0))
    lw = s.m("DIVIDE", lat, wd)
    across = s.m("DIVIDE", s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", lw, lw), -1.0)), wd)
    brk = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 7.0), s.m("MULTIPLY", py, 1 / 26.0), 3.0), 1.0, 2.0, cycles=3, radius=0.9)
    brk = s.m("MULTIPLY", sstep(s, brk, 0.42, 0.72), 1.4)
    colr, amt = lamp_colour(s, s.attr("kind"), lx)
    far = clear_air(s, P)
    inten = s.m("MULTIPLY", s.m("MULTIPLY", s.m("MULTIPLY", i_al, across), s.m("MULTIPLY", brk, far)), s.m("MULTIPLY", c["street"], amt))
    em = s.n("ShaderNodeEmission")
    s.link(colr, em.inputs["Color"])
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", inten, s.attr("amp")), 1.0), em.inputs["Strength"])
    add = s.n("ShaderNodeAddShader")
    s.link(em.outputs[0], add.inputs[0])
    s.link(s.n("ShaderNodeBsdfTransparent").outputs[0], add.inputs[1])
    s.link(add.outputs[0], s.n("ShaderNodeOutputMaterial").inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    return mat


def streaks(lamps, ctl):
    """one quad on the water per lamp whose reflection falls inside the view"""
    v, f, at = [], [], dict(lx=[], ly=[], lz=[], kind=[], amp=[], ln=[])
    rnd = random.Random(9)
    for i in range(0, len(lamps.v), 8):
        pts = lamps.v[i:i + 8]
        lx, ly, lz = (sum(p[k] for p in pts) / 8 for k in range(3))
        D = math.hypot(lx, ly)
        a0 = D * lz / (lz + CAM[2])
        if D - a0 < 1100 or ly > 4435:                       # mirror image below the frame, or lamp behind the quay
            continue
        if rnd.random() > (0.30 if ly > 4000 else 0.16):     # only some lamps throw a reflection worth seeing
            continue
        amp, ln = rnd.uniform(0.3, 1.0) ** 2, rnd.uniform(0.35, 1.3)
        end = min(D - 900.0, a0 + 2.2 * (1.0 * a0 + 140) * ln)
        start = max(0.0, a0 - 2.2 * (0.45 * a0 + 20))
        ax, ay = -lx / D, -ly / D
        hw = 3.0 * (0.9 + end / 900.0) + 0.6 * (0.8 + end / 350.0)
        c0 = len(v)
        for al, sg in ((start, -1), (start, 1), (end, 1), (end, -1)):
            v.append((lx + ax * al + ay * sg * hw, ly + ay * al - ax * sg * hw, 0.06))
        f.append((c0, c0 + 1, c0 + 2, c0 + 3))
        for k, val in (("lx", lx), ("ly", ly), ("lz", lz), ("kind", lamps.a["kind"][i // 8 * 5]), ("amp", amp), ("ln", ln)):
            at[k].append(val)
    me = bpy.data.meshes.new("Streaks")
    me.from_pydata(v, [], f)
    for k, vals in at.items():
        me.attributes.new(k, "FLOAT", "FACE").data.foreach_set("value", vals)
    me.materials.append(streak_material(ctl))
    o = bpy.data.objects.new("Streaks", me)
    bpy.context.collection.objects.link(o)
    o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
    print(f"streaks: {len(f)}")


def corona_reflection(ctl):
    """the corona's (and the diamond ring's) soft path of light on the water, drawn like the lamp streaks: a fan on
    the water under the Sun, brightest along the Sun's bearing, wobbled and broken up by the looping ripples"""
    r0, r1, half = 1050.0, 4435.0, math.radians(9.0)
    v = [(r * math.sin(SUN_AZ + a), r * math.cos(SUN_AZ + a), 0.08) for r, a in ((r0, -half), (r0, half), (r1, half), (r1, -half))]
    me = bpy.data.meshes.new("CoronaPath")
    me.from_pydata(v, [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new("CoronaPath", me)
    bpy.context.collection.objects.link(o)
    o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
    mat, nt = B.node_mat("CoronaPath")
    nt.nodes.clear()
    s = S(nt)
    c = ctl_node(nt, ctl)
    P = s.n("ShaderNodeNewGeometry").outputs["Position"]
    px, py, _ = s.sep(P)
    dist = s.m("SQRT", s.m("ADD", s.m("MULTIPLY", px, px), s.m("MULTIPLY", py, py)))
    wob = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 30.0), s.m("MULTIPLY", py, 1 / 110.0), 0.0), 1.0, 2.0, cycles=2, radius=0.9)
    az = s.m("ADD", s.m("SUBTRACT", s.m("ARCTAN2", px, py), SUN_AZ), s.m("MULTIPLY", s.m("SUBTRACT", wob, 0.5), 0.030))
    sig = s.m("ADD", 0.022, s.m("DIVIDE", 22.0, dist))
    q = s.m("DIVIDE", az, sig)
    core = s.m("EXPONENT", s.m("MULTIPLY", s.m("MULTIPLY", q, q), -1.0))
    brk = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 16.0), s.m("MULTIPLY", py, 1 / 70.0), 3.0), 1.0, 3.0, cycles=3, radius=0.9)
    brk = s.m("ADD", 0.25, s.m("MULTIPLY", sstep(s, brk, 0.36, 0.72), 1.3))
    ends = s.m("MULTIPLY", sstep(s, dist, r0, r0 + 500.0), s.m("SUBTRACT", 1.0, sstep(s, s.m("ABSOLUTE", az), half * 0.6, half * 0.95)))
    amt = s.m("ADD", c["corona"], s.m("MULTIPLY", c["dia"], 1.5))
    inten = s.m("MULTIPLY", s.m("MULTIPLY", core, brk), s.m("MULTIPLY", s.m("MULTIPLY", ends, amt), clear_air(s, P)))
    em = s.n("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.90, 0.72, 1)
    s.link(s.m("MULTIPLY", inten, 0.30), em.inputs["Strength"])
    add = s.n("ShaderNodeAddShader")
    s.link(em.outputs[0], add.inputs[0])
    s.link(s.n("ShaderNodeBsdfTransparent").outputs[0], add.inputs[1])
    s.link(add.outputs[0], s.n("ShaderNodeOutputMaterial").inputs["Surface"])
    mat.cycles.emission_sampling = "NONE"
    me.materials.append(mat)


def lamp_material(ctl):
    """street lights, bridge lights and red beacons: face attribute kind 0 sodium, 1 white, 2 red (pulsing)"""
    mat, nt = B.node_mat("Lamps")
    nt.nodes.clear()
    s = S(nt)
    c = ctl_node(nt, ctl)
    P = s.n("ShaderNodeNewGeometry").outputs["Position"]
    px, _, _ = s.sep(P)
    colr, amt = lamp_colour(s, s.attr("kind"), px)
    em = s.n("ShaderNodeEmission")
    s.link(colr, em.inputs["Color"])
    s.link(s.m("MULTIPLY", s.m("MULTIPLY", c["street"], amt), 55.0), em.inputs["Strength"])
    s.link(haze_mix(s, c, em.outputs[0], P), s.n("ShaderNodeOutputMaterial").inputs["Surface"])
    return mat


def tower(sp, lamps, rnd, x, y, h, rot, hero=False):
    """one building: slab, stepped tower, tapered tower, crowned tower or twin, some with spires and beacons"""
    w, d = rnd.uniform(26, 52) * (1.25 if hero else 1), rnd.uniform(24, 46) * (1.2 if hero else 1)
    at = dict(seed=rnd.random(), win=1.0, shade=rnd.uniform(0.10, 0.60))
    plain = dict(seed=at["seed"], win=0.0, shade=at["shade"] * 0.8)
    style = rnd.choice(["slab", "step", "step", "taper", "crown", "twin"]) if h > 90 else rnd.choice(["slab", "slab", "step"])
    if hero:
        style = rnd.choice(["step", "taper", "crown"])
    top, tw = h, min(w, d)
    if style == "slab":
        sp.box(x, y, 0, w, d, h, rot, **at)
        sp.box(x + rnd.uniform(-4, 4), y, h, w * 0.45, d * 0.5, rnd.uniform(4, 9), rot, **plain)
    elif style == "step":
        z, n = 0.0, rnd.randint(2, 4)
        cuts = sorted(rnd.uniform(0.45, 0.92) for _ in range(n - 1)) + [1.0]
        for i, cfrac in enumerate(cuts):
            k = 0.78 ** i
            sp.box(x, y, z, w * k, d * k, h * cfrac - z, rot, **at)
            z = h * cfrac
        tw = min(w, d) * 0.78 ** (n - 1)
    elif style == "taper":
        hb = h * rnd.uniform(0.62, 0.8)
        k = rnd.uniform(0.45, 0.72)
        sp.box(x, y, 0, w, d, hb, rot, **at)
        sp.box(x, y, hb, w, d, h - hb, rot, taper=k, **at)
        tw = min(w, d) * k
    elif style == "crown":
        hc = h * rnd.uniform(0.10, 0.16)
        sp.box(x, y, 0, w, d, h - hc, rot, **at)
        sp.box(x, y, h - hc, w * 0.92, d * 0.92, hc, rot, taper=0.06, **plain)
        tw = 3.0
    else:
        off = w * 0.62
        cr, sr = math.cos(rot), math.sin(rot)
        for sgn, hh in ((-1, h), (1, h * rnd.uniform(0.7, 0.95))):
            sp.box(x + sgn * off * cr, y + sgn * off * sr, 0, w * 0.55, d, hh, rot, **at)
        sp.box(x, y, 0, w * 0.7, d * 0.5, h * 0.5, rot, **at)
        x -= off * cr
        y -= off * sr
    if (h > 170 and rnd.random() < 0.6) or hero:
        sh = h * rnd.uniform(0.14, 0.26)
        sp.box(x, y, top - 2, max(3.5, tw * 0.22), max(3.5, tw * 0.22), sh, rot, taper=0.15, **plain)
        top += sh - 2
        lamps.box(x, y - 3, top - 2, 2.6, 2.6, 2.6, kind=2.0)
    else:
        if h > 120 and rnd.random() < 0.5:
            lamps.box(x, y - d / 2 - 1, top + 2, 2.2, 2.2, 2.2, kind=2.0)
        if tw > 8:                                           # roof clutter: plant rooms, tanks, a mast
            for _ in range(rnd.randint(0, 3)):
                sp.box(x + rnd.uniform(-0.28, 0.28) * tw, y + rnd.uniform(-0.28, 0.28) * tw, top, tw * rnd.uniform(0.15, 0.4),
                       tw * rnd.uniform(0.15, 0.4), rnd.uniform(3, 10), rot, **plain)
            if rnd.random() < 0.35:
                sp.box(x + rnd.uniform(-0.3, 0.3) * tw, y, top, 1.3, 1.3, rnd.uniform(10, 30), rot, **plain)


def city(ctl):
    rnd = random.Random(31)
    sp, lamps = Soup("seed", "win", "shade"), Soup("kind")

    def skyline(x):
        """how tall the city is at x: a main cluster left of centre, a second one to the right"""
        return (0.25 + 1.0 * math.exp(-((x + 420) / 420) ** 2) + 0.7 * math.exp(-((x - 760) / 330) ** 2)
                + 0.35 * math.exp(-((x + 1500) / 380) ** 2))
    grid = (0.0, 0.0, 0.0, math.radians(24), math.radians(45))
    # waterfront blocks, the main towers, and a hazier back row
    for y0, y1, count, hmin, hmax in ((4460, 4660, 90, 16, 80), (4700, 5250, 125, 55, 300), (5350, 6700, 180, 40, 210), (7000, 9000, 160, 30, 150)):
        for _ in range(count):
            y = rnd.uniform(y0, y1)
            x = rnd.uniform(-1, 1) * (y * 0.27 + 250)
            k = min(1.3, skyline(x) * rnd.uniform(0.55, 1.15))
            tower(sp, lamps, rnd, x, y, hmin + (hmax - hmin) * k * rnd.random() ** 0.6, rnd.choice(grid))
    for x, y, h in ((-520, 4900, 440), (-250, 5060, 365), (-760, 5000, 330), (720, 4950, 385), (930, 5120, 300),
                    (-1480, 5100, 290), (150, 5200, 250)):
        tower(sp, lamps, rnd, x, y, h, rnd.choice(grid), hero=True)
    # the ground the city stands on, the quay wall, far hills
    sp.box(0, 9400, -4, 16000, 10000, 8, seed=0.3, win=0.0, shade=0.25)
    hx = np.linspace(-9000, 9000, 240)
    hz = 120 + 260 * np.interp(hx, np.linspace(-9000, 9000, 14), np.random.default_rng(4).random(14)) \
        + 60 * np.interp(hx, np.linspace(-9000, 9000, 60), np.random.default_rng(5).random(60))
    c0 = len(sp.v)
    for xx, zz in zip(hx, hz):
        sp.v += [(float(xx), 15000.0, 0.0), (float(xx), 15000.0, float(zz))]
    for i in range(len(hx) - 1):
        sp.f.append((c0 + 2 * i, c0 + 2 * i + 2, c0 + 2 * i + 3, c0 + 2 * i + 1))
        for kname, val in (("seed", 0.5), ("win", 0.0), ("shade", 0.3)):
            sp.a[kname].append(val)
    # quay lights
    x = -2700.0
    while x < 2700:
        lamps.box(x, 4425, rnd.uniform(7, 12), 1.9, 1.9, 1.9, kind=rnd.uniform(0.0, 0.45) if rnd.random() < 0.85 else 1.0)
        x += rnd.uniform(22, 60) if rnd.random() < 0.9 else rnd.uniform(120, 300)
    bridge(sp, lamps)
    sp.obj("City", city_material(ctl))
    lamps.obj("Lamps", lamp_material(ctl)).visible_glossy = False     # their reflections are drawn: see streaks()
    streaks(lamps, ctl)
    print(f"city: {len(sp.f)} faces, lamps: {len(lamps.f) // 5}")


def bridge(sp, lamps):
    """a suspension bridge across the view in front of the city, turned a little so its far end recedes"""
    yaw, y0 = math.radians(7.0), 3000.0
    cr, sr = math.cos(yaw), math.sin(yaw)

    def W(x, y, z):
        return (x * cr - y * sr, y0 + x * sr + y * cr, z)
    at = dict(seed=0.4, win=0.0, shade=0.3)
    deck, top, t1, t2 = 40.0, 172.0, -560.0, 300.0
    sp.box(*W(0, 0, deck - 3)[:2], deck - 3, 5800, 30, 5, yaw, **at)
    for tx in (t1, t2):
        for sy in (-14, 14):
            sp.box(*W(tx, sy, 0)[:2], 0, 10, 9, top, yaw, taper=0.8, **at)
        for z, hh in ((top - 12, 9), (104, 6), (deck - 12, 7)):
            sp.box(*W(tx, 0, z)[:2], z, 8, 30, hh, yaw, **at)
        lamps.box(*W(tx, -15, top + 2), 2.4, 2.4, 2.4, kind=2.0)
    mid, half = (t1 + t2) / 2, (t2 - t1) / 2

    def cable_z(x):
        if t1 <= x <= t2:
            return deck + 7 + (top - deck - 7) * ((x - mid) / half) ** 2
        e = (t1 - x) if x < t1 else (x - t2)
        return max(deck + 1, top - (top - deck - 1) * (e / 400.0) ** 0.85)
    xs = np.linspace(t1 - 400, t2 + 400, 64)
    for sy in (-14, 14):
        for a, b in zip(xs[:-1], xs[1:]):
            sp.beam(W(a, sy, cable_z(a)), W(b, sy, cable_z(b)), 1.2, **at)
        x = t1 - 380
        while x < t2 + 380:
            if cable_z(x) - deck > 3 and min(abs(x - t1), abs(x - t2)) > 8:
                sp.beam(W(x, sy, deck), W(x, sy, cable_z(x)), 0.45, **at)
            x += 22
    x = -2850.0
    while x < 2850:
        if x < t1 - 380 or x > t2 + 380:
            sp.box(*W(x, 0, 0)[:2], 0, 7, 24, deck - 3, yaw, **at)
        x += 130
    x = -2850.0
    while x < 2850:
        lamps.box(*W(x, -16, deck + 9), 1.7, 1.7, 1.7, kind=0.45)
        x += 36
    for x in np.arange(t1 - 360, t2 + 360, 45.0):
        lamps.box(*W(x, -14.5, cable_z(x) + 1.5), 1.3, 1.3, 1.3, kind=0.8)


def water(ctl):
    me = bpy.data.meshes.new("Water")
    me.from_pydata([(-9000, -400, 0), (9000, -400, 0), (9000, 4440, 0), (-9000, 4440, 0)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new("Water", me)
    bpy.context.collection.objects.link(o)
    mat, nt = B.node_mat("Water")
    s = S(nt)
    c = ctl_node(nt, ctl)
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.012, 0.018, 0.022, 1)
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["IOR"].default_value = 1.33
    P = s.n("ShaderNodeNewGeometry").outputs["Position"]
    px, py, _ = s.sep(P)
    big = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 55.0), s.m("MULTIPLY", py, 1 / 160.0), 0.0), 1.0, 3.0, cycles=2, radius=1.1)
    small = loop_noise(s, s.xyz(s.m("MULTIPLY", px, 1 / 9.0), s.m("MULTIPLY", py, 1 / 30.0), 5.0), 1.0, 2.0, cycles=3, radius=1.0)
    # small ripples only near the camera: far away they are finer than a pixel and would sparkle from frame to frame
    near = s.m("EXPONENT", s.m("MULTIPLY", py, -1.0 / 900.0))
    hgt = s.m("ADD", s.m("MULTIPLY", big, 1.0), s.m("MULTIPLY", small, s.m("MULTIPLY", near, 0.22)))
    bump = s.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.30
    bump.inputs["Distance"].default_value = 1.0
    s.link(hgt, bump.inputs["Height"])
    s.link(bump.outputs[0], bsdf.inputs["Normal"])
    s.link(haze_mix(s, c, bsdf.outputs[0], P), nt.nodes["Material Output"].inputs["Surface"])
    me.materials.append(mat)


def bloom():
    """a light bloom in the compositor: the diamond ring, the inner corona and the city lights glow a little"""
    sc = bpy.context.scene
    t = bpy.data.node_groups.new("EclipseComp", "CompositorNodeTree")
    t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl, gl, out = t.nodes.new("CompositorNodeRLayers"), t.nodes.new("CompositorNodeGlare"), t.nodes.new("NodeGroupOutput")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 2.0
    gl.inputs["Smoothness"].default_value = 0.4
    gl.inputs["Clamp"].default_value = True
    gl.inputs["Maximum"].default_value = 120.0
    gl.inputs["Strength"].default_value = 0.2
    gl.inputs["Size"].default_value = 0.45
    t.links.new(rl.outputs["Image"], gl.inputs["Image"])
    t.links.new(gl.outputs["Image"], out.inputs["Image"])
    sc.compositing_node_group = t
    sc.render.use_compositing = True


def build(res):
    B.clear()
    cam = B.camera(CAM, (90.0, 0, 0), lens=LENS, clip_end=100000)
    cam.data.shift_y = SHIFT_Y
    cam.data.clip_start = 5.0
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("EC_SAMPLES", "80")), exposure=0.0,
                      look="AgX - Medium High Contrast", motion_blur=False)
    cy = bpy.context.scene.cycles
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 5, 2, 3
    cy.transparent_max_bounces = 16
    cy.sample_clamp_indirect = 8.0
    ctl, c = make_ctl()
    sky(ctl)
    sun_plane(ctl)
    sun_lamp(c)
    city(ctl)
    water(ctl)
    corona_reflection(ctl)
    if os.environ.get("EC_BLOOM", "1") == "1":
        bloom()


if __name__ == "__main__":
    B.main(build)
