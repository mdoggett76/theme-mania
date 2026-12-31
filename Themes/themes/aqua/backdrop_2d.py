"""Aqua's FIRST backdrop (2D, drawn with numpy/Pillow) - kept for reference; the live one is backdrop.py (Blender).
schools of small fish, under shifting sunlight. Seamless loop.

Seamless loop: every moving part depends only on theta = 2*pi*i/N (or t = i/N) through whole-number multiples:
creatures cross the screen a whole number of times per loop, swim cycles (tail beats, strokes, pulses) repeat a whole
number of times, plants sway, caustics and light shafts drift and bubbles rise in whole cycles. Frame N therefore
equals frame 0, and `check` proves it.

  python themes/aqua/backdrop.py stills      # 3 frames + a creature sheet into build/aqua/backdrop
  python themes/aqua/backdrop.py check       # frame N == frame 0 ?
  python themes/aqua/backdrop.py render [--fps 30 --seconds 40 --encoder libx264]

The painted reef and the creatures' swim cycles are built once into build/aqua/backdrop/cache (rebuilt automatically
when this folder's code changes); render workers memory-map them.
"""
import argparse
import hashlib
import math
import os
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "engine"))
import creatures as C  # noqa: E402
import reef as R  # noqa: E402
import theme  # noqa: E402

OUT_DIR = theme.build("backdrop")
CACHE = os.path.join(OUT_DIR, "cache")
W, H = R.W, R.H
TAU = 2 * math.pi
P = 24                       # pre-rendered phases per swim cycle
LW, LH = 640, 360            # light is computed at quarter resolution
PLANT_Y0 = int(H * 0.38)

# ------------------------------------------------------------------ cast
SPRITES = {                  # name -> (builder, scale)
    "shark": (lambda p: C.fish(C.FISH["shark"], p), 1.0),
    "shark_far": (lambda p: C.fish(C.FISH["shark"], p, scale=0.42), 1.0),
    "turtle": (lambda p: C.turtle(p, scale=0.85), 1.0),
    "manta": (lambda p: C.manta(p, scale=0.62), 1.0),
    "jelly": (lambda p: C.jelly(p), 1.0),
    "jelly_s": (lambda p: C.jelly(p, scale=0.7, tint=(140, 170, 240)), 1.0),
    "parrot": (lambda p: C.fish(C.FISH["parrot"], p), 1.0),
    "tang": (lambda p: C.fish(C.FISH["tang"], p), 1.0),
    "angel": (lambda p: C.fish(C.FISH["angel"], p), 1.0),
    "clown": (lambda p: C.fish(C.FISH["clown"], p), 1.0),
    "damsel": (lambda p: C.fish(C.FISH["damsel"], p), 1.0),
    "sardine": (lambda p: C.fish(C.FISH["sardine"], p), 1.0),
    "sardine_far": (lambda p: C.fish(C.FISH["sardine"], p, scale=0.6), 1.0),
}

