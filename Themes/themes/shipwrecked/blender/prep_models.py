"""Turn the downloaded Shipwrecked models (untrusted) into clean, cached data for the backdrop scene.

Run in its own Blender process, scripts disabled (scene.py does this when a cached file is missing):
    blender -b --factory-startup --disable-autoexec --python prep_models.py -- <kind> <out.blend>

kinds:
  ship     "Aleksandr class archipelago frigate" by Museovirasto Museiverket Finnish Heritage Agency (CC BY 4.0), .glb.
           Joined into one mesh (materials kept) and wrecked: the foremast snapped off above the fighting top, the
           main topmast broken and fallen over the starboard side, the rigging that hung from the lost parts removed.
           Bow towards -y, deck about z = 2.5, keel z = -4 (model units = metres).
  palms    "Realistic Palm Tree 2 Free" by Next Spring (CC BY 4.0): a pack of palms, split into one mesh each
           ("palm2_<n>"), trunk base at the origin, real proportions, height 1 (the scene scales them).
  palm4    "Realistic Palm Tree 4 Free" by Next Spring (CC BY 4.0): one tall palm, base at the origin, height 1.
  plants   "Tropical Plants Pack M02P" by MozzarellaARC (CC BY 4.0): one mesh per plant ("plant_<name>"), base at
           the origin, metres. The artist's pale blue display arch is left out.
  dolphin  "Dolphin" by Alex_Pfe (CC BY 4.0): the skeleton, body, eyes and teeth with its swim action. The 544
           splash droplets are left out. Written as objects (armature + child meshes) and the action.
  cliff    Poly Haven "Coastal Cliff 01" (CC0), .blend opened as data only: the mesh and its material.

Only meshes, materials, images (packed), and for the dolphin its armature and action are written out.
"""
import os
import sys
from collections import deque

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "shared", "assets", "shipwrecked"))
MODELS = os.path.join(ASSETS, "models")
PH = os.path.join(ASSETS, "polyhaven")

FORE_Y, MAIN_Y, MIZZEN_Y = -12.7, 3.5, 16.0        # mast positions along the hull (found from the mast wood)
FORE_BREAK = 11.0                                   # foremast snapped above here
MAIN_BREAK = 15.0                                   # main topmast broken here and fallen to starboard (+x)
MAIN_FALL = 128.0                                   # degrees it has swung over the side (its tip reaches the sea)
RIG_REACH = 4.6                                     # half-length (y) of a mast's region: yards, tops and sails


def args():
    a = sys.argv[sys.argv.index("--") + 1:]
    return a[0], a[1]


def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.actions,
                 bpy.data.armatures, bpy.data.cameras, bpy.data.lights):
        for d in list(coll):
            coll.remove(d)


def gather(objs, dg):
    """world-space copy of the objects' evaluated meshes in one bmesh, materials merged into one list"""
    bm, mats = bmesh.new(), []
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
        me.transform(o.matrix_world)
        remap = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            remap.append(mats.index(m) if m else 0)
        for p in me.polygons:
            p.material_index = remap[p.material_index] if remap else 0
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    return bm, mats


def bounds(verts):
    lo = Vector([min(v.co[i] for v in verts) for i in range(3)])
    hi = Vector([max(v.co[i] for v in verts) for i in range(3)])
    return lo, hi


def islands(bm):
    """connected pieces of the mesh (faces sharing a vertex), as lists of faces"""
    bm.faces.ensure_lookup_table()
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        group, q = [], deque([f])
        seen.add(f.index)
        while q:
            g = q.popleft()
            group.append(g)
            for v in g.verts:
                for h in v.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        q.append(h)
        out.append(group)
    return out


