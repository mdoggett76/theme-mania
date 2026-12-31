"""Reactor's animated backdrop for DeskScapes: an abstract, seamlessly looping video
in the skin's palette.

Seamless loop: every moving part is driven by theta = 2*pi*i/N and only ever uses
whole-number multiples of theta (cos(k*theta), positions that wrap exactly k
screens per loop, ...). So frame N would be identical to frame 0: when the video
restarts, the jump from the last frame to the first is just one more ordinary step.

Usage:
  python tools/backdrop.py stills            # a few PNG frames to preview/backdrop/
  python tools/backdrop.py check             # prove the loop closes (frame N == frame 0)
  python tools/backdrop.py render [--fps 30 --seconds 30 --encoder libx264]
"""
import argparse
import math
import os
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from palette import BG_0, GREEN, RED_HI  # noqa: E402
import theme  # noqa: E402

OUT_DIR = theme.build("backdrop")
W, H = 2560, 1440
TAU = 2 * math.pi
SEED = 7
HEX = 58.0          # hexagon circumradius (px)

F = None            # per-process static fields


def c01(c):
    return np.array(c[:3], np.float32) / 255.0


def ramp_colour(u):
    """Green -> red mix (gamma-correct so the middle glows amber, not olive)."""
    s = np.clip((u - 0.5) * 1.5 + 0.5, 0, 1)
    s = s * s * (3 - 2 * s)
    g, r = c01(GREEN) ** 2.2, c01(RED_HI) ** 2.2
    mix = g * (1 - s[..., None]) + r * s[..., None]
    return mix ** (1 / 2.2)


def init_fields():
    global F
    rng = np.random.default_rng(SEED)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    f = {}
    f["ramp"] = ramp_colour(x / W * 0.85 + (1 - y / H) * 0.15).astype(np.float32)

    # background: near-black with a faint green (top-left) / red (bottom-right) wash + vignette
    bg = np.broadcast_to(c01(BG_0), (H, W, 3)).astype(np.float32) * 0.85
    d = np.clip(((x / W) - (y / H) * 0.4 + 0.2), 0, 1)[..., None]
    bg += (c01(GREEN) * (1 - d) * 0.025 + c01(RED_HI) * d * 0.025)
    vig = 1 - 0.45 * (((x / W - 0.5) * 1.6) ** 2 + ((y / H - 0.5) * 1.8) ** 2)
    f["bg"] = bg * np.clip(vig, 0.4, 1)[..., None]
    f["dither"] = (rng.random((H, W, 1), np.float32) - 0.5) / 255.0

    # flat-top hexagon grid: nearest cell per pixel (cube rounding) + distance to its edge
    s3 = math.sqrt(3)
    q = (2 / 3 * x) / HEX
    r = (-x / 3 + s3 / 3 * y) / HEX
    cx_, cz_ = q, r
    cy_ = -q - r
    rx, ry, rz = np.round(cx_), np.round(cy_), np.round(cz_)
    dx, dy, dz = np.abs(rx - cx_), np.abs(ry - cy_), np.abs(rz - cz_)
    m1 = (dx > dy) & (dx > dz)
    m2 = ~m1 & (dy > dz)
    rx = np.where(m1, -ry - rz, rx)
    rz = np.where(~m1 & ~m2, -rx - ry, rz)
    qi, ri = rx.astype(np.int32), rz.astype(np.int32)
    ccx = HEX * 1.5 * qi
    ccy = HEX * s3 * (ri + qi / 2)
    lx, ly = np.abs(x - ccx), np.abs(y - ccy)
    hd = np.maximum(ly, (lx * s3 + ly) / 2)
    e = HEX * s3 / 2 - hd                       # 0 on the edge, grows inward
    f["hex_line"] = (np.exp(-(e / 0.9) ** 2) + 0.22 * np.exp(-np.maximum(e, 0) / 6)).astype(np.float32)
    f["hex_fill"] = np.clip(e / 6, 0, 1).astype(np.float32)
    qmin, rmin = qi.min(), ri.min()
    nr = ri.max() - rmin + 1
    cid = (qi - qmin) * nr + (ri - rmin)
    f["cell"] = cid.astype(np.int32)
    ncell = int(cid.max()) + 1
    cq = np.arange(ncell) // nr + qmin
    cr = np.arange(ncell) % nr + rmin
    f["cell_x"] = (HEX * 1.5 * cq).astype(np.float32)
    f["cell_y"] = (HEX * s3 * (cr + cq / 2)).astype(np.float32)
    f["cell_phase"] = rng.random(ncell).astype(np.float32) * TAU
    f["cell_spark"] = (rng.random(ncell) < 0.10).astype(np.float32)   # 10% twinkle
    f["cell_k"] = rng.integers(1, 4, ncell).astype(np.float32)        # whole cycles per loop
    # grid is strongest top-left & bottom-right corners, quiet in the middle
    gm = 0.35 + 0.65 * np.clip(np.abs((x / W - 0.5) + (y / H - 0.5)) * 1.4, 0, 1)
    f["grid_mask"] = gm.astype(np.float32)

    # ribbons: (baseline, slope, amp1, freq1, k1, amp2, freq2, k2, k3, phase, strength)
    f["ribbons"] = [
        (0.60, -0.30, 70, 0.9, 1, 34, 2.3, -2, 1, 0.0, 1.00),
        (0.66, -0.26, 90, 0.7, -1, 28, 1.9, 3, -1, 1.7, 0.80),
        (0.55, -0.34, 55, 1.2, 2, 22, 2.8, -1, 1, 3.1, 0.65),
        (0.72, -0.22, 110, 0.6, 1, 40, 1.5, 2, -1, 4.4, 0.55),
        (0.50, -0.38, 45, 1.5, -2, 18, 3.3, 1, 2, 5.2, 0.45),
    ]
    # embers: x0, y0, vertical laps per loop, sway amp, sway cycles, phase, size, brightness, twinkle k
    n = 170
    f["emb"] = np.stack([
        rng.random(n) * W, rng.random(n) * (H + 40),
        rng.integers(1, 3, n), rng.random(n) * 60 + 10, rng.integers(1, 4, n),
        rng.random(n) * TAU, rng.random(n) * 1.4 + 0.8, rng.random(n) * 0.6 + 0.4,
        rng.integers(2, 7, n)], 1).astype(np.float32)
    F = f