# crossing swimmers: sprite, layer, fog, y (fraction of H), direction, laps per loop, start offset, swim cycles per
# loop, bob amplitude px, bob cycles
SWIMMERS = [
    ("shark_far", "far", 0.62, 0.50, -1, 1, 0.10, 30, 10, 2),
    ("manta", "mid", 0.52, 0.13, -1, 1, 0.55, 14, 16, 1),
    ("turtle", "mid", 0.14, 0.27, 1, 1, 0.30, 16, 30, 1),
    ("shark", "mid", 0.20, 0.40, 1, 1, 0.82, 24, 14, 2),
    ("parrot", "front", 0.16, 0.70, -1, 1, 0.20, 50, 8, 3),
    ("parrot", "front", 0.24, 0.64, 1, 1, 0.70, 48, 6, 2),
    ("tang", "front", 0.11, 0.74, 1, 2, 0.05, 70, 6, 4),
    ("tang", "front", 0.16, 0.69, 1, 2, 0.12, 74, 7, 3),
    ("tang", "front", 0.20, 0.60, -1, 2, 0.48, 72, 8, 3),
    ("angel", "front", 0.14, 0.77, -1, 1, 0.62, 40, 5, 2),
    ("angel", "front", 0.22, 0.66, 1, 1, 0.40, 42, 7, 3),
]
# hovering fish: sprite, layer, fog, centre x, centre y (fractions), radius x, radius y (px), x cycles, y cycles, phase
HOVERERS = [
    ("clown", "front", 0.08, 0.6, 0.79, 70, 26, 3, 5, 0.0),
    ("clown", "front", 0.08, 0.61, 0.80, 54, 20, 4, 7, 2.1),
    ("damsel", "front", 0.12, 0.24, 0.80, 90, 30, 2, 3, 0.7),
    ("damsel", "front", 0.12, 0.25, 0.79, 70, 36, 3, 4, 2.9),
    ("damsel", "front", 0.14, 0.81, 0.82, 80, 24, 2, 5, 1.4),
    ("damsel", "front", 0.14, 0.80, 0.80, 60, 30, 3, 2, 4.0),
    ("damsel", "front", 0.13, 0.42, 0.83, 66, 22, 4, 3, 5.1),
]
# schools: sprite, layer, fog, y, direction, laps, start offset, members, spread x, spread y, swim cycles
SCHOOLS = [
    ("sardine", "mid", 0.30, 0.47, -1, 2, 0.15, 64, 360, 110, 90),
    ("sardine", "mid", 0.36, 0.20, 1, 1, 0.60, 48, 300, 90, 88),
    ("sardine_far", "far", 0.66, 0.36, 1, 1, 0.35, 70, 420, 120, 96),
]
# jellyfish rising behind the reef: sprite, fog, x, laps, start offset, pulses per loop, drift amplitude
JELLIES = [
    ("jelly", 0.30, 0.34, 1, 0.1, 32, 40),
    ("jelly_s", 0.45, 0.72, 1, 0.55, 36, 30),
    ("jelly_s", 0.52, 0.52, 1, 0.8, 28, 26),
]

F = None                                                   # per-process scene data


def src_hash():
    h = hashlib.md5()
    for f in ("creatures.py", "reef.py", "backdrop.py"):
        h.update(open(os.path.join(HERE, f), "rb").read())
    return h.hexdigest()


def build_cache():
    os.makedirs(CACHE, exist_ok=True)
    stamp = os.path.join(CACHE, "version.txt")
    if os.path.exists(stamp) and open(stamp).read() == src_hash():
        return
    t0 = time.time()
    print("building scene cache (reef layers + swim cycles)...", flush=True)
    layers = R.build()
    water, far = layers["water"], layers["far"]
    base = water * (1 - far[..., 3:]) + far[..., :3] * far[..., 3:]
    np.save(os.path.join(CACHE, "base.npy"), base.astype(np.float32))
    np.save(os.path.join(CACHE, "water.npy"), water.astype(np.float32))
    np.save(os.path.join(CACHE, "farclear.npy"), (1 - far[..., 3]).astype(np.float32))
    for k in ("mid", "near", "receiver"):
        np.save(os.path.join(CACHE, k + ".npy"), layers[k].astype(np.float32))
    for name, (fn, _) in SPRITES.items():
        frames = np.stack([fn(i / P) for i in range(P)])
        np.save(os.path.join(CACHE, f"sp_{name}.npy"), frames)
        print(f"  {name:12s} {frames.shape[2]}x{frames.shape[1]}", flush=True)
    open(stamp, "w").write(src_hash())
    print(f"cache built in {time.time() - t0:.0f}s", flush=True)


