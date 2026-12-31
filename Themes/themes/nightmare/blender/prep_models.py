"""Turn the downloaded Nightmare models (untrusted) into clean, cached meshes for the backdrop scene.

Run in its own Blender process, scripts disabled (models.py does this when a cached mesh is missing):
    blender -b --factory-startup --disable-autoexec --python prep_models.py -- <kind> <out.blend> [--preview <png prefix>]

kinds:
  owl   "Great Horned Owl" by cmp_innovation_studio (CC BY 4.0), .glb photo scan sitting on a pale driftwood perch.
        The perch is cut away below the talons (the cut is sunk into the tree branch in the scene). The eye centres,
        found from a straight-on render of the head, are stored on the mesh as "eye_l" / "eye_r" so the scene can
        make them glow yellow. Faces -y (towards the scene camera), up +z, height 1, feet (the cut) at z = 0.
  bat   "Bat" by theice9 (CC BY 4.0), native .blend. Only the body, wing and eye meshes are appended (data only: the
        file is opened with scripts disabled and its text blocks, camera, skeleton and animation are never used).
        Frozen in its rest pose (wings spread), subdivision applied. The wing flap is made in the scene. Wingspan 1
        along y, nose +x, back up.
  tree  "Dead tree" by YN14R (CC BY 4.0), .glb. Joined, base centred on the origin, up +z, height 1.

Only the one mesh, its materials and their images are written out.
"""
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "shared", "assets", "nightmare", "models"))

BAT_BLEND = "bat/unzipped/source/Sketchfab_2018_10_18_15_11_10.blend"
BAT_TEX = "bat/unzipped/textures/diffuse1_map.png"
OWL_CUT_Z = -0.05                          # in the scan's own units: the talons grip the perch below this
OWL_EYES = {"eye_l": (0.0002, -0.1632, 0.1392), "eye_r": (0.0322, -0.1838, 0.1338)}   # scan units (ray-cast)


def args():
    a = sys.argv[sys.argv.index("--") + 1:]
    return a[0], a[1], (a[a.index("--preview") + 1] if "--preview" in a else None)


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


def bounds(bm):
    lo = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
    hi = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
    return lo, hi


def owl():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "owl", "great_horned_owl.glb"))
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather([o for o in bpy.data.objects if o.type == "MESH"], dg)
    cut = [f for f in bm.faces if max(v.co.z for v in f.verts) < OWL_CUT_Z]
    bmesh.ops.delete(bm, geom=cut, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    lo, hi = bounds(bm)
    c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    s = 1 / (hi.z - lo.z)
    m = Matrix.Scale(s, 4) @ Matrix.Translation(-c)
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    extra = {k: tuple(m @ Vector(v)) for k, v in OWL_EYES.items()}
    extra["eye_radius"] = 0.012 * s
    return bm, mats, extra


def bat():
    path = os.path.join(MODELS, BAT_BLEND)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in ("wing_mesh_Plane", "body_mesh_Cylinder", "Sphere")]
    objs = []
    for o in dst.objects:
        bpy.context.scene.collection.objects.link(o)
        o.animation_data_clear()
        if getattr(o.data, "animation_data", None):
            o.data.animation_data_clear()
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
        for md in list(o.modifiers):
            if md.type != "SUBSURF":                       # skeleton, particles: dropped (rest pose kept)
                o.modifiers.remove(md)
        objs.append(o)
    tex = os.path.join(MODELS, BAT_TEX)
    for img in bpy.data.images:
        if os.path.basename(img.filepath.replace("\\", "/")) == "diffuse1_map.png":
            img.filepath = tex
            img.reload()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather(objs, dg)
    lo, hi = bounds(bm)
    m = Matrix.Scale(1 / (hi.y - lo.y), 4) @ Matrix.Translation(-(lo + hi) / 2)
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    return bm, mats, {}


