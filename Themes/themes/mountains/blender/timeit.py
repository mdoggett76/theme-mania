"""Times one frame of the built Mountains scene at a chosen cloud cost level, without rebuilding:

    blender -b build/mountains/blender/mountains_scene.blend -y --python themes/mountains/blender/timeit.py -- <frame> <level> [percent]

level = octaves of the churning cloud noise (what MT_SEA_DETAIL sets at build time): 3.2 (as built), 2, 1, 0,
or -1 for a still cloud top (no churning at all). Writes build/mountains/blender/tests/time_<level>_<frame>.png
and prints the seconds. It does not save the .blend. percent (default 100) renders smaller, to try the command out.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [os.path.join(LIB, "engine", "blender")]

import bpy  # noqa: E402
import bltools  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
frame, level = args[:2]
percent = int(args[2]) if len(args) > 2 else 100
bltools.use_gpu()
nt = bpy.data.materials["CloudSea"].node_tree
for n in nt.nodes:
    if n.type == "TEX_NOISE":
        if float(level) < 0:
            for link in list(n.outputs["Fac"].links):
                nt.links.remove(link)
        else:
            n.inputs["Detail"].default_value = float(level)
s = bpy.context.scene
s.render.resolution_percentage = percent
s.frame_set(int(frame))
s.render.filepath = os.path.join(LIB, "build", "mountains", "blender", "tests", f"time_{level}_{frame}.png")
s.render.image_settings.file_format = "PNG"
t = time.time()
bpy.ops.render.render(write_still=True)
print(f"TIMING frame {frame} level {level}: {time.time() - t:.1f} s at {s.render.resolution_x * percent // 100}x{s.render.resolution_y * percent // 100}")
