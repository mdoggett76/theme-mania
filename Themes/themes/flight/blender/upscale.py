"""Flight is rendered at 1280x720 (decided 16 Dec 2026: full-size cloud volumes would take about 30 hours) and scaled
up 2x to 2560x1440 here, with a light sharpen. The soft clouds lose very little.

The whole render, in order, is themes/flight/blender/render_all.sh:
    build flight_scene.blend (with the gap in the clouds) and flight_nogap.blend (FL_GAP=0), both at 1280x720
    python engine/blender/run.py flight anim                                    1200 frames -> frames
    blender -b build/flight/blender/flight_nogap.blend --python preroll.py      pre-roll + the first FADE frames, no gap
    python themes/flight/blender/upscale.py            build/flight/blender/frames -> build/flight/blender/frames_up
    then:  $env:BACKDROP_FRAMES_DIR = 'build\\flight\\blender\\frames_up'; python engine/blender/run.py flight encode

The first FADE frames fade from the frames without the gap into the frames with it (27 Dec 2026, see scene.py).
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

from PIL import Image, ImageFilter

LIB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(LIB, "build", "flight", "blender", "frames")
DST = os.path.join(LIB, "build", "flight", "blender", "frames_up")
PRE_DIR = os.path.join(LIB, "build", "flight", "blender", "frames_pre")
NOGAP_DIR = os.path.join(LIB, "build", "flight", "blender", "frames_nogap")
FADE = 210            # the first FADE frames fade from the frames without the gap in the clouds into those with it
SIZE = (2560, 1440)
N, PRE = 1200, 30     # the last PRE frames fade into the pre-roll frames (preroll.py) so the loop wraps cleanly


def one(name):
    out = os.path.join(DST, name)
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(os.path.join(SRC, name)) and \
            FADE <= int(name[6:10]) < N - PRE:
        return 0
    im = Image.open(os.path.join(SRC, name)).convert("RGB")
    k = int(name[6:10])
    if k < FADE:
        t = k / FADE
        im = Image.blend(Image.open(os.path.join(NOGAP_DIR, name)).convert("RGB"), im, t * t * (3 - 2 * t))
    if k >= N - PRE:
        t = (k - (N - PRE) + 1) / (PRE + 1)
        pre = Image.open(os.path.join(PRE_DIR, f"pre_{N - k:02d}.png")).convert("RGB")
        im = Image.blend(im, pre, t * t * (3 - 2 * t))
    im = im.resize(SIZE, Image.Resampling.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=45, threshold=2))
    im.save(out, compress_level=4)
    return 1


if __name__ == "__main__" and len(sys.argv) == 4:          # test: upscale.py <frame> <in.png> <out.png>
    im = Image.open(sys.argv[2]).convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)
    im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=45, threshold=2)).save(sys.argv[3])
elif __name__ == "__main__":
    os.makedirs(DST, exist_ok=True)
    names = sorted(f for f in os.listdir(SRC) if f.startswith("frame_") and f.endswith(".png"))
    lack = [f"frame_{k:04d}.png" for k in range(FADE) if not os.path.exists(os.path.join(NOGAP_DIR, f"frame_{k:04d}.png"))] + \
        [f"pre_{k:02d}.png" for k in range(1, PRE + 1) if not os.path.exists(os.path.join(PRE_DIR, f"pre_{k:02d}.png"))]
    if lack or len(names) < N:
        sys.exit(f"not ready: {len(names)} of {N} frames, {len(lack)} no-gap/pre-roll frames missing - run render_all.sh")
    with ProcessPoolExecutor(8) as ex:
        done = sum(ex.map(one, names, chunksize=8))
    print(f"upscaled {done} of {len(names)} frames to {SIZE[0]}x{SIZE[1]} in {DST}")
    sys.exit(0 if names else 1)