def tree():
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "deadtree", "dead_tree.glb"))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather([o for o in bpy.data.objects if o.type == "MESH"], dg)
    lo, hi = bounds(bm)
    low = [v.co for v in bm.verts if v.co.z < lo.z + 0.05 * (hi.z - lo.z)]     # trunk base: centre of the lowest 5 %
    base = Vector((sum(p.x for p in low) / len(low), sum(p.y for p in low) / len(low), lo.z))
    m = Matrix.Scale(1 / (hi.z - lo.z), 4) @ Matrix.Translation(-base)
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    return bm, mats, {}


PH = os.path.normpath(os.path.join(MODELS, "..", "polyhaven"))


def polyhaven(name):
    """a Poly Haven model (CC0, glTF): joined, real-world size kept (metres), base centred on the origin"""
    folder = os.path.join(PH, name)
    gltf = [f for f in os.listdir(folder) if f.endswith(".gltf")][0]
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, gltf))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm, mats = gather([o for o in bpy.data.objects if o.type == "MESH"], dg)
    lo, hi = bounds(bm)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))), verts=bm.verts)
    return bm, mats, {}


def main():
    kind, out, preview = args()
    clear()
    if kind.startswith("ph_"):
        bm, mats, extra = polyhaven(kind[3:])
    else:
        bm, mats, extra = {"owl": owl, "bat": bat, "tree": tree}[kind]()
    me = bpy.data.meshes.new(f"NM_{kind}")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for k, v in extra.items():
        me[k] = v
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(f"NM_{kind}", me)
    bpy.context.scene.collection.objects.link(o)
    for img in bpy.data.images:
        if img.has_data and not img.packed_file:
            img.pack()
    d = o.dimensions
    print(f"MODEL {kind}: faces {len(me.polygons)}, size {d.x:.3f} x {d.y:.3f} x {d.z:.3f}, "
          f"materials {[m.name for m in me.materials]}, {extra}")
    if preview:
        render_previews(o, preview, extra)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.data.libraries.write(out, {me}, fake_user=True, compress=True)
    print("SAVED", out)


def render_previews(o, prefix, extra):
    s = bpy.context.scene
    for x in [x for x in s.objects if x != o]:                    # the imported originals would hide it
        bpy.data.objects.remove(x)
    s.render.engine = "BLENDER_EEVEE"
    s.render.resolution_x = s.render.resolution_y = 600
    s.world = bpy.data.worlds.new("w")
    s.world.color = (0.55, 0.55, 0.6)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (0.7, 0.2, -0.5)
    s.collection.objects.link(sun)
    for k in ("eye_l", "eye_r"):                                  # red markers show where the glow will go
        if k in extra:
            mk = bpy.data.objects.new(k, bpy.data.meshes.new(k))
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=extra["eye_radius"])
            bm.to_mesh(mk.data)
            bm.free()
            mat = bpy.data.materials.new("mk")
            mat.diffuse_color = (1, 0, 0, 1)
            mk.data.materials.append(mat)
            mk.location = extra[k]
            s.collection.objects.link(mk)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    s.collection.objects.link(cam)
    s.camera = cam
    cam.data.type = "ORTHO"
    d = o.dimensions
    cam.data.ortho_scale = max(d) * 1.15
    c = Vector([(a + b) / 2 for a, b in zip(*[[min((o.matrix_world @ Vector(p))[i] for p in o.bound_box) for i in range(3)],
                                                [max((o.matrix_world @ Vector(p))[i] for p in o.bound_box) for i in range(3)]])])
    for name, dirn in (("front", (0, -1, 0)), ("side", (1, 0, 0)), ("top", (0, -0.01, 1))):
        cam.location = c + Vector(dirn) * 5
        cam.rotation_euler = (-Vector(dirn)).to_track_quat("-Z", "Y").to_euler()
        s.render.filepath = f"{prefix}_{name}.png"
        bpy.ops.render.render(write_still=True)


main()