def gauss1d(n, c, s):
    a = np.arange(n, dtype=np.float32)
    return np.exp(-((a - c) / s) ** 2)


def frame(i, N):
    th = TAU * i / N          # deliberately NOT wrapped: check() relies on this
    f = F
    light = np.zeros((H, W), np.float32)      # intensity tinted by the green->red ramp
    white = np.zeros((H, W), np.float32)      # hot cores, added to all channels

    # hex grid: two travelling diagonal waves + sparse twinkling cells
    p1 = (f["cell_x"] * 0.8 + f["cell_y"] * 0.6) / 900 * TAU - 1 * th
    p2 = (f["cell_x"] * -0.5 + f["cell_y"] * 0.87) / 1300 * TAU + 2 * th
    wave = (0.5 + 0.5 * np.cos(p1)) ** 10 + 0.7 * (0.5 + 0.5 * np.cos(p2)) ** 12
    tw = f["cell_spark"] * (0.5 + 0.5 * np.cos(f["cell_k"] * th + f["cell_phase"])) ** 16
    cv = (wave * 0.30 + tw * 0.55).astype(np.float32)[f["cell"]]
    light += f["grid_mask"] * (f["hex_line"] * (0.05 + cv) + f["hex_fill"] * cv * 0.10)

    # ribbons (each a fan of 4 strands), computed only in the rows they can reach
    xs = np.arange(W, dtype=np.float32) / W
    for (b, sl, a1, f1, k1, a2, f2, k2, k3, ph, st) in f["ribbons"]:
        for sidx in range(4):
            o = sidx * 0.32
            yc = (H * (b + sl * (xs - 0.5)) + 30 * math.sin(k3 * th + ph)
                  + a1 * (1 - 0.07 * sidx) * np.sin(TAU * f1 * xs + k1 * th + ph + o)
                  + a2 * np.sin(TAU * f2 * xs + k2 * th + ph * 1.3 + o * 1.5))
            pulse = 0.55 + 0.45 * np.cos(TAU * 1.5 * xs - (k1 or 1) * 2 * th + ph)
            y0 = int(max(0, yc.min() - 120)); y1 = int(min(H, yc.max() + 120))
            if y1 <= y0:
                continue
            d = np.abs(np.arange(y0, y1, dtype=np.float32)[:, None] - yc[None, :])
            core_w = 1.1 if sidx == 0 else 0.8
            amp = st * (1.0 if sidx == 0 else 0.42)
            core = np.exp(-(d / core_w) ** 2)
            glow = np.exp(-d / (22 if sidx == 0 else 12))
            light[y0:y1] += amp * pulse * (0.85 * core + 0.16 * glow)
            white[y0:y1] += amp * pulse * 0.35 * core * (sidx == 0)

    # embers rising: wrap vertically an exact number of times per loop
    t = i / N
    for (x0, y0, laps, sa, sk, ph, sz, br, tk) in f["emb"]:
        yy = (y0 - t * laps * (H + 40)) % (H + 40) - 20
        xx = (x0 + sa * math.sin(sk * th + ph)) % W
        fade = min(1.0, max(0.0, min(yy + 20, H - yy) / 160))
        a = br * fade * (0.35 + 0.65 * (0.5 + 0.5 * math.cos(tk * th + ph)) ** 2)
        if a < 0.01:
            continue
        R = 9
        ix, iy = int(xx), int(yy)
        xa, xb, ya, yb = max(0, ix - R), min(W, ix + R + 1), max(0, iy - R), min(H, iy + R + 1)
        if xb <= xa or yb <= ya:
            continue
        gx = np.arange(xa, xb, dtype=np.float32) - xx
        gy = np.arange(ya, yb, dtype=np.float32) - yy
        d2 = gy[:, None] ** 2 + gx[None, :] ** 2
        spr = a * (np.exp(-d2 / (sz ** 2)) * 0.9 + np.exp(-d2 / (4.5 * sz) ** 2) * 0.12)
        light[ya:yb, xa:xb] += spr
        white[ya:yb, xa:xb] += spr * 0.25

    # two slow coloured glows (separable gaussians: cheap)
    rgb = f["bg"].copy()
    for col, cx, cy, amp in ((GREEN, 0.28 + 0.10 * math.cos(th), 0.40 + 0.08 * math.sin(2 * th), 0.10),
                             (RED_HI, 0.74 + 0.09 * math.cos(th + 2.2), 0.62 + 0.10 * math.sin(th + 1.0), 0.085)):
        gb = np.outer(gauss1d(H, cy * H, 0.38 * H), gauss1d(W, cx * W, 0.30 * W))
        rgb += (amp * gb)[..., None] * c01(col)

    rgb += light[..., None] * f["ramp"] + white[..., None]
    rgb += f["dither"]
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)


