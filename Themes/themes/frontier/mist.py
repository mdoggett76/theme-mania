"""Space mist for Frontier's backdrop, painted over the frames already rendered (no Blender re-render).

Two layers of soft, wrap-around cloud noise drift slowly sideways (one full width per loop and two widths per
loop, so the 2-minute loop still joins), each tinted, and are blended only into empty space: a mask made from the
frames themselves keeps the mist off the Earth, the station and the debris.

  python themes/frontier/mist.py still <frame> <option> <out.png>   test one frame
  python themes/frontier/mist.py all [option]                       every frame -> blender/frames_mist (resumable)
  BACKDROP_FRAMES_DIR=<that folder> python engine/blender/run.py frontier encode

Approved 13 Dec 2026: option B (nebula).
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLD = os.path.join(ROOT, "build", "frontier")
FRAMES = os.path.join(BLD, "blender", "frames")
OUT = os.path.join(BLD, "blender", "frames_mist")
N = 3600
W, H = 2560, 1440

OPTIONS = {   # (colour of the broad layer, colour of the fine layer, strength)
    "A": ((40, 72, 150), (80, 130, 200), 0.38),          # cool: deep blue with paler blue wisps
    "B": ((62, 52, 150), (150, 62, 96), 0.38),           # nebula: indigo with dusky red-violet wisps (the signal red)
}


def field(seed, scale, w=W, h=H, power=3.2):
    """periodic (wrap-around) fractal cloud noise in 0..1, made in frequency space"""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None] * h
    fx = np.fft.rfftfreq(w)[None, :] * w
    f = np.sqrt((fx / (w / h)) ** 2 + fy ** 2) + 1e-6
    amp = 1 / f ** (power / 2)
    amp[f < scale] = 0                                   # drop the very largest shapes
    spec = amp * (rng.standard_normal(amp.shape) + 1j * rng.standard_normal(amp.shape))
    x = np.fft.irfft2(spec, s=(h, w))
    x = (x - x.mean()) / x.std()
    return x


def layers():
    cache = os.path.join(BLD, "blender", "mist_fields.npz")
    if os.path.exists(cache):
        z = np.load(cache)
        return z["a"], z["b"], z["mask"]
    a = field(7, 1.0, power=4.2)                          # broad, soft clouds
    b = field(11, 2.0, power=3.6)                         # softer wisps
    a = np.clip((a + 0.6) / 2.8, 0, 1) ** 1.4
    b = np.clip((b - 0.1) / 2.2, 0, 1) ** 1.8
    # static mask: what is bright in most of 48 sample frames (the Earth and the station, not the drifting debris)
    st = np.stack([np.asarray(Image.open(os.path.join(FRAMES, f"frame_{i:04d}.png")).convert("L"), np.float32) / 255
                   for i in range(0, N, N // 48)])
    m = np.median(st, 0)
    big = (m > 0.06).astype(np.uint8) * 255
    im = Image.fromarray(big).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6))
    mask = np.asarray(im, np.float32) / 255
    np.savez_compressed(cache, a=a.astype(np.float16), b=b.astype(np.float16), mask=mask.astype(np.float16))
    return a, b, mask


def shift(x, px):
    """move a wrap-around field sideways by a fractional number of pixels"""
    i = int(np.floor(px)); f = px - i
    return np.roll(x, i, 1) * (1 - f) + np.roll(x, i + 1, 1) * f


def mist(frame, opt, a, b, mask):
    ca, cb, k = OPTIONS[opt]
    t = frame / N
    la = shift(a, t * W).astype(np.float32)               # one width per loop
    lb = shift(b, -2 * t * W).astype(np.float32)           # two widths per loop, the other way: depth
    src = np.asarray(Image.open(os.path.join(FRAMES, f"frame_{frame:04d}.png")).convert("RGB"), np.float32) / 255
    lum = src.max(2)
    free = (1 - mask.astype(np.float32)) * np.clip(1 - lum / 0.25, 0, 1)    # only into dark, empty space
    add = (la[..., None] * np.array(ca) + lb[..., None] * np.array(cb)) / 255 * k
    out = 1 - (1 - src) * (1 - add * free[..., None])      # screen blend
    return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))


_W = {}


def _init(opt):
    _W["opt"] = opt
    _W["a"], _W["b"], _W["mask"] = layers()


def _one(i):
    p = os.path.join(OUT, f"frame_{i:04d}.png")
    tmp = p + ".tmp.png"
    mist(i, _W["opt"], _W["a"], _W["b"], _W["mask"]).save(tmp, compress_level=1)
    os.replace(tmp, p)                                   # never leave a half-written frame


if __name__ == "__main__":
    cmd = sys.argv[1]
    a, b, mask = layers()
    if cmd == "still":
        mist(int(sys.argv[2]), sys.argv[3], a, b, mask).save(sys.argv[4])
    elif cmd == "all":
        from multiprocessing import Pool
        opt = sys.argv[2] if len(sys.argv) > 2 else "B"
        os.makedirs(OUT, exist_ok=True)
        todo = [i for i in range(N) if not os.path.exists(os.path.join(OUT, f"frame_{i:04d}.png"))]
        with Pool(6, initializer=_init, initargs=(opt,)) as pool:
            for k, _ in enumerate(pool.imap_unordered(_one, todo, chunksize=8)):
                if k % 200 == 0:
                    print(f"{k}/{len(todo)}", flush=True)
        print("done", len(os.listdir(OUT)))
