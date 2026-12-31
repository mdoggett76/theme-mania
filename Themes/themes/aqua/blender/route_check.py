"""Route check for the Aqua scene: does any creature pass through the reef, the rocks, the sand or another creature?

    blender -b build/aqua/blender/aqua_scene.blend -y --python themes/aqua/blender/route_check.py -- [step] [first] [last]

Steps through the loop (every `step` frames, default 5). The reef (rocks, corals, fans, sponges, anemone, kelp) and the
seabed are one static BVH tree; each creature's evaluated surface is sampled (about 800 points) and tested against it.
Creatures are also tested against each other (bounding spheres first, BVH only when they are close).
Prints one line per creature and obstacle with the frames it touches and whether that happens on screen.
"""
import re
import sys
from collections import defaultdict

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
STEP = int(argv[0]) if argv else 5
FIRST = int(argv[1]) if len(argv) > 1 else 0
LAST = int(argv[2]) if len(argv) > 2 else 1799
TOUCH = 0.015                     # metres: closer than this counts as touching

scene = bpy.context.scene
cam = scene.camera
REEF = re.compile(r"^(Icosphere|Cylinder|Sphere|Torus|fan|staghorn|stalk|blade|kelp|tentacle)(\.\d+)?$")
FISH = re.compile(r"^(shark|parrot|tang|angel|butterfly|idol|wrasse|yellowtang|grouper|clownh|damselh)\d+$")


def base(name):
    return re.sub(r"[\d.]+$", "", name)


def world_tris(objs, dg, owners=None):
    verts, polys = [], []
    for o in objs:
        ev = o.evaluated_get(dg)
        try:
            me = ev.to_mesh()
        except RuntimeError:
            continue
        if me is None:
            continue
        mw = ev.matrix_world
        off = len(verts)
        me.calc_loop_triangles()
        verts.extend(mw @ v.co for v in me.vertices)
        polys.extend(tuple(off + i for i in t.vertices) for t in me.loop_triangles)
        if owners is not None:
            owners.extend([base(o.name)] * len(me.loop_triangles))
        ev.to_mesh_clear()
    return verts, polys


def sample_points(o, dg, n=800):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ev.matrix_world
    k = max(1, len(me.vertices) // n)
    pts = [mw @ me.vertices[i].co for i in range(0, len(me.vertices), k)]
    ev.to_mesh_clear()
    return pts


def touching(bvh, p):
    """the index of the triangle p is inside or touching, else None"""
    hit = bvh.find_nearest(p)
    if hit[0] is None:
        return None
    loc, nrm, idx, dist = hit
    if dist < TOUCH:
        return idx
    return idx if dist < 0.5 and (p - loc).dot(nrm) < 0 and crossings(bvh, p) % 2 == 1 else None


def crossings(bvh, p):
    """surfaces crossed by a ray straight up from p: odd means p is inside a closed shape (the nearest-normal test
    alone is fooled near thin fins, fan blades and branch tips)"""
    n, o, up = 0, p.copy(), Vector((0, 0, 1))
    while n < 60:
        hit = bvh.ray_cast(o, up)
        if hit[0] is None:
            break
        n += 1
        o = hit[0] + up * 1e-4
    return n


def inside_or_touching(bvh, p):
    return touching(bvh, p) is not None


def on_screen(p):
    """in the frame and not hidden behind the reef"""
    c = world_to_camera_view(scene, cam, p)
    if not (0 <= c.x <= 1 and 0 <= c.y <= 1 and c.z > 0):
        return False
    o = cam.matrix_world.translation
    d = p - o
    hit = reef_bvh.ray_cast(o, d.normalized(), d.length - 0.08)
    return hit[0] is None


dg = bpy.context.evaluated_depsgraph_get()
scene.frame_set(FIRST)
reef_objs = [o for o in scene.objects if REEF.match(o.name) and o.type in {"MESH", "CURVE"}]
reef_owner = []
rv, rp = world_tris(reef_objs, dg, reef_owner)
reef_bvh = BVHTree.FromPolygons(rv, rp)
bed = scene.objects["Seabed"]
bv, bp = world_tris([bed], dg)
bed_bvh = BVHTree.FromPolygons(bv, bp)
print(f"reef: {len(reef_objs)} objects, {len(rp)} triangles", flush=True)

movers = {}                                   # label -> list of mesh objects that make it up
for o in scene.objects:
    if FISH.match(o.name) or o.name == "Manta":
        movers[o.name] = [o]
    elif re.match(r"^Jelly\d$", o.name):
        movers[o.name] = [o] + [c for c in o.children_recursive if c.type == "MESH"]
turtle = scene.objects.get("Turtle")
if turtle:
    movers["Turtle"] = [c for c in turtle.children_recursive if c.type == "MESH"]

hits = defaultdict(list)                      # (mover, obstacle) -> [(frame, visible)]
for f in range(FIRST, LAST + 1, STEP):
    scene.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    pts = {lab: [p for o in objs for p in sample_points(o, dg, 800 // len(objs) + 60)] for lab, objs in movers.items()}
    for lab, ps in pts.items():
        by_kind = defaultdict(list)
        for p in ps:
            t = touching(reef_bvh, p)
            if t is not None:
                by_kind[reef_owner[t]].append(p)
        for kind, r in by_kind.items():
            hits[(lab, kind)].append((f, any(on_screen(p) for p in r)))
        b = [p for p in ps if inside_or_touching(bed_bvh, p)]
        if b:
            hits[(lab, "sand")].append((f, any(on_screen(p) for p in b)))
    # creature against creature: bounding spheres, then a BVH of the bigger one
    spheres = {}
    for lab, ps in pts.items():
        c = sum(ps, Vector()) / len(ps)
        spheres[lab] = (c, max((p - c).length for p in ps))
    labs = sorted(pts)
    for i, a in enumerate(labs):
        for b in labs[i + 1:]:
            (ca, ra), (cb, rb) = spheres[a], spheres[b]
            if (ca - cb).length > ra + rb:
                continue
            big, small = (a, b) if ra >= rb else (b, a)
            tv, tp = world_tris(movers[big], dg)
            bt = BVHTree.FromPolygons(tv, tp)
            touch = [p for p in pts[small] if inside_or_touching(bt, p)]
            if touch:
                hits[(small, big)].append((f, any(on_screen(p) for p in touch)))
    if f % 100 < STEP:
        print(f"frame {f} checked, {len(hits)} problem pairs so far", flush=True)


def ranges(frames):
    out, start, prev = [], None, None
    for fr in frames:
        if start is None:
            start = prev = fr
        elif fr - prev <= STEP:
            prev = fr
        else:
            out.append((start, prev))
            start = prev = fr
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


print("RESULT ---------------------------------------------")
if not hits:
    print("RESULT no creature touches the reef, the sand or another creature")
for (lab, what), lst in sorted(hits.items()):
    vis = [fr for fr, v in lst if v]
    print(f"RESULT {lab:12s} x {what:12s} frames {ranges([fr for fr, _ in lst])}"
          f"  | on screen: {ranges(vis) if vis else 'no'}")
