"""The full jungle scene (metres). The camera stands on the forest floor looking into the jungle (+Y).

Depth layers:
  foreground (1-6 m)    big leaves framing the corners, a mossy fallen log, leaf litter on the ground
  trail (14-18 m)       an open animal trail crossing the frame left to right: the elephant / tiger walk here
  midground (6-40 m)    buttressed trees, palms, bananas, heliconia, monstera, ferns, mossy rocks, a root bank
  deep (40-180 m)       rows of rainforest trees fading into mist
  mist                  a volume over the whole set, lit by a sun low behind the canopy (light shafts)

Downloaded Poly Haven models (CC0) are appended as data only (objects, meshes, materials, images): no scripts,
and any drivers on them are stripped. Rocks, log and root bank are darkened to look wet in the scene's materials;
the downloaded files are never changed.
"""
import math
import os
import random

import bpy
from mathutils import Vector, noise

import bltools as B
import plants as P

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ASSETS = os.path.join(LIB, "shared", "assets", "jungle", "plants")

TRAIL_Y = 16.0          # centre line of the animal trail
TRAIL_HALF = 2.2
Z = Vector((0, 0, 1))


# ------------------------------------------------------------------ terrain
def ground_h(x, y):
    """ground height: gentle undulation, flat along the trail, rising slowly into the distance"""
    h = 0.45 * noise.noise(Vector((x * 0.07, y * 0.07, 0.5))) + 0.12 * noise.noise(Vector((x * 0.3, y * 0.3, 2.0)))
    flat = min(1.0, abs(y - TRAIL_Y) / 5.0)
    rise = max(0.0, y - 40) * 0.05
    return h * (0.35 + 0.65 * flat) + rise


def in_trail(x, y, pad=0.0):
    return abs(y - TRAIL_Y) < TRAIL_HALF + pad


def visible(x, y, margin=4.0):
    """roughly inside the camera's view (26 mm lens looking +Y from the origin)"""
    return y > 0.5 and abs(x) < y * 0.72 + margin


def terrain(M):
    import bmesh
    bm = bmesh.new()
    xs = [-140 + 280 * i / 140 for i in range(141)]
    ys = [-12 + 260 * (j / 150) ** 1.6 for j in range(151)]           # denser near the camera
    V = {}
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            V[i, j] = bm.verts.new((x, y, ground_h(x, y)))
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            bm.faces.new((V[i, j], V[i + 1, j], V[i + 1, j + 1], V[i, j + 1]))
    me = bpy.data.meshes.new("Ground")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    g = bpy.data.objects.new("Ground", me)
    bpy.context.scene.collection.objects.link(g)
    g.data.materials.append(floor_material())
    return g