# ------------------------------------------------------------------ the wreck
def ship():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "Ship", "aleksandr_class_archipelago_frigate.glb"))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather([o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons)], dg)
    flags = {i for i, m in enumerate(mats) if "Flag" in m.name}

    def in_fore(c):
        return c.z > FORE_BREAK and abs(c.y - FORE_Y) < RIG_REACH

    def in_main_top(c):
        return c.z > MAIN_BREAK and abs(c.y - MAIN_Y) < RIG_REACH

    pieces = islands(bm)
    drop, fall = [], []
    for faces in pieces:
        vs = {v for f in faces for v in f.verts}
        cs = [v.co for v in vs]
        lo = Vector([min(c[i] for c in cs) for i in range(3)])
        hi = Vector([max(c[i] for c in cs) for i in range(3)])
        n_fore = sum(1 for c in cs if in_fore(c))
        n_main = sum(1 for c in cs if in_main_top(c))
        if faces[0].material_index in flags:
            drop += faces                                   # no flags on a wreck
        elif n_fore and (n_fore > 0.5 * len(cs) or hi.z - lo.z > 6 or lo.z > FORE_BREAK - 1):
            drop += faces                                   # the lost foremast top, its yards, sails and the rigging to it
        elif n_main and lo.z > MAIN_BREAK - 1 and abs(lo.y - MAIN_Y) < RIG_REACH and abs(hi.y - MAIN_Y) < RIG_REACH:
            fall += faces                                   # wholly in the main top: falls with it
        elif n_main:
            drop += faces                                   # stays and shrouds from the main top to elsewhere: snapped away
    # a piece that straddles a break (the mast itself): cut its faces above the break
    dropped = set(drop) | set(fall)
    for f in bm.faces:
        if f in dropped:
            continue
        c = f.calc_center_median()
        if in_fore(c):
            drop.append(f)
        elif in_main_top(c):
            fall.append(f)
    # the fallen top swings over the starboard side about a hinge at the break
    hinge = Vector((0.13, MAIN_Y, MAIN_BREAK))
    rot = Matrix.Translation(hinge) @ Matrix.Rotation(-math_rad(MAIN_FALL), 4, "Y") @ Matrix.Rotation(math_rad(9), 4, "Z") @ Matrix.Translation(-hinge)
    fall_verts = {v for f in fall for v in f.verts}
    bmesh.ops.transform(bm, matrix=rot, verts=list(fall_verts))
    bmesh.ops.delete(bm, geom=list(set(drop) - set(fall)), context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    # whatever is left hanging in the air forward of the mainmast (fore sails and stays whose mast has gone)
    fall_set = set()
    loose = []
    for faces in islands(bm):
        cs = [v.co for f in faces for v in f.verts]
        lo_z = min(c.z for c in cs)
        cy = (min(c.y for c in cs) + max(c.y for c in cs)) / 2
        cx = (min(c.x for c in cs) + max(c.x for c in cs)) / 2
        hi_z = max(c.z for c in cs)
        if (lo_z > FORE_BREAK - 1.5 and cy < MAIN_Y - RIG_REACH and cx < 6) or \
           (lo_z > 8.0 and -20.0 < cy < -5.0 and hi_z - lo_z < 6.0):    # ratline scraps (not the bowsprit sails)
            loose += faces
    bmesh.ops.delete(bm, geom=loose, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    print(f"WRECK: loose pieces removed {len(loose)} faces")
    print(f"WRECK: pieces {len(pieces)}, dropped {len(set(drop))} faces, fallen {len(fall)} faces")
    return [("ship", bm, mats)]


def math_rad(d):
    import math
    return math.radians(d)


# ------------------------------------------------------------------ plants
def to_origin(bm, height_one=False):
    lo, hi = bounds(bm.verts)
    low = [v.co for v in bm.verts if v.co.z < lo.z + 0.03 * (hi.z - lo.z)]
    base = Vector((sum(p.x for p in low) / len(low), sum(p.y for p in low) / len(low), lo.z))
    s = 1 / (hi.z - lo.z) if height_one else 1.0
    bmesh.ops.transform(bm, matrix=Matrix.Scale(s, 4) @ Matrix.Translation(-base), verts=bm.verts)


def palms():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "palm2", "realistic_palm_tree_2_free.glb"))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    groups = {}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("M_Palm_P2_") and len(o.data.polygons):
            groups.setdefault(o.name.split("_")[3], []).append(o)
    out = []
    for n, objs in sorted(groups.items(), key=lambda kv: int(kv[0])):
        if not any("Trunk" in o.name for o in objs):
            continue
        # base = the trunk's lowest point, so a leaning palm's foot stays put
        bm, mats = gather(objs, dg)
        to_origin(bm, height_one=True)
        out.append((f"palm2_{n}", bm, mats))
    return out


