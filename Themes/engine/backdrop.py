"""Backdrop step for themes whose backdrop is a Blender scene (themes/<slug>/blender/scene.py) and that have no
backdrop.py of their own. Build-Theme.ps1 calls it with THEME set:

  stills    still_0000 / N/4 / N/2 .png into build/<slug>/backdrop (copied from rendered frames when there are any)
  check     prove the loop closes (frame N == frame 0)
  render    build the scene at 2560x1440, render every frame (resumable), encode the video
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)
RUN = os.path.join(HERE, "blender", "run.py")
SLUG = os.environ.get("THEME", "").lower()


def run(*args):
    return subprocess.run([sys.executable, RUN, SLUG, *args]).returncode


def frames_per_loop():
    import importlib.util
    spec = importlib.util.spec_from_file_location("t", os.path.join(LIB, "themes", SLUG, "theme.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return int(getattr(m, "BACKDROP_FRAMES", 1200))


def stills():
    n = frames_per_loop()
    work = os.path.join(LIB, "build", SLUG, "blender")
    out = os.path.join(LIB, "build", SLUG, "backdrop")
    os.makedirs(out, exist_ok=True)
    for i in (0, n // 4, n // 2):
        src, dst = os.path.join(work, "frames", f"frame_{i:04d}.png"), os.path.join(out, f"still_{i:04d}.png")
        if os.path.exists(src):
            shutil.copy2(src, dst)
        else:
            if not os.path.exists(os.path.join(work, f"{SLUG}_scene.blend")) and run("build"):
                return 1
            if run("still", str(i), dst):
                return 1
        print("still", dst)
    return 0


if __name__ == "__main__":
    if not os.path.exists(os.path.join(LIB, "themes", SLUG, "blender", "scene.py")):
        sys.exit(f"No Blender backdrop scene for theme '{SLUG}' (themes/{SLUG}/blender/scene.py)")
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "stills":
        sys.exit(stills())
    if mode in ("check", "render"):
        sys.exit(run(mode))
    sys.exit(__doc__)