def init_fields():
    global F
    ld = lambda k: np.load(os.path.join(CACHE, k + ".npy"), mmap_mode="r")  # noqa: E731
    f = {k: ld(k) for k in ("base", "water", "farclear", "mid", "near", "receiver")}
    f["sp"] = {n: ld("sp_" + n) for n in SPRITES}
    f["plants"] = R.plant_specs()
    rng = np.random.default_rng(21)
    f["school_members"] = [(rng.normal(0, 1, (s[7], 2)) * 0.55).clip(-1.6, 1.6) for s in SCHOOLS]
    f["school_jit"] = [rng.random((s[7], 4)) for s in SCHOOLS]
    n = 260                                                 # marine snow: x0, y0, sink laps, drift amp, phase, size, alpha
    f["snow"] = np.stack([rng.random(n) * W, rng.random(n) * H, rng.integers(1, 3, n), rng.random(n) * 40 + 10,
                          rng.random(n) * TAU, rng.random(n) * 1.2 + 0.7, rng.random(n) * 0.25 + 0.12], 1)
    f["bubbles"] = [(0.255 * W, H * 0.83, 9, 2), (0.405 * W, H * 0.86, 7, 3), (0.835 * W, H * 0.84, 10, 2),
                    (0.06 * W, H * 0.9, 6, 3)]          # stream x, y, bubbles, laps
    ly, lx = np.mgrid[0:LH, 0:LW].astype(np.float32)
    f["lx"], f["ly"] = lx, ly
    F = f


# ------------------------------------------------------------------ helpers
def blit(img, sprite, x, y, fog, flip=False, alpha=1.0):
    """composite an RGBA uint8 sprite (top-left at x, y), fogged toward the local water colour"""
    h, w = sprite.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sp = sprite[:, ::-1] if flip else sprite
    s = sp[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32) / 255
    a = s[..., 3:] * alpha
    rgb = s[..., :3]
    if fog:
        rgb = rgb * (1 - fog) + F["water"][y0:y1, x0:x1] * fog
    img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - a) + rgb * a


def phase_index(cycles, t, offset=0.0):
    return int(round((cycles * t + offset) * P)) % P


def splat(img, x, y, r, col, a):
    R_ = int(r * 3) + 2
    ix, iy = int(x), int(y)
    xa, xb, ya, yb = max(0, ix - R_), min(W, ix + R_ + 1), max(0, iy - R_), min(H, iy + R_ + 1)
    if xb <= xa or yb <= ya:
        return
    gx = np.arange(xa, xb, dtype=np.float32) - x
    gy = np.arange(ya, yb, dtype=np.float32) - y
    g = np.exp(-(gy[:, None] ** 2 + gx[None, :] ** 2) / (r * r)) * a
    img[ya:yb, xa:xb] += g[..., None] * col


def up(a):
    return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((W, H), Image.BILINEAR))


# ------------------------------------------------------------------ light
def caustics(th):
    lx, ly = F["lx"], F["ly"]
    c1 = np.sin(lx * 0.19 + 2.0 * np.sin(ly * 0.12 + 5 * th) + 7 * th)
    c2 = np.sin(ly * 0.23 + 2.2 * np.sin(lx * 0.09 - 4 * th) - 5 * th + 1.3)
    c3 = np.sin((lx + ly) * 0.14 + 1.5 * np.sin(lx * 0.05 + ly * 0.07 + 7 * th) + 2.1)
    return np.exp(-((c1 + c2 + c3) ** 2) / 0.25) * 0.8


def rays(th):
    lx, ly = F["lx"], F["ly"]
    out = np.zeros((LH, LW), np.float32)
    for j, (bx, wdt, k, ph, st) in enumerate(((0.18, 22, 1, 0.0, 0.8), (0.33, 34, 2, 1.7, 1.0), (0.47, 18, 1, 3.1, 0.7),
                                              (0.58, 30, 3, 4.2, 0.9), (0.74, 24, 2, 5.5, 0.75), (0.88, 16, 1, 2.4, 0.6))):
        x = bx * LW + 14 * math.sin(k * th + ph)
        p = (lx - x) * math.cos(0.32) + (ly) * math.sin(0.32)
        inten = st * (0.55 + 0.45 * math.cos(k * th + ph * 1.3)) * (0.75 + 0.25 * math.cos(3 * th + j))
        out += inten * np.exp(-(p / wdt) ** 2)
    return out * np.clip(1 - ly / (LH * 0.95), 0, 1) ** 1.6