def _work(args):
    return frame(*args).tobytes()


def stills(N):
    from PIL import Image
    os.makedirs(OUT_DIR, exist_ok=True)
    init_fields()
    for i in (0, N // 4, N // 2):
        im = frame(i, N)
        Image.fromarray(im).save(os.path.join(OUT_DIR, f"still_{i:04d}.png"))
        lum = (0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]) / 255
        print(f"frame {i}: mean luminance {lum.mean():.3f}, 99th pct {np.percentile(lum, 99):.3f}")


def check(N):
    init_fields()
    a0, aN = frame(0, N).astype(int), frame(N, N).astype(int)
    # frame() does not wrap i, so this evaluates every motion term at t = 1 exactly
    print("frame N vs frame 0 (0 = perfect loop): max diff", int(np.abs(a0 - aN).max()),
          " pixels differing:", int((a0 != aN).any(-1).sum()))
    last, first, second = frame(N - 1, N).astype(int), a0, frame(1, N).astype(int)
    print("mean step last->first:", round(float(np.abs(first - last).mean()), 3),
          " typical step 0->1:", round(float(np.abs(second - first).mean()), 3))


def render(N, fps, encoder, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, name)
    ff = "ffmpeg"
    venc = (["-c:v", "libx264", "-preset", "slow", "-crf", "15", "-tune", "film",
             "-x264-params", "aq-mode=3:keyint=%d" % (fps * 2)] if encoder == "libx264" else
            ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "16",
             "-b:v", "0", "-g", str(fps * 2)])
    cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", *venc,
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    with Pool(16, initializer=init_fields) as pool:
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
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--encoder", default="libx264", choices=["libx264", "nvenc"])
    ap.add_argument("--name", default=theme.BACKDROP_FILE)
    a = ap.parse_args()
    N = a.fps * a.seconds
    if a.mode == "stills":
        stills(N)
    elif a.mode == "check":
        check(N)
    else:
        render(N, a.fps, a.encoder, a.name)