def palm4():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "palm4", "realistic_palm_tree_4_free.glb"))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather([o for o in bpy.data.objects if o.type == "MESH"], dg)
    to_origin(bm, height_one=True)
    return [("palm4", bm, mats)]


def plants():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "plants", "tropical_plants_pack_m02p.glb"))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    groups = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or not len(o.data.polygons) or o.name.startswith("Circle"):
            continue
        top = o
        while top.parent and top.parent.name != "RootNode":
            top = top.parent
        key = top.name.replace("tree.00", "").split("SM_MZRa_")[-1].rstrip("0123456789").rstrip("_")
        key = top.name.split("SM_MZRa_")[-1]
        groups.setdefault(key, []).append(o)
    out = []
    for key, objs in sorted(groups.items()):
        bm, mats = gather(objs, dg)
        to_origin(bm)
        out.append((f"plant_{key}", bm, mats))
    return out


def cliff():
    path = os.path.join(PH, "coastal_cliff_01", "coastal_cliff_01_2k.blend")
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    objs = []
    for o in dst.objects:
        if o is None or o.type != "MESH":
            continue
        bpy.context.scene.collection.objects.link(o)
        o.animation_data_clear()
        if o.data.animation_data:
            o.data.animation_data_clear()
        objs.append(o)
    for img in bpy.data.images:                              # textures sit next to the .blend
        if img.filepath:
            img.filepath = os.path.join(PH, "coastal_cliff_01", "textures", os.path.basename(img.filepath.replace("\\", "/")))
            img.reload()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather(objs, dg)
    lo, hi = bounds(bm.verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))), verts=bm.verts)
    return [("cliff", bm, mats)]


def dolphin(out):
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "dolphin", "dolphin.glb"))
    bpy.context.view_layer.update()
    arm = bpy.data.objects["Object_5"]
    keep = [arm] + [c for c in arm.children if c.type == "MESH" and len(c.data.polygons) > 1000]
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o)
    mw = arm.matrix_world.copy()
    arm.parent = None
    arm.matrix_world = mw
    arm.name = "SW_dolphin_rig"
    for c in keep[1:]:
        c.name = "SW_dolphin_" + {7776: "body"}.get(len(c.data.polygons), "part")
    act = arm.animation_data.action if arm.animation_data else None
    if act:
        act.name = "SW_dolphin_swim"
    for img in bpy.data.images:
        if img.has_data and not img.packed_file:
            img.pack()
    bpy.context.view_layer.update()
    for o in keep:
        print("KEEP", o.name, o.type, tuple(round(v, 2) for v in o.dimensions))
    print("ACTION", act.name if act else None, tuple(act.frame_range) if act else None)
    blocks = set(keep) | ({act} if act else set())
    bpy.data.libraries.write(out, blocks, fake_user=True, compress=True)
    print("SAVED", out)


def main():
    kind, out = args()
    clear()
    if kind == "dolphin":
        os.makedirs(os.path.dirname(out), exist_ok=True)
        return dolphin(out)
    made = {"ship": ship, "palms": palms, "palm4": palm4, "plants": plants, "cliff": cliff}[kind]()
    blocks = set()
    for name, bm, mats in made:
        me = bpy.data.meshes.new(f"SW_{name}")
        bm.to_mesh(me)
        bm.free()
        for m in mats:
            me.materials.append(m)
        if not any(p.use_smooth for p in me.polygons):
            for p in me.polygons:
                p.use_smooth = True
        blocks.add(me)
        lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
        hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
        print(f"MODEL {me.name}: faces {len(me.polygons)}, size {hi.x - lo.x:.2f} x {hi.y - lo.y:.2f} x {hi.z - lo.z:.2f}")
    for img in bpy.data.images:
        if img.has_data and not img.packed_file:
            img.pack()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.data.libraries.write(out, blocks, fake_user=True, compress=True)
    print("SAVED", out)


main()