# ------------------------------------------------------------------ frame
def frame(i, N):
    th = TAU * i / N                     # deliberately NOT wrapped: check() relies on this
    t = i / N
    f = F
    ray = up(rays(th))
    img = np.array(f["base"]) + (ray * f["farclear"])[..., None] * np.array([0.065, 0.14, 0.17], np.float32)

    groups = {"far": [], "mid": [], "front": []}
    for (sp, layer, fog, yf, d, laps, x0, cyc, bob, bk) in SWIMMERS:
        frames = f["sp"][sp]
        w, h = frames.shape[2], frames.shape[1]
        span = W + 2 * w
        x = ((x0 + d * laps * t) % 1.0) * span - w
        y = yf * H - h / 2 + bob * math.sin(bk * th + x0 * TAU)
        groups[layer].append((frames[phase_index(cyc, t, x0)], x, y, fog, d < 0))
    for (sp, layer, fog, cx, cy, rx, ry, kx, ky, ph) in HOVERERS:
        frames = f["sp"][sp]
        w, h = frames.shape[2], frames.shape[1]
        x = cx * W + rx * math.sin(kx * th + ph) - w / 2
        y = cy * H + ry * math.sin(ky * th + ph * 1.7) - h / 2
        facing_left = math.cos(kx * th + ph) < 0
        groups[layer].append((frames[phase_index(kx * 18, t, ph / TAU)], x, y, fog, facing_left))
    for si, (sp, layer, fog, yf, d, laps, x0, n, sx, sy, cyc) in enumerate(SCHOOLS):
        frames = f["sp"][sp]
        w, h = frames.shape[2], frames.shape[1]
        span = W + 2 * sx + 2 * w
        cx = ((x0 + d * laps * t) % 1.0) * span - sx - w
        cy = yf * H + 40 * math.sin(th + x0 * TAU)
        stretch = 1 + 0.25 * math.sin(2 * th + si)
        for (mx, my), jt in zip(f["school_members"][si], f["school_jit"][si]):
            jx = 18 * math.sin(int(1 + jt[0] * 3) * th + jt[1] * TAU)
            jy = 12 * math.sin(int(1 + jt[2] * 3) * th + jt[3] * TAU)
            groups[layer].append((frames[phase_index(cyc, t, jt[1])], cx + mx * sx * stretch + jx - w / 2,
                                  cy + my * sy / stretch + jy - h / 2, fog, d < 0))
    for (sp, fog, xf, laps, y0, cyc, drift) in JELLIES:
        frames = f["sp"][sp]
        w, h = frames.shape[2], frames.shape[1]
        span = H + h + 200
        y = H + 100 - ((y0 + laps * t) % 1.0) * span + 18 * math.sin(cyc * th)
        x = xf * W + drift * math.sin(th + y0 * TAU) - w / 2
        groups["mid"].insert(0, (frames[phase_index(cyc, t, y0)], x, y, fog, False))     # jellies sit furthest back

    for item in groups["far"]:
        blit(img, *item)
    for item in groups["mid"]:
        blit(img, *item)
    mid = f["mid"]
    img = img * (1 - mid[..., 3:]) + mid[..., :3] * mid[..., 3:]
    caus = up(caustics(th))
    img += (caus * f["receiver"] * 0.16)[..., None] * np.array([0.55, 0.85, 0.9], np.float32)
    top = np.clip(1 - np.arange(H, dtype=np.float32) / (H * 0.35), 0, 1)[:, None] ** 2
    img += (caus * top * 0.03)[..., None] * np.array([0.6, 0.9, 1.0], np.float32)
    for item in groups["front"]:
        blit(img, *item)
    pl = R.draw_plants(th, f["plants"], PLANT_Y0).astype(np.float32) / 255
    pa = pl[..., 3:]
    prgb = pl[..., :3] * 0.8 + f["water"][PLANT_Y0:] * 0.2
    img[PLANT_Y0:] = img[PLANT_Y0:] * (1 - pa) + prgb * pa
    near = f["near"]
    img = img * (1 - near[..., 3:]) + near[..., :3] * near[..., 3:]

    # marine snow and bubbles
    for (x0, y0, laps, amp, ph, sz, a) in f["snow"]:
        y = (y0 + t * laps * (H + 20)) % (H + 20) - 10
        x = (x0 + amp * math.sin(th + ph)) % W
        splat(img, x, y, sz, np.array([0.7, 0.85, 0.9], np.float32), a)
    for (bx, by, n, laps) in f["bubbles"]:
        for b in range(n):
            u = (t * laps + b / n) % 1.0
            y = by - u * by * 0.9
            x = bx + 10 * math.sin(TAU * (u * 6) + b) + 30 * u
            r = 2.5 + 4.5 * u
            fade = min(1.0, u * 8) * (1 - u) ** 0.5
            splat(img, x, y, r, np.array([0.35, 0.55, 0.6], np.float32), 0.35 * fade)
            splat(img, x - r * 0.3, y - r * 0.3, r * 0.35, np.array([0.8, 0.95, 1.0], np.float32), 0.6 * fade)

    img += (ray * 0.35)[..., None] * np.array([0.045, 0.09, 0.11], np.float32)
    rng = np.random.default_rng(i % N)                       # dither (same pattern for frame N and frame 0)
    img += (rng.random((H, W, 1), np.float32) - 0.5) / 255
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


