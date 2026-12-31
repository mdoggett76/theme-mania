"""Render the saved Aqua scene (made by scene.py) with Blender on the command line.

    python render.py build [--res 1280x720]          build + save build/aqua/blender/aqua_scene.blend
    python render.py still <frame> <out.png>          render one frame
    python render.py anim <out_dir>                   render the whole loop as PNG frames (frame_0000.png ...)

-y (enable auto-exec) lets the path drivers (which use floor) run; rendering from the command line, not from inside
a Python script, avoids Blender's render/driver deadlock.
"""
import os
import subprocess
import sys

BLENDER = os.environ.get("BLENDER", r"D:\Tools\Blender\blender-5.3.1-windows-x64\blender.exe")
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.join(LIB, "build", "aqua", "blender")
BLEND = os.path.join(OUT, "aqua_scene.blend")


def run(args):
    print(" ".join(args), flush=True)
    return subprocess.run(args, check=True)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    cmd = sys.argv[1]
    if cmd == "build":
        extra = sys.argv[2:]
        before = os.path.getmtime(BLEND) if os.path.exists(BLEND) else 0
        # --python-exit-code: a Python error in scene.py fails the build (Blender otherwise exits 0 and keeps the old file)
        run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.join(HERE, "scene.py"),
             "--", BLEND] + extra)
        if not os.path.exists(BLEND) or os.path.getmtime(BLEND) <= before:
            sys.exit("build failed: the scene file was not saved (see the Blender output above)")
    elif cmd == "still":
        frame, out = sys.argv[2], sys.argv[3]
        base = os.path.splitext(out)[0]
        run([BLENDER, "-b", BLEND, "-y", "-o", base + "_####", "-F", "PNG", "-f", frame])
        made = f"{base}_{int(frame):04d}.png"
        if os.path.exists(made):
            os.replace(made, out)
        print("saved", out)
    elif cmd == "preview":                                   # quick motion check: half size, fewer samples, a range
        first, last, out_mp4 = sys.argv[2], sys.argv[3], sys.argv[4]
        tmp = os.path.join(OUT, "preview_frames")
        os.makedirs(tmp, exist_ok=True)
        for f in os.listdir(tmp):
            os.remove(os.path.join(tmp, f))
        expr = ("import bpy; s=bpy.context.scene; s.render.resolution_percentage=50; s.eevee.taa_render_samples=16; "
                "s.eevee.volumetric_samples=32")
        run([BLENDER, "-b", BLEND, "-y", "--python-expr", expr, "-o", os.path.join(tmp, "f_####"), "-F", "PNG",
             "-s", first, "-e", last, "-a"])
        run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-start_number", first, "-i",
             os.path.join(tmp, "f_%04d.png"), "-c:v", "libx264", "-crf", "22", "-pix_fmt", "yuv420p", out_mp4])
        print("preview", out_mp4)
    elif cmd == "anim":
        out_dir = sys.argv[2]
        os.makedirs(out_dir, exist_ok=True)
        # resumable: frames already on disk are skipped. The newest one may have been cut off by a restart, so redo it.
        done = sorted(f for f in os.listdir(out_dir) if f.startswith("frame_") and f.endswith(".png"))
        if done:
            os.remove(os.path.join(out_dir, done[-1]))
            print(f"resuming: {len(done) - 1} frames kept")
        run([BLENDER, "-b", BLEND, "-y", "-o", os.path.join(out_dir, "frame_####"), "-F", "PNG",
             "--python-expr", "import bpy; bpy.context.scene.render.use_overwrite = False", "-a"])
