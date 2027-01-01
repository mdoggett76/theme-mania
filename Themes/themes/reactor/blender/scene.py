"""Reactor backdrop in Blender: the hex grid as real bevelled 3D tiles, the wavy lines as glowing tubes floating above
them, rising sparks, and a green glow (upper left) and a red glow (lower right) that light the tiles.

    python engine/blender/run.py reactor build [--res 1280x720]    build + save the scene
    python engine/blender/run.py reactor still 0 out.png           one frame;  ... check / preview / anim / encode

Same look as the 2D original (themes/reactor/backdrop_2d.py): near-black, green -> amber -> red across the screen,
two travelling diagonal waves through the grid, 10% of the cells twinkling, five bundles of four strands.
Rendered with Cycles, so the glowing seams and tubes really light the bevels and the metal tiles reflect them.

Seamless loop (N frames, BACKDROP_FRAMES in theme.jsonc): everything moves by whole-number multiples of
theta = 2*pi*frame/N, and sparks rise a whole number of laps, so frame N == frame 0.
Built with bmesh, the data API and geometry nodes only: no operators after the camera (see the Aqua notes).

Test switches (environment):  REACTOR_PARTS=tiles,floor,ribbons,embers   REACTOR_SAMPLES=96   BACKDROP_CAM=x,y,z,pitch,lens
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [HERE, os.path.join(LIB, "engine", "blender")]

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix  # noqa: E402

import bltools as B  # noqa: E402

N = B.N
TAU = 2 * math.pi
PARTS = set(os.environ.get("REACTOR_PARTS", "tiles,floor,ribbons,embers").split(","))

GREEN = (0, 230, 118)
RED_HI = (255, 69, 96)
BG_0 = (11, 13, 16)

# camera and the visible patch of the floor (z = 0): worked out from the camera below
CAM_LOC, CAM_PITCH, LENS = (0.0, -8.0, 10.0), 40.0, 35
WW = 13.4            # visible width at the middle of the view (world units); 2560 px -> 1 px = WW/2560
PX = WW / 2560
FY = 1.3             # a screen pixel up the view covers this much more floor than one across (tilted view)
Y_MID = 0.4          # where the middle of the view meets the floor
HH = 9.8             # visible floor depth (bottom to top of the view)
X_RANGE, Y_RANGE = (-12.0, 12.0), (-5.5, 10.0)

HEX_R = 0.36         # cell circumradius (flat-top hexagons, like the 2D grid)
GAP = 0.05           # glowing seam between tiles
TILE_H = 0.10
BEVEL = 0.035


def lin(c):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (ch(c[0]), ch(c[1]), ch(c[2]), 1.0)


# ------------------------------------------------------------------ shader helpers
def snode(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def smath(nt, op, a, b=0.0, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for k, x in enumerate((a, b)):
        if isinstance(x, bpy.types.NodeSocket):
            nt.links.new(x, n.inputs[k])
        else:
            n.inputs[k].default_value = x
    return n.outputs[0]


def theta_value(nt):
    """a Value node driven to theta = 2*pi*frame/N"""
    v = nt.nodes.new("ShaderNodeValue")
    B.theta_driver(v.outputs[0], "default_value", "t")
    return v.outputs[0]


def world_xyz(nt):
    g = nt.nodes.new("ShaderNodeNewGeometry")
    s = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(g.outputs["Position"], s.inputs[0])
    return s.outputs[0], s.outputs[1], s.outputs[2]


def ramp_colour(nt, x, y):
    """green -> amber -> red mostly across the screen, a little up it (as in the 2D original)"""
    u = smath(nt, "ADD", smath(nt, "MULTIPLY", smath(nt, "ADD", smath(nt, "DIVIDE", x, WW), 0.5), 0.85),
              smath(nt, "MULTIPLY", smath(nt, "DIVIDE", smath(nt, "SUBTRACT", y, Y_MID - HH / 2), HH), 0.15))
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 1 / 6, 5 / 6
    nt.links.new(u, mr.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(mr.outputs["Result"], mix.inputs[0])
    mix.inputs[6].default_value = lin(GREEN)
    mix.inputs[7].default_value = lin(RED_HI)
    return mix.outputs[2]


def grid_wave(nt, x, y, th):
    """the two travelling diagonal waves of the 2D grid (world units), 0..~1.7"""
    l1, l2 = 900 * PX, 1300 * PX
    p1 = smath(nt, "SUBTRACT", smath(nt, "MULTIPLY", smath(nt, "ADD", smath(nt, "MULTIPLY", x, 0.8),
                                                                    smath(nt, "MULTIPLY", y, -0.6)), TAU / l1), th)
    p2 = smath(nt, "ADD", smath(nt, "MULTIPLY", smath(nt, "ADD", smath(nt, "MULTIPLY", x, -0.5),
                                                               smath(nt, "MULTIPLY", y, -0.87)), TAU / l2),
               smath(nt, "MULTIPLY", th, 2.0))
    w1 = smath(nt, "POWER", smath(nt, "ADD", smath(nt, "MULTIPLY", smath(nt, "COSINE", p1), 0.5), 0.5), 10.0)
    w2 = smath(nt, "POWER", smath(nt, "ADD", smath(nt, "MULTIPLY", smath(nt, "COSINE", p2), 0.5), 0.5), 12.0)
    return smath(nt, "ADD", w1, smath(nt, "MULTIPLY", w2, 0.7))


def grid_mask(nt, x, y):
    """grid strongest top-left and bottom-right, quiet in the middle"""
    xn = smath(nt, "DIVIDE", x, WW)
    yn = smath(nt, "DIVIDE", smath(nt, "SUBTRACT", Y_MID, y), HH)          # screen-down positive
    a = smath(nt, "MULTIPLY", smath(nt, "ABSOLUTE", smath(nt, "ADD", xn, yn)), 1.4, clamp=True)
    return smath(nt, "ADD", smath(nt, "MULTIPLY", a, 0.65), 0.35)


# ------------------------------------------------------------------ materials
def tile_material():
    m, nt = B.node_mat("ReactorTile")
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.020, 0.024, 0.030, 1)
    b.inputs["Metallic"].default_value = 0.85
    b.inputs["Roughness"].default_value = 0.30
    b.inputs["Coat Weight"].default_value = 0.4
    b.inputs["Coat Roughness"].default_value = 0.08
    x, y, _ = world_xyz(nt)
    glow = nt.nodes.new("ShaderNodeAttribute")
    glow.attribute_type, glow.attribute_name = "INSTANCER", "glow"
    nt.links.new(ramp_colour(nt, x, y), b.inputs["Emission Color"])
    nt.links.new(smath(nt, "MULTIPLY", glow.outputs["Fac"], 0.35), b.inputs["Emission Strength"])
    return m


def floor_material():
    """the glowing layer under the tiles: seen through the seams, it lights the bevels"""
    m, nt = B.node_mat("ReactorSeams")
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    out = nt.nodes["Material Output"]
    x, y, _ = world_xyz(nt)
    th = theta_value(nt)
    strength = smath(nt, "MULTIPLY", grid_mask(nt, x, y),
                     smath(nt, "ADD", smath(nt, "MULTIPLY", grid_wave(nt, x, y, th), 0.30), 0.05))
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(ramp_colour(nt, x, y), em.inputs["Color"])
    nt.links.new(smath(nt, "MULTIPLY", strength, float(os.environ.get("REACTOR_SEAM", "3"))), em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def glow_material(name, base_strength, white_attr=None):
    """emissive tubes / sparks: colour from the screen ramp, brightness from the 'glow' attribute, hot white cores"""
    m, nt = B.node_mat(name)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.05, 0.05, 0.05, 1)
    b.inputs["Roughness"].default_value = 0.15
    b.inputs["Coat Weight"].default_value = 1.0
    x, y, _ = world_xyz(nt)
    col = ramp_colour(nt, x, y)
    glow = nt.nodes.new("ShaderNodeAttribute")
    glow.attribute_type, glow.attribute_name = ("INSTANCER" if white_attr is None else "GEOMETRY"), "glow"
    if white_attr:
        core = nt.nodes.new("ShaderNodeAttribute")
        core.attribute_type, core.attribute_name = "GEOMETRY", white_attr
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        nt.links.new(smath(nt, "MULTIPLY", core.outputs["Fac"], 0.3), mix.inputs[0])
        nt.links.new(col, mix.inputs[6])
        mix.inputs[7].default_value = (1.0, 0.97, 0.9, 1)
        col = mix.outputs[2]
    nt.links.new(col, b.inputs["Emission Color"])
    nt.links.new(smath(nt, "MULTIPLY", glow.outputs["Fac"], base_strength), b.inputs["Emission Strength"])
    return m


# ------------------------------------------------------------------ geometry-node helper
class GN:
    def __init__(self, name):
        self.g = bpy.data.node_groups.new(name, "GeometryNodeTree")
        io = self.g.interface
        io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.n, self.L = self.g.nodes, self.g.links.new
        self.gi, self.go = self.n.new("NodeGroupInput"), self.n.new("NodeGroupOutput")
        t = self.n.new("GeometryNodeInputSceneTime")
        self.f = self.m("DIVIDE", t.outputs["Frame"], float(N))         # 0..1 over the loop
        self.th = self.m("MULTIPLY", self.f, TAU)

    def node(self, kind, **inputs):
        nd = self.n.new(kind)
        for k, v in inputs.items():
            self.set(nd.inputs[k], v)
        return nd

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.L(v, sock)
        else:
            sock.default_value = v

    def m(self, op, a, b=0.0, c=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for k, x in enumerate((a, b) if c is None else (a, b, c)):
            self.set(nd.inputs[k], x)
        return nd.outputs[0]

    def a(self, name):
        nd = self.n.new("GeometryNodeInputNamedAttribute")
        nd.data_type = "FLOAT"
        nd.inputs["Name"].default_value = name
        return nd.outputs["Attribute"]

    def wave(self, amp, ph, k):
        """amp * sin(ph + k*theta), all three per-point attributes"""
        return self.m("MULTIPLY", self.m("SINE", self.m("ADD", self.a(ph), self.m("MULTIPLY", self.a(k), self.th))), self.a(amp))

    def xyz(self, x, y, z):
        return self.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=z).outputs[0]

    def pos(self):
        s = self.n.new("ShaderNodeSeparateXYZ")
        self.L(self.n.new("GeometryNodeInputPosition").outputs[0], s.inputs[0])
        return s.outputs[0], s.outputs[1], s.outputs[2]

    def store(self, geo, name, value, domain="POINT"):
        nd = self.n.new("GeometryNodeStoreNamedAttribute")
        nd.data_type, nd.domain = "FLOAT", domain
        self.L(geo, nd.inputs["Geometry"])
        nd.inputs["Name"].default_value = name
        self.set(nd.inputs["Value"], value)
        return nd.outputs[0]

    def material(self, geo, mat):
        nd = self.node("GeometryNodeSetMaterial")
        self.L(geo, nd.inputs["Geometry"])
        nd.inputs["Material"].default_value = mat
        return nd.outputs[0]

    def out(self, geo):
        self.L(geo, self.go.inputs[0])
        return self.g


def point_cloud(name, cols):
    """an object made of loose vertices (or polylines, with 'edges') carrying per-point float attributes"""
    me = bpy.data.meshes.new(name)
    me.from_pydata(cols.pop("co"), cols.pop("edges", []), [])
    for k, vals in cols.items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", [float(v) for v in vals])
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return o


# ------------------------------------------------------------------ hex tiles
def tile_template():
    bm = bmesh.new()
    r = HEX_R - GAP / (2 * math.cos(math.pi / 6))
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=r, radius2=r, depth=TILE_H)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, -TILE_H / 2))                 # top face at z = 0
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 6, 3, "Z"))   # flat-top
    top = [e for e in bm.edges if min(v.co.z for v in e.verts) > -1e-4]
    sides = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4]
    bmesh.ops.bevel(bm, geom=top + sides, offset=BEVEL, segments=4, affect="EDGES", profile=0.5)
    me = bpy.data.meshes.new("HexTile")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = p.normal.z < 0.999                                              # flat top, rounded bevels
    me.materials.append(tile_material())
    o = bpy.data.objects.new("HexTileTemplate", me)
    bpy.context.collection.objects.link(o)
    o.hide_render = True
    o.location = (0, 0, -50)
    return o


def hex_centres():
    rnd = random.Random(7)
    s3 = math.sqrt(3)
    co, ph, spark, k = [], [], [], []
    for q in range(int(X_RANGE[0] / (1.5 * HEX_R)) - 1, int(X_RANGE[1] / (1.5 * HEX_R)) + 2):
        for r in range(-60, 60):
            x, y = HEX_R * 1.5 * q, HEX_R * s3 * (r + q / 2)
            if X_RANGE[0] <= x <= X_RANGE[1] and Y_RANGE[0] <= y <= Y_RANGE[1]:
                co.append((x, y, 0.0))
                ph.append(rnd.random() * TAU)
                spark.append(1.0 if rnd.random() < 0.10 else 0.0)
                k.append(rnd.randint(1, 3))
    return dict(co=co, ph=ph, spark=spark, k=k)


def tiles_group(template):
    G = GN("HexTiles")
    x, y, _ = G.pos()
    l1, l2 = 900 * PX, 1300 * PX
    p1 = G.m("SUBTRACT", G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", x, 0.8), G.m("MULTIPLY", y, -0.6)), TAU / l1), G.th)
    p2 = G.m("ADD", G.m("MULTIPLY", G.m("ADD", G.m("MULTIPLY", x, -0.5), G.m("MULTIPLY", y, -0.87)), TAU / l2),
             G.m("MULTIPLY", G.th, 2.0))
    w1 = G.m("POWER", G.m("ADD", G.m("MULTIPLY", G.m("COSINE", p1), 0.5), 0.5), 10.0)
    w2 = G.m("POWER", G.m("ADD", G.m("MULTIPLY", G.m("COSINE", p2), 0.5), 0.5), 12.0)
    wave = G.m("ADD", w1, G.m("MULTIPLY", w2, 0.7))
    tw = G.m("MULTIPLY", G.a("spark"), G.m("POWER", G.m("ADD", G.m("MULTIPLY", G.m("COSINE", G.m(
        "ADD", G.m("MULTIPLY", G.a("k"), G.th), G.a("ph"))), 0.5), 0.5), 16.0))
    xn = G.m("DIVIDE", x, WW)
    yn = G.m("DIVIDE", G.m("SUBTRACT", Y_MID, y), HH)
    mask = G.m("ADD", G.m("MULTIPLY", G.m("MULTIPLY", G.m("ABSOLUTE", G.m("ADD", xn, yn)), 1.4, clamp=True), 0.65), 0.35)
    glow = G.m("MULTIPLY", mask, G.m("ADD", G.m("MULTIPLY", wave, 0.30), G.m("MULTIPLY", tw, 0.55)))
    lift = G.m("ADD", G.m("MULTIPLY", wave, 0.06), G.m("MULTIPLY", tw, 0.05))           # tiles rise with the wave
    oi = G.node("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = template                                        # Object Info node, not a modifier input
    inst = G.node("GeometryNodeInstanceOnPoints")
    G.L(G.gi.outputs[0], inst.inputs["Points"])
    G.L(oi.outputs["Geometry"], inst.inputs["Instance"])
    geo = G.store(inst.outputs[0], "glow", glow, domain="INSTANCE")
    tr = G.node("GeometryNodeTranslateInstances")
    G.L(geo, tr.inputs["Instances"])
    G.L(G.xyz(0.0, 0.0, lift), tr.inputs["Translation"])
    return G.out(tr.outputs[0])


# ------------------------------------------------------------------ ribbons (glowing tubes)
RIBBONS = [  # baseline, slope, amp1, freq1, k1, amp2, freq2, k2, k3, phase, strength   (2D original, pixels)
    (0.60, -0.30, 70, 0.9, 1, 34, 2.3, -2, 1, 0.0, 1.00),
    (0.66, -0.26, 90, 0.7, -1, 28, 1.9, 3, -1, 1.7, 0.80),
    (0.55, -0.34, 55, 1.2, 2, 22, 2.8, -1, 1, 3.1, 0.65),
    (0.72, -0.22, 110, 0.6, 1, 40, 1.5, 2, -1, 4.4, 0.55),
    (0.50, -0.38, 45, 1.5, -2, 18, 3.3, 1, 2, 5.2, 0.45),
]
RIB_Z = float(os.environ.get("REACTOR_RIB_Z", "0.55"))
RIB_PTS = 320


def ribbon_points():
    cols = {k: [] for k in ("co", "edges", "a1", "p1", "k1", "a2", "p2", "k2", "a3", "p3", "k3", "az", "pz", "kz",
                            "pp", "kp", "bright", "rad", "core")}
    H = 1440
    for (b, sl, a1, f1, k1, a2, f2, k2, k3, ph, st) in RIBBONS:
        for s in range(4):
            o = s * 0.32
            start = len(cols["co"])
            for i in range(RIB_PTS):
                xs = -0.12 + 1.24 * i / (RIB_PTS - 1)
                base_px = H * (b + sl * (xs - 0.5))
                y = Y_MID - (base_px - H / 2) * PX * FY
                cols["co"].append(((xs - 0.5) * WW, y, RIB_Z + 0.09 * s))
                if i:
                    cols["edges"].append((start + i - 1, start + i))
                sy = -PX * FY                                                # screen-down px -> floor y
                cols["a1"].append(sy * a1 * (1 - 0.07 * s)); cols["p1"].append(TAU * f1 * xs + ph + o); cols["k1"].append(k1)
                cols["a2"].append(sy * a2); cols["p2"].append(TAU * f2 * xs + ph * 1.3 + o * 1.5); cols["k2"].append(k2)
                cols["a3"].append(sy * 30); cols["p3"].append(ph); cols["k3"].append(k3)
                cols["az"].append(0.22); cols["pz"].append(TAU * 0.7 * xs + ph + o * 0.8); cols["kz"].append(k1 or 1)
                cols["pp"].append(TAU * 1.5 * xs + ph); cols["kp"].append(2 * (k1 or 1))
                cols["bright"].append(st * (1.0 if s == 0 else 0.42))
                cols["rad"].append(0.016 if s == 0 else 0.0075)
                cols["core"].append(1.0 if s == 0 else 0.0)
    return cols


def ribbons_group(mat):
    G = GN("Ribbons")
    x, y, z = G.pos()
    ny = G.m("ADD", G.m("ADD", y, G.wave("a1", "p1", "k1")), G.m("ADD", G.wave("a2", "p2", "k2"), G.wave("a3", "p3", "k3")))
    nz = G.m("ADD", z, G.wave("az", "pz", "kz"))
    pulse = G.m("ADD", G.m("MULTIPLY", G.m("COSINE", G.m("SUBTRACT", G.a("pp"), G.m("MULTIPLY", G.a("kp"), G.th))), 0.45), 0.55)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(x, ny, nz), sp.inputs["Position"])
    geo = G.store(sp.outputs[0], "glow", G.m("MULTIPLY", G.a("bright"), pulse))
    geo = G.store(geo, "hot", G.m("MULTIPLY", G.a("core"), pulse))
    m2c = G.node("GeometryNodeMeshToCurve")
    G.L(geo, m2c.inputs["Mesh"])
    prof = G.node("GeometryNodeCurvePrimitiveCircle", Resolution=10, Radius=1.0)
    c2m = G.node("GeometryNodeCurveToMesh")
    G.L(m2c.outputs[0], c2m.inputs["Curve"])
    G.L(G.a("rad"), c2m.inputs["Scale"])                                   # Blender 5: the tube width is Scale
    G.L(prof.outputs["Curve"], c2m.inputs["Profile Curve"])
    if "Fill Caps" in c2m.inputs:
        c2m.inputs["Fill Caps"].default_value = True
    sm = G.node("GeometryNodeSetShadeSmooth")
    G.L(c2m.outputs[0], sm.inputs[0])
    return G.out(G.material(sm.outputs[0], mat))


# ------------------------------------------------------------------ embers (rising sparks)
EMB_YLO, EMB_SPAN = Y_RANGE[0], Y_RANGE[1] - Y_RANGE[0]


def ember_points():
    rnd = random.Random(11)
    cols = {k: [] for k in ("co", "y0", "laps", "sa", "sk", "ph", "sz", "br", "tk")}
    for _ in range(190):
        y0 = rnd.random()
        depth = EMB_YLO + y0 * EMB_SPAN
        half = WW / 2 * (1 + max(0.0, depth - Y_MID) * 0.06) + 0.6                  # wider further away
        cols["co"].append((rnd.uniform(-half, half), 0.0, rnd.uniform(0.15, 1.6)))
        cols["y0"].append(y0)
        cols["laps"].append(rnd.randint(1, 2))
        cols["sa"].append(rnd.uniform(0.05, 0.35))
        cols["sk"].append(rnd.randint(1, 3))
        cols["ph"].append(rnd.random() * TAU)
        cols["sz"].append(rnd.uniform(0.8, 2.2))
        cols["br"].append(rnd.uniform(0.4, 1.0))
        cols["tk"].append(rnd.randint(2, 6))
    return cols


def embers_group(mat):
    G = GN("Embers")
    x, _, z = G.pos()
    fr = G.m("FRACT", G.m("ADD", G.a("y0"), G.m("MULTIPLY", G.a("laps"), G.f)))         # whole laps per loop
    ny = G.m("ADD", EMB_YLO, G.m("MULTIPLY", fr, EMB_SPAN))
    nx = G.m("ADD", x, G.wave("sa", "ph", "sk"))
    nz = G.m("ADD", z, G.m("MULTIPLY", fr, 0.8))                                          # drifting up off the tiles
    fade = G.m("MULTIPLY", G.m("MINIMUM", fr, G.m("SUBTRACT", 1.0, fr)), EMB_SPAN / 1.2, clamp=True)
    tw = G.m("ADD", 0.35, G.m("MULTIPLY", 0.65, G.m("POWER", G.m("ADD", 0.5, G.m("MULTIPLY", 0.5, G.m(
        "COSINE", G.m("ADD", G.m("MULTIPLY", G.a("tk"), G.th), G.a("ph"))))), 2.0)))
    glow = G.m("MULTIPLY", G.m("MULTIPLY", G.a("br"), fade), tw)
    sp = G.node("GeometryNodeSetPosition")
    G.L(G.gi.outputs[0], sp.inputs["Geometry"])
    G.L(G.xyz(nx, ny, nz), sp.inputs["Position"])
    ball = G.node("GeometryNodeMeshIcoSphere", Radius=0.011, Subdivisions=2)
    inst = G.node("GeometryNodeInstanceOnPoints")
    G.L(sp.outputs[0], inst.inputs["Points"])
    G.L(G.material(ball.outputs["Mesh"], mat), inst.inputs["Instance"])
    G.L(G.m("MULTIPLY", G.a("sz"), G.m("ADD", 0.3, G.m("MULTIPLY", 0.7, fade))), inst.inputs["Scale"])
    geo = G.store(inst.outputs[0], "glow", glow, domain="INSTANCE")
    return G.out(geo)


# ------------------------------------------------------------------ light, world, compositor
def area_light(name, colour, energy, size, loc):
    d = bpy.data.lights.new(name, "AREA")
    d.energy, d.size, d.color = energy, size, colour
    o = bpy.data.objects.new(name, d)
    bpy.context.collection.objects.link(o)
    o.location = loc
    return o


def lights():
    g = lin(GREEN)[:3]
    r = lin(RED_HI)[:3]
    k = float(os.environ.get("REACTOR_LIGHT", "1.0"))
    gl = area_light("GreenGlow", g, 25 * k, 7.0, (-5.0, 5.5, 3.5))
    B.theta_driver(gl, "location", "-5.0 + 1.6*cos(t)", 0)
    B.theta_driver(gl, "location", "5.5 + 1.2*sin(2*t)", 1)
    rl = area_light("RedGlow", r, 20 * k, 7.0, (5.5, -1.0, 3.5))
    B.theta_driver(rl, "location", "5.5 + 1.4*cos(t + 2.2)", 0)
    B.theta_driver(rl, "location", "-1.0 + 1.4*sin(t + 1.0)", 1)
    key = area_light("Key", (0.85, 0.9, 1.0), 20 * k, 18.0, (0.0, 14.0, 16.0))         # broad sheen on the bevels
    key.rotation_euler = (math.radians(-40), 0, 0)


def world():
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = lin(BG_0)
    bg.inputs["Strength"].default_value = 0.3


def compositor():
    s = bpy.context.scene
    ng = bpy.data.node_groups.new("ReactorComp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 0.9
    gl.inputs["Strength"].default_value = float(os.environ.get("REACTOR_BLOOM", "0.6"))
    gl.inputs["Size"].default_value = 0.65
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs[0], out.inputs[0])
    s.compositing_node_group = ng
    s.render.use_compositing = True


def floor_plane():
    me = bpy.data.meshes.new("Seams")
    me.from_pydata([(X_RANGE[0] - 2, Y_RANGE[0] - 2, -0.06), (X_RANGE[1] + 2, Y_RANGE[0] - 2, -0.06),
                    (X_RANGE[1] + 2, Y_RANGE[1] + 2, -0.06), (X_RANGE[0] - 2, Y_RANGE[1] + 2, -0.06)], [], [(0, 1, 2, 3)])
    me.materials.append(floor_material())
    o = bpy.data.objects.new("Seams", me)
    bpy.context.collection.objects.link(o)


def build(res):
    B.clear()
    B.camera(CAM_LOC, (CAM_PITCH, 0, 0), lens=LENS, clip_end=200)        # the only operator: before any GN
    B.render_settings(res, engine="CYCLES", samples=int(os.environ.get("REACTOR_SAMPLES", "96")), exposure=0.0,
                      look="AgX - Medium High Contrast", motion_blur=True)
    bpy.context.scene.render.motion_blur_shutter = 0.5
    world()
    lights()
    compositor()
    if "floor" in PARTS:
        floor_plane()
    if "tiles" in PARTS:
        t = tile_template()
        o = point_cloud("HexField", hex_centres())
        o.modifiers.new("Tiles", "NODES").node_group = tiles_group(t)
    if "ribbons" in PARTS:
        o = point_cloud("Ribbons", ribbon_points())
        o.modifiers.new("Tubes", "NODES").node_group = ribbons_group(glow_material("ReactorTube", 9.0, white_attr="hot"))
    if "embers" in PARTS:
        o = point_cloud("Embers", ember_points())
        o.modifiers.new("Sparks", "NODES").node_group = embers_group(glow_material("ReactorSpark", 40.0))


if __name__ == "__main__":
    B.main(build)
