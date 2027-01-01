"""Reactor's animated backdrop for DeskScapes, rendered in 3D with Blender (themes/reactor/blender/scene.py).
The first, flat 2D version is backdrop_2d.py.

Build-Theme.ps1 calls this with:
  stills    still_0000/0225/0450.png into build/reactor/backdrop (from rendered frames when there are any)
  check     prove the loop closes (frame N == frame 0)
  render    build the scene at 2560x1440, render every frame (resumable), encode the video
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(HERE))
RUN = os.path.join(LIB, "engine", "blender", "run.py")


def run(*args):
    return subprocess.run([sys.executable, RUN, "reactor", *args]).returncode


def stills():
    sys.path.insert(0, os.path.join(LIB, "engine"))
    import theme                                                          # noqa: E402
    n = theme.T.BACKDROP_FRAMES
    frames = os.path.join(LIB, "build", "reactor", "blender", "frames")
    out = os.path.join(LIB, "build", "reactor", "backdrop")
    os.makedirs(out, exist_ok=True)
    blend = os.path.join(LIB, "build", "reactor", "blender", "reactor_scene.blend")
    for i in (0, n // 4, n // 2):
        src, dst = os.path.join(frames, f"frame_{i:04d}.png"), os.path.join(out, f"still_{i:04d}.png")
        if os.path.exists(src):
            shutil.copy2(src, dst)
        else:
            if not os.path.exists(blend) and run("build"):
                return 1
            if run("still", str(i), dst):
                return 1
        print("still", dst)
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "stills":
        sys.exit(stills())
    if mode in ("check", "render"):
        sys.exit(run(mode))
    sys.exit(__doc__)