def _work(args):
    return frame(*args).tobytes()


def stills(N):
    build_cache()
    init_fields()
    os.makedirs(OUT_DIR, exist_ok=True)
    for i in (0, N // 4, N // 2):
        t0 = time.time()
        im = frame(i, N)
        Image.fromarray(im).save(os.path.join(OUT_DIR, f"still_{i:04d}.png"))
        lum = (0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]) / 255
        print(f"frame {i}: mean luminance {lum.mean():.3f}, 99th pct {np.percentile(lum, 99):.3f}  ({time.time() - t0:.1f}s)")
    print("creature sheet", C.sheet(os.path.join(OUT_DIR, "creature_sheet.png")))


def check(N):
    build_cache()
    init_fields()
    a0, aN = frame(0, N).astype(int), frame(N, N).astype(int)
    print("frame N vs frame 0 (0 = perfect loop): max diff", int(np.abs(a0 - aN).max()),
          " pixels differing:", int((a0 != aN).any(-1).sum()))
    last, second = frame(N - 1, N).astype(int), frame(1, N).astype(int)
    print("mean step last->first:", round(float(np.abs(a0 - last).mean()), 3),
          " typical step 0->1:", round(float(np.abs(second - a0).mean()), 3))


def render(N, fps, encoder, name, workers):
    build_cache()
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, name)
    venc = (["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "film",
             "-x264-params", "aq-mode=3:keyint=%d" % (fps * 2)] if encoder == "libx264" else
            ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "17",
             "-b:v", "0", "-g", str(fps * 2)])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", *venc, "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    with Pool(workers, initializer=init_fields) as pool:
        for n, buf in enumerate(pool.imap(_work, ((i, N) for i in range(N)), chunksize=1)):
            p.stdin.write(buf)
            if n % 60 == 0:
                print(f"  frame {n}/{N}  {time.time() - t0:.0f}s", flush=True)
    p.stdin.close()
    p.wait()
    print(f"wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["stills", "check", "render"])
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--seconds", type=int, default=40)
    ap.add_argument("--encoder", default="libx264", choices=["libx264", "nvenc"])
    ap.add_argument("--name", default=theme.BACKDROP_FILE)
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    N = a.fps * a.seconds
    if a.mode == "stills":
        stills(N)
    elif a.mode == "check":
        check(N)
    else:
        render(N, a.fps, a.encoder, a.name, a.workers)
