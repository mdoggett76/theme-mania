"""Aqua's animated backdrop, rendered in 3D with Blender (themes/aqua/blender). Same commands as every theme's backdrop:

  python themes/aqua/backdrop.py stills    # still_0000/0300/0600.png into build/aqua/backdrop (from rendered frames if
                                           # there are any, otherwise rendered now)
  python themes/aqua/backdrop.py check     # frame N == frame 0 ? (renders both and compares)
  python themes/aqua/backdrop.py render    # build the scene, render all frames (about 2 hours on the RTX 4090), encode
  python themes/aqua/backdrop.py encode    # only encode already-rendered frames into the video

Needs Blender (BLENDER env var, default D:\\Tools\\Blender\\blender-5.3.1-windows-x64\\blender.exe) and ffmpeg.
The first, drawn version of this backdrop is backdrop_2d.py.
"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.join(HERE, "blender")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "engine"))
import theme  # noqa: E402

N = 1800                                   # 60 s at 30 fps (see blender/scene.py)
FPS = 30
OUT_DIR = theme.build("backdrop")
WORK = theme.build("blender")
FRAMES = os.path.join(WORK, "frames")
STILLS = (0, N // 4, N // 2)


def rp(*args):
    """run themes/aqua/blender/render.py"""
    subprocess.run([sys.executable, os.path.join(BL, "render.py"), *args], check=True)


def scene_ready():
    return os.path.exists(os.path.join(WORK, "aqua_scene.blend"))


def frame_path(i):
    return os.path.join(FRAMES, f"frame_{i:04d}.png")


def stills():
    os.makedirs(OUT_DIR, exist_ok=True)
    for i in STILLS:
        dst = os.path.join(OUT_DIR, f"still_{i:04d}.png")
        if os.path.exists(frame_path(i)):
            shutil.copy2(frame_path(i), dst)
        else:
            if not scene_ready():
                rp("build", "--res", "2560x1440")
            rp("still", str(i), dst)
        im = np.asarray(Image.open(dst).convert("RGB")).astype(np.float32) / 255
        lum = 0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]
        print(f"still {i}: mean luminance {lum.mean():.3f}")


def check():
    if not scene_ready():
        rp("build", "--res", "2560x1440")
    a_p, b_p = os.path.join(WORK, "loop_0.png"), os.path.join(WORK, f"loop_{N}.png")
    rp("still", "0", a_p)
    rp("still", str(N), b_p)
    a = np.asarray(Image.open(a_p).convert("RGB")).astype(int)
    b = np.asarray(Image.open(b_p).convert("RGB")).astype(int)
    d = np.abs(a - b)
    print(f"frame {N} vs frame 0 (0 = perfect loop): max diff {d.max()}, pixels differing by >8: {int((d.max(-1) > 8).sum())}")


def encode():
    missing = [i for i in range(N) if not os.path.exists(frame_path(i))]
    if missing:
        sys.exit(f"{len(missing)} frames missing (first: {missing[0]}) - run render first")
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, theme.BACKDROP_FILE)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", os.path.join(FRAMES, "frame_%04d.png"),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "film",
                    "-x264-params", f"keyint={FPS * 2}", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
    print(f"wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB)")
    stills()


def render():
    rp("build", "--res", "2560x1440")
    rp("anim", FRAMES)
    encode()


if __name__ == "__main__":
    {"stills": stills, "check": check, "render": render, "encode": encode}[sys.argv[1]]()
