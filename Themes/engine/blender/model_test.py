"""Test a downloaded animal model before it goes in a scene: import it, report what it has, render stills in
jungle-style light (warm low sun through haze, green bounce), several frames of its animation.

    python engine/blender/model_test.py <model folder or file> <out dir> [--engine CYCLES|EEVEE] [--frames 4] [--inspect]

Writes <out dir>/<name>_report.txt (meshes, faces, bones, animations, textures, size) and
<name>_f<frame>.png stills (1280x720), plus <name>_sheet.png with all of them side by side.
"""
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get("BLENDER", r"D:\Tools\Blender\blender-5.3.1-windows-x64\blender.exe")

INSIDE = r'''
import bpy, json, math, os, sys
from mathutils import Vector
sys.path.insert(0, HERE)
import bltools as B
src, out, engine, nframes = ARGS
B.clear()
ext = os.path.splitext(src)[1].lower()
if ext in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=src)
elif ext == ".fbx":
    bpy.ops.import_scene.fbx(filepath=src)
elif ext == ".blend":
    with bpy.data.libraries.load(src) as (a, b):
        b.objects = a.objects
    for o in b.objects:
        if o: bpy.context.scene.collection.objects.link(o)
else:
    bpy.ops.wm.obj_import(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
bpy.context.view_layer.update()
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
size = hi - lo
acts = [a for a in bpy.data.actions]
frame_end = max([int(a.frame_range[1]) for a in acts] or [1])
rep = dict(source=src, meshes=len(meshes), faces=sum(len(o.data.polygons) for o in meshes),
           bones=sum(len(a.data.bones) for a in arms), animations=[(a.name, [round(f) for f in a.frame_range]) for a in acts],
           textures=sorted({i.name + " %dx%d" % tuple(i.size) for i in bpy.data.images}),
           size_m=[round(v, 3) for v in size], materials=sorted({m.name for m in bpy.data.materials}))
if nframes == 0:                                     # --inspect: report only, no render
    open(out + "_report.txt", "w").write(json.dumps(rep, indent=2))
    print("REPORT", json.dumps(rep))
    raise SystemExit(0)
# ground, light, haze, camera framed on the model (3/4 view)
bpy.ops.mesh.primitive_plane_add(size=max(200, size.length * 8), location=(0, 0, lo.z))
g = bpy.context.object; gm, nt = B.node_mat("ground"); nt.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.07, 0.03, 1); g.data.materials.append(gm)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(55), 0, math.radians(35)))
sun = bpy.context.object; sun.data.energy = 4.0; sun.data.color = (1.0, 0.9, 0.72); sun.data.angle = math.radians(2)
w = bpy.data.worlds.new("W"); bpy.context.scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.16, 0.24, 0.14, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
centre = (lo + hi) / 2; r = max(size.length, 0.1)
cam = B.camera((centre.x + r * 1.1, centre.y - r * 1.5, centre.z + r * 0.35), (82, 0, 36), lens=50)
cam.data.clip_start, cam.data.clip_end = r * 0.01, r * 20          # models arrive at any scale (cm, m, ...)
d = cam.constraints.new("TRACK_TO"); e = bpy.data.objects.new("aim", None); bpy.context.scene.collection.objects.link(e); e.location = centre
d.target = e; d.track_axis = "TRACK_NEGATIVE_Z"; d.up_axis = "UP_Y"
B.render_settings((1280, 720), engine=engine, samples=64 if engine == "CYCLES" else 32, motion_blur=False)
s = bpy.context.scene
s.frame_start, s.frame_end = 1, frame_end
frames = sorted({max(1, round(1 + i * (frame_end - 1) / max(nframes - 1, 1))) for i in range(nframes)})
name = os.path.basename(out)
for f in frames:
    s.frame_set(f); s.render.filepath = f"{out}_f{f:04d}.png"; bpy.ops.render.render(write_still=True)
rep["frames_rendered"] = frames
open(out + "_report.txt", "w").write(json.dumps(rep, indent=2))
print("REPORT", json.dumps(rep))
'''


def find_model(path):
    if os.path.isfile(path):
        return path
    for pat in ("*.blend", "*.glb", "*.gltf", "*.fbx", "*.obj"):          # the artist's original .blend first
        hits = sorted(glob.glob(os.path.join(path, "**", pat), recursive=True), key=os.path.getsize, reverse=True)
        if hits:
            return hits[0]
    sys.exit(f"no model file (.glb/.gltf/.fbx/.blend/.obj) in {path}")


def main():
    a = sys.argv[1:]
    src, out_dir = os.path.abspath(find_model(a[0])), os.path.abspath(a[1])
    engine = a[a.index("--engine") + 1] if "--engine" in a else "CYCLES"
    nframes = int(a[a.index("--frames") + 1]) if "--frames" in a else 4
    if "--inspect" in a:
        nframes = 0
    os.makedirs(out_dir, exist_ok=True)
    name = os.path.basename(os.path.normpath(a[0])) if os.path.isdir(a[0]) else os.path.splitext(os.path.basename(src))[0]
    out = os.path.join(out_dir, name)
    script = os.path.join(out_dir, f"_{name}_test.py")
    open(script, "w").write(f"HERE = {HERE!r}\nARGS = ({src!r}, {out!r}, {engine!r}, {nframes})\n" + INSIDE)
    # no -y: a downloaded .blend may carry scripts; Blender then won't run them (simple driver expressions still work)
    subprocess.run([BLENDER, "-b", "--factory-startup", "--python", script], check=True)
    from PIL import Image
    stills = [] if nframes == 0 else sorted(glob.glob(out + "_f*.png"))
    if stills:
        ims = [Image.open(p).convert("RGB").resize((640, 360)) for p in stills]
        sheet = Image.new("RGB", (640 * len(ims), 360))
        for i, im in enumerate(ims):
            sheet.paste(im, (640 * i, 0))
        sheet.save(out + "_sheet.png")
    print(open(out + "_report.txt").read())


if __name__ == "__main__":
    main()
