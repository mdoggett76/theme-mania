"""Turn the downloaded sea-life models (glTF .glb, untrusted) into clean, small meshes for the Aqua scene.

Run in its own Blender process (scans.py does this when a cached mesh is missing):
    blender -b --factory-startup --python prep_scans.py -- <kind> <out.blend> [--preview <png prefix>]

Each model is imported into an empty scene, only the parts that make up the animal are kept, any skeleton is
dropped (the pose at rest is frozen into the mesh), animation is discarded, and the result is turned into one mesh that
faces +x with its back up (+z), centred on the origin, and scaled to length 1 (the manta: wingspan 1, along y). It is
thinned to a sensible number of faces. Textures that came inside the .glb are packed into the output file. Only that one
mesh, its materials and their images are written out. The glTF format holds no scripts, so nothing in it can run.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "shared", "assets", "aqua", "models"))

# kind: file, mesh objects to keep (None = all meshes), nose axis and up axis in the model's own world space,
# target face count, scaled along ('x' = length, 'y' = wingspan)
MODELS_CFG = {
    "shark": dict(file="shark/realistic_shark.glb", keep=["Object_14", "Object_15", "Object_16", "Object_17"],
                  nose="+Z", up="+Y", faces=60000, norm="x"),
    "manta": dict(file="manta/giant_oceanic_manta_ray.glb", keep=None, nose="-Y", up="+Z", faces=40000, norm="y"),
    "tang": dict(file="bluetang/bluetang.glb", keep=None, nose="-Z", up="-Y", faces=30000, norm="x"),
    "yellowtang": dict(file="yellowtang/yellow_tang.glb", keep=None, nose="+Y", up="+Z", faces=30000, norm="x"),
    # photo scans by ffish.asia / floraZia (CC0): split into texture tiles, plus a colour-card cube (dropped). Their
    # texture layout is very fragmented, so they are thinned tile by tile and kept at 120k faces (below that, specks)
    "parrot": dict(file="parrotfish/steephead_parrotfish.glb", keep=None, nose="-X", up="+Z", faces=120000, per_part=True, norm="x"),
    "grouper": dict(file="grouper/cc0___yellow_grouper_epinephelus_awoara.glb", keep=None, nose="-X", up="+Z",
                    faces=120000, per_part=True, norm="x"),
    "wrasse": dict(file="wrasse/cc0____multicolorfin_rainbowfish.glb", keep=None, nose="-X", up="+Z", faces=120000, per_part=True,
                   norm="x"),
    "angel": dict(file="blueangel/cc0___blue-striped_angelfish.glb", keep=None, nose="-X", up="+Z", faces=120000, per_part=True,
                  norm="x"),
    # "idol" is now the French angelfish (denvr_3d, CC BY 4.0): it replaced the hand-built Moorish idol (14 Dec 2026)
    "idol": dict(file="frenchangel/french_angelfish.glb", keep=None, nose="+X", up="+Z", faces=60000, per_part=True,
                 norm="x"),
}
MIN_FACES = 13       # parts with fewer faces are dropped (the scans' colour-card cubes have 12)

AX = {"+X": Vector((1, 0, 0)), "-X": Vector((-1, 0, 0)), "+Y": Vector((0, 1, 0)), "-Y": Vector((0, -1, 0)),
      "+Z": Vector((0, 0, 1)), "-Z": Vector((0, 0, -1))}


def args():
    a = sys.argv[sys.argv.index("--") + 1:]
    kind, out = a[0], a[1]
    preview = a[a.index("--preview") + 1] if "--preview" in a else None
    over = {}
    for k in ("--nose", "--up"):
        if k in a:
            over[k[2:]] = a[a.index(k) + 1]
    return kind, out, preview, over


def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.actions,
                 bpy.data.armatures, bpy.data.cameras, bpy.data.lights):
        for d in list(coll):
            coll.remove(d)


def main():
    kind, out, preview, over = args()
    cfg = dict(MODELS_CFG[kind], **over)
    clear()
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, cfg["file"]))
    for o in bpy.data.objects:                                   # rest pose, no animation
        if o.animation_data:
            o.animation_data_clear()
        if o.type == "ARMATURE":
            o.data.pose_position = "REST"
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    keep = [o for o in bpy.data.objects if o.type == "MESH" and (cfg["keep"] is None or o.name in cfg["keep"])
            and len(o.data.polygons) >= MIN_FACES]

    # one mesh in world space, materials gathered into one list
    bm = bmesh.new()
    mats = []
    total = sum(len(o.data.polygons) for o in keep)
    if cfg.get("per_part") and total > cfg["faces"]:
        # photo scans: thin each texture tile on its own, keeping its UV seams, before they are joined (thinning the
        # joined mesh pulls texture coordinates across tile edges, which shows as dark specks)
        for o in keep:
            dec = o.modifiers.new("thin", "DECIMATE")
            dec.ratio = cfg["faces"] / total
            dec.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
    for o in keep:
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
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

    # orient: nose -> +x, up -> +z
    nose, up = AX[cfg["nose"]], AX[cfg["up"]]
    side = up.cross(nose)
    rot = Matrix((nose, side, up))                               # rows: new x, y, z in old coordinates
    bmesh.ops.transform(bm, matrix=rot.to_4x4(), verts=bm.verts)
    lo = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
    hi = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
    size = (hi - lo).x if cfg["norm"] == "x" else (hi - lo).y
    bmesh.ops.transform(bm, matrix=Matrix.Scale(1 / size, 4) @ Matrix.Translation(-(lo + hi) / 2), verts=bm.verts)

    me = bpy.data.meshes.new(f"Scan_{kind}")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    o = bpy.data.objects.new(f"Scan_{kind}", me)
    bpy.context.scene.collection.objects.link(o)
    faces = len(me.polygons)
    if faces > cfg["faces"] * 1.1:
        dec = o.modifiers.new("thin", "DECIMATE")
        dec.ratio = cfg["faces"] / faces
        dg = bpy.context.evaluated_depsgraph_get()
        thin = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
        o.modifiers.remove(dec)
        old = o.data
        o.data = thin
        bpy.data.meshes.remove(old)
        thin.name = f"Scan_{kind}"
    for p in o.data.polygons:
        p.use_smooth = True
    for img in bpy.data.images:
        if img.has_data and not img.packed_file:
            img.pack()
    d = o.dimensions
    print(f"SCAN {kind}: faces {faces} -> {len(o.data.polygons)}, size {d.x:.3f} x {d.y:.3f} x {d.z:.3f}, "
          f"materials {[m.name for m in o.data.materials]}")
    if preview:
        render_previews(o, preview)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.data.libraries.write(out, {o.data}, fake_user=True, compress=True)
    print("SAVED", out)


def render_previews(o, prefix):
    """side view as the scene camera sees it (camera on -y looking +y), and from above"""
    for x in [x for x in bpy.data.objects if x != o]:
        bpy.data.objects.remove(x)
    s = bpy.context.scene
    s.render.engine = "BLENDER_EEVEE"
    s.render.resolution_x, s.render.resolution_y = 640, 400
    if not s.world:
        s.world = bpy.data.worlds.new("w")
    s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (0.6, 0.2, 0.3)
    s.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    s.collection.objects.link(cam)
    s.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 1.15
    for name, loc in (("side", (0, -3, 0)), ("top", (0, -0.01, 3)), ("front", (3, 0, 0))):
        cam.location = loc
        cam.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        s.render.filepath = f"{prefix}_{name}.png"
        bpy.ops.render.render(write_still=True)


main()