def floor_material():
    """leaf litter: cells of dead leaves in browns / ochres, dark damp soil between, a trodden bare trail"""
    m, nt = B.node_mat("ForestFloorLitter")
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    warp = P.S.node(nt, "ShaderNodeTexNoise", Scale=1.2, Detail=4.0)       # break up the cell grid
    nt.links.new(tc.outputs["Object"], warp.inputs["Vector"])
    wv = nt.nodes.new("ShaderNodeVectorMath")
    wv.operation = "MULTIPLY_ADD"
    nt.links.new(warp.outputs["Color"], wv.inputs[0])
    wv.inputs[1].default_value = (0.35, 0.35, 0.35)
    nt.links.new(tc.outputs["Object"], wv.inputs[2])
    vo = P.S.node(nt, "ShaderNodeTexVoronoi", Scale=8.0)
    vo.inputs["Randomness"].default_value = 1.0
    nt.links.new(wv.outputs["Vector"], vo.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vo.outputs["Color"], sep.inputs["Color"])
    col = P._mix(nt, sep.outputs[0], (0.07, 0.04, 0.018), (0.19, 0.11, 0.045))
    col = P._mix(nt, P._range(nt, sep.outputs[1], 0.8, 0.95), col, (0.3, 0.26, 0.12))           # a few pale leaves
    col = P._mix(nt, P._range(nt, sep.outputs[2], 0.85, 0.97), col, (0.07, 0.1, 0.03))          # a few green ones
    edge = P.S.node(nt, "ShaderNodeTexVoronoi", Scale=8.0)
    edge.feature = "DISTANCE_TO_EDGE"
    edge.inputs["Randomness"].default_value = 1.0
    nt.links.new(wv.outputs["Vector"], edge.inputs["Vector"])
    gaps = P._math(nt, "MULTIPLY", P._range(nt, edge.outputs["Distance"], 0.04, 0.0), 0.6)
    col = P._mix(nt, gaps, col, (0.025, 0.017, 0.01))                                         # damp soil showing
    n = P.S.node(nt, "ShaderNodeTexNoise", Scale=0.15, Detail=6.0)
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    col = P._mix(nt, P._math(nt, "MULTIPLY", P._range(nt, n.outputs["Fac"], 0.4, 0.7), 0.6), col, (0.03, 0.025, 0.015))
    sx = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sx.inputs["Vector"])
    tn = P.S.node(nt, "ShaderNodeTexNoise", Scale=0.6, Detail=4.0)
    nt.links.new(tc.outputs["Object"], tn.inputs["Vector"])
    dy = P._math(nt, "ADD", P._math(nt, "ABSOLUTE", P._math(nt, "SUBTRACT", sx.outputs["Y"], TRAIL_Y)),
                 P._math(nt, "MULTIPLY", tn.outputs["Fac"], 1.4))
    trail = P._math(nt, "MULTIPLY", P._range(nt, dy, 2.1, 1.0), 0.85)
    col = P._mix(nt, trail, col, (0.075, 0.05, 0.03))                                         # bare trodden earth
    nt.links.new(col, p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.8
    h = P._math(nt, "ADD", P._math(nt, "MULTIPLY", edge.outputs["Distance"], 1.0), n.outputs["Fac"])
    bump = P.S.node(nt, "ShaderNodeBump", Strength=0.7, Distance=0.04)
    nt.links.new(h, bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def dead_leaves(count, rnd):
    """real fallen leaves lying near the camera, where the ground texture alone would look flat"""
    mats = [P.leaf_mat(f"DeadLeaf{i}", d, l, veins=8, rough=0.75, coat=0.0, glow=0.15) for i, (d, l) in enumerate((
        ((0.16, 0.08, 0.03), (0.3, 0.16, 0.06)), ((0.22, 0.15, 0.05), (0.4, 0.28, 0.1)), ((0.08, 0.05, 0.025), (0.15, 0.1, 0.05))))]
    meshes = []
    for k in range(6):
        L = rnd.uniform(0.08, 0.22)
        me = P.leaf_mesh("DeadLeaf", L, L * rnd.uniform(0.35, 0.55), lambda u: math.sin(math.pi * u) ** 0.7, 12, 6,
                         fold=0.1, droop=-0.1, curl=0.25, seed=k)
        me.materials.append(mats[k % 3])
        meshes.append(me)
    for k in range(count):
        y = 0.6 + 15 * rnd.random() ** 1.3
        x = rnd.uniform(-1, 1) * (y * 0.72 + 1)
        o = bpy.data.objects.new("DeadLeaf", rnd.choice(meshes))
        bpy.context.scene.collection.objects.link(o)
        o.location = (x, y, ground_h(x, y) + 0.012)
        o.rotation_euler = (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), rnd.uniform(0, 6.283))
        s = rnd.uniform(0.8, 1.3)
        o.scale = (s, s, s)


# ------------------------------------------------------------------ downloaded models
def load_assets():
    """append every object from the Poly Haven .blend files into a hidden library; returns {kind: [objects]}"""
    lib = {}
    for kind in sorted(os.listdir(ASSETS)):
        d = os.path.join(ASSETS, kind)
        blends = [f for f in os.listdir(d) if f.endswith(".blend")]
        if not blends:
            continue
        with bpy.data.libraries.load(os.path.join(d, blends[0]), link=False) as (src, dst):
            dst.objects = list(src.objects)                           # objects only: no text blocks / scripts
        objs = [o for o in dst.objects if o is not None]
        for o in objs:
            for idb in (o, o.data):
                if idb is not None and getattr(idb, "animation_data", None):
                    idb.animation_data_clear()
        lib[kind] = objs
    for me in bpy.data.materials:                                     # no drivers inside the appended shaders either
        if me.node_tree and me.node_tree.animation_data:
            me.node_tree.animation_data_clear()
    for kind in ("rock_moss_set_01", "dead_tree_trunk_02", "root_cluster_01"):
        for o in lib.get(kind, []):
            for slot in o.material_slots:
                if slot.material and not slot.material.get("wet"):
                    wet(slot.material)
    for o in lib.get("calathea_orbifolia_01", []):          # its glossy leaves flare white in the sunbeam: make them satin
        for slot in o.material_slots:
            if slot.material and not slot.material.get("satin"):
                satin(slot.material)
    return lib


def satin(m, floor=0.6, spec=0.25):
    """raise a material's roughness to at least `floor` and soften its specular, so a leaf can't flash white"""
    m["satin"] = 1
    nt = m.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not p:
        return
    r = p.inputs["Roughness"]
    if r.is_linked:
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "MAXIMUM"
        mx.inputs[1].default_value = floor
        nt.links.new(r.links[0].from_socket, mx.inputs[0])
        nt.links.new(mx.outputs[0], r)
    else:
        r.default_value = max(r.default_value, floor)
    if "Specular IOR Level" in p.inputs:
        p.inputs["Specular IOR Level"].default_value = spec


def wet(m):
    """darken / green a scanned material and make it a little shinier: a rainforest is wet"""
    m["wet"] = 1
    nt = m.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not p:
        return
    bc = p.inputs["Base Color"]
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    mul.inputs[7].default_value = (0.6, 0.66, 0.5, 1)
    if bc.is_linked:
        nt.links.new(bc.links[0].from_socket, mul.inputs[6])
    else:
        mul.inputs[6].default_value = bc.default_value
    nt.links.new(mul.outputs[2], bc)
    r = p.inputs["Roughness"]
    if not r.is_linked:
        r.default_value = r.default_value * 0.75


def instance(src, loc, rot_z=0.0, scale=1.0, name=None):
    o = bpy.data.objects.new(name or src.name, src.data)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    o.scale = (scale,) * 3
    return o


def hide_library(lib):
    for objs in lib.values():
        for o in objs:
            if o.name in bpy.context.scene.collection.objects:
                bpy.context.scene.collection.objects.unlink(o)


# ------------------------------------------------------------------ scatter
class Spots:
    """keeps placed things apart"""
    def __init__(self):
        self.taken = []

    def free(self, x, y, r):
        return all((x - a) ** 2 + (y - b) ** 2 > (r + c) ** 2 for a, b, c in self.taken)

    def add(self, x, y, r):
        self.taken.append((x, y, r))


def in_window(x, y):
    """the clear view from the camera to the trail, kept free of tall plants"""
    return y < TRAIL_Y + 1 and abs(x) < 0.38 * y + 1.2


def pick(rnd, spots, r, ymin, ymax, trail_pad=0.0, margin=4.0, tries=60, power=1.0):
    for _ in range(tries):
        y = ymin + (ymax - ymin) * rnd.random() ** power
        x = rnd.uniform(-1, 1) * (y * 0.72 + margin)
        if in_trail(x, y, trail_pad) or in_window(x, y) or not spots.free(x, y, r):
            continue
        spots.add(x, y, r)
        return x, y
    return None


def gp(x, y, sink=0.05):
    return Vector((x, y, ground_h(x, y) - sink))


# ------------------------------------------------------------------ the scene
def build_jungle():
    rnd = random.Random(11)
    M = P.materials()
    terrain(M)
    lib = load_assets()
    spots = Spots()
    # --- hero trees: one big trunk framing the left, two behind the trail, one right
    for (x, y, h, R, s) in ((-8.5, 9.0, 34, 0.95, 21), (5.5, 24.0, 32, 0.85, 22), (-6.0, 30.0, 30, 0.8, 23), (15.0, 21.0, 28, 0.75, 24)):
        P.jungle_tree(gp(x, y), h, R, seed=s, M=M, leaf_count=4500, vines=5)
        spots.add(x, y, R * 4)
    # --- understory trees: crowns visible in the frame
    for k in range(9):
        at = pick(rnd, spots, 2.5, 22, 48, trail_pad=1.0)
        if at:
            P.jungle_tree(gp(*at), rnd.uniform(10, 17), rnd.uniform(0.22, 0.35), seed=100 + k, M=M, roots=rnd.choice((0, 3, 4)),
                          leaf_count=1800, vines=rnd.choice((0, 1, 2)), epiphytes=rnd.random() < 0.5)
    # --- deep forest: rows fading into the mist
    for k in range(42):
        at = pick(rnd, spots, 4.0, 45, 170, margin=20)
        if at:
            P.jungle_tree(gp(*at), rnd.uniform(24, 40), rnd.uniform(0.6, 1.0), seed=200 + k, M=M, roots=rnd.choice((3, 4, 5)),
                          leaf_count=2200, vines=rnd.choice((0, 2)), epiphytes=False)
    # --- palms
    for k in range(7):
        at = pick(rnd, spots, 1.5, 10, 60, trail_pad=0.8)
        if at:
            P.palm(gp(*at), rnd.uniform(6, 11), seed=300 + k, M=M)
    # --- bananas and heliconia beside the trail
    for k in range(5):
        at = pick(rnd, spots, 1.6, 7, 32, trail_pad=0.6)
        if at:
            P.banana(gp(*at), rnd.uniform(3.5, 5.0), seed=400 + k, M=M)
    for k in range(7):
        at = pick(rnd, spots, 0.8, 5, 30, trail_pad=0.3)
        if at:
            P.heliconia(gp(*at), seed=500 + k, M=M)
    for k in range(9):
        at = pick(rnd, spots, 0.9, 4, 30, trail_pad=0.3)
        if at:
            P.monstera(gp(*at), rnd.uniform(1.0, 1.6), seed=600 + k, M=M)
    # --- foreground framing: a big monstera bottom-left, heliconia and banana leaves bottom-right
    P.monstera(gp(-4.6, 6.5), 1.5, seed=650, M=M)
    anth = sorted(lib["anthurium_botany_01"], key=lambda o: -o.dimensions.x)
    instance(anth[0], gp(-2.3, 2.6, 0.02), 0.6, 2.6, "Anthurium")                     # big glossy leaves, bottom left
    instance(lib["fern_02"][2], gp(-1.6, 1.9, 0.02), 2.0, 1.8, "Fern")
    P.heliconia(gp(3.0, 3.6), seed=651, stems=5, flowers=3, M=M)
    P.banana(gp(4.6, 6.2), 4.2, seed=652, M=M)
    # --- downloaded models
    log = lib["dead_tree_trunk_02"]
    instance(next(o for o in log if o.name.endswith("LOD0")), gp(2.2, 8.5, 0.15), math.radians(-25), 1.6, "FallenLog")
    instance(next(o for o in log if o.name.endswith("LOD1")), gp(-12, 26, 0.15), math.radians(60), 1.8, "FallenLog2")
    rocks = lib["rock_moss_set_01"]
    for (x, y, k, s) in ((7.5, 12.5, 0, 0.8), (9.0, 13.0, 3, 0.6), (-5.0, 19.5, 1, 0.9), (12, 34, 4, 1.2)):
        instance(rocks[k], gp(x, y, 0.2), rnd.uniform(0, 6.283), s, "MossRock")
        spots.add(x, y, 1.6 * s)
    instance(lib["root_cluster_01"][0], gp(9.5, 23.0, 0.5), math.radians(200), 1.2, "RootBank")
    pach = {o.name.rsplit("_", 1)[-1]: [] for o in lib["pachira_aquatica_01"]}
    for o in lib["pachira_aquatica_01"]:
        pach[o.name.rsplit("_", 1)[-1]].append(o)
    for k in range(14):
        at = pick(rnd, spots, 0.8, 6, 45, trail_pad=0.4)
        if at:
            v = rnd.choice(list(pach))
            s, rz = rnd.uniform(1.4, 2.4), rnd.uniform(0, 6.283)
            for o in pach[v]:
                instance(o, gp(*at), rz, s)
    ground_plants = lib["fern_02"] * 3 + lib["calathea_orbifolia_01"] + lib["anthurium_botany_01"]
    for k in range(1100):
        y = 1.5 + 60 * rnd.random() ** 1.35
        x = rnd.uniform(-1, 1) * (y * 0.72 + 3)
        if in_trail(x, y, -0.6 if rnd.random() < 0.3 else 0.3):
            continue
        src = rnd.choice(ground_plants)
        big = 2.2 if "fern" in src.name else 1.8
        if in_window(x, y):                                               # only low growth in the view to the trail
            big = 1.3
        instance(src, gp(x, y, 0.02), rnd.uniform(0, 6.283), rnd.uniform(1.2, big))
    hide_library(lib)
    dead_leaves(3000, rnd)
    lianas(rnd, M)
    sky_and_mist()
    return M


def lianas(rnd, M):
    """extra vines hanging into the frame from out-of-shot canopy"""
    for k in range(10):
        y = rnd.uniform(6, 30)
        x = rnd.uniform(-1, 1) * (y * 0.6)
        if in_trail(x, y, 0.5):
            continue
        top = Vector((x, y, ground_h(x, y) + rnd.uniform(14, 22)))
        P.liana(top, top.z - ground_h(x, y) - rnd.uniform(0.5, 6), seed=700 + k, thick=rnd.uniform(0.015, 0.04), M=M)


def sky_and_mist():
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(-52), 0, math.radians(32)))   # low, behind the canopy
    sun = bpy.context.object
    sun.name = "Sun"
    sun.data.energy, sun.data.color, sun.data.angle = 8.0, (1.0, 0.88, 0.68), math.radians(1.2)
    w = bpy.data.worlds.new("JungleSky")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.42, 0.52, 0.42, 1)
    bg.inputs["Strength"].default_value = 1.7
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 110, 30))
    v = bpy.context.object
    v.name = "Mist"
    v.scale = (300, 250, 60)
    m, nt = B.node_mat("Mist")
    out = nt.nodes["Material Output"]
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (0.78, 0.86, 0.76, 1)
    pv.inputs["Density"].default_value = float(os.environ.get("JUNGLE_MIST", "0.012"))
    pv.inputs["Anisotropy"].default_value = 0.55
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    v.data.materials.append(m)
    v.visible_shadow = False
