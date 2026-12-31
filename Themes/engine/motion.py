"""Turn one still picture into a seamlessly looping animated backdrop video.

The theme creator hands this tool a picture (the user's own, or one an AI painted) and a
list of gentle effects.  It writes an H.264 mp4 that DeskScapes plays as an animated
wallpaper, in the same format as the library's rendered backdrops (2560x1440, 30 fps,
yuv420p, High profile).

    python -I engine/motion.py <picture> <out.mp4> --effects drift,snow
           [--seconds 20] [--fps 30] [--size 2560x1440] [--strength 0.5] [--seed 1]
           [--preview] [--check] [--ffmpeg <path>] [--threads N] [--workers N]
           [--wind 0.35] [--shimmer-where lower|bright|all] [--shimmer-top 0.55]
           [--embers-from auto|bright|bottom] [--no-sparkles]
    python -I engine/motion.py --check <out.mp4>

Effects (any mix; one effect can be given its own strength as "snow:0.8"):

    drift    slow pan and zoom "breathing" along a closed path
    shimmer  water ripple in the lower part, or heat ripple over the bright parts
    twinkle  the picture's own small bright points shimmer, plus sparse sparkles
    clouds   soft light and shadow drifting across the picture ("haze" is the same)
    fog      slow drifting layers of mist
    rain     thin streaks with a slight wind, in depth layers
    snow     soft flakes in depth layers with a gentle sway
    embers   rising sparks that flicker and fade

Every effect is exactly periodic over the loop, so the frame after the last one is the
first one again:

  * motions are whole numbers of cycles over the loop (sines and wrapped positions);
  * particles live on a wrap-around strip that is a little larger than the screen, so
    they leave and re-enter out of sight;
  * the mist and cloud noise scrolls at any speed by cross-fading two copies of the
    same field that are exactly one loop apart.

`check()` proves it: it renders frame number N (one past the end) in memory and compares
it with frame 0, then compares the step across the wrap in the finished file with an
ordinary step between two neighbouring frames.

Frames are made with numpy and Pillow only and piped as raw RGB to ffmpeg (libx264, on
the processor; nothing here touches the graphics card).  ffmpeg is taken from --ffmpeg,
then the THEME_FFMPEG environment variable, then PATH.

From another program (for example a Tk app, in a worker thread):

    import motion
    motion.render(picture, out, "drift,snow", seconds=20, strength=0.5,
                  progress=lambda f: ..., cancel=threading_event)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps

# The order the effects are applied in.  The first three move with the picture; the rest
# are laid over the screen.
EFFECTS = ("twinkle", "drift", "shimmer", "clouds", "fog", "rain", "snow", "embers")
ALIASES = {"haze": "clouds", "cloud": "clouds", "mist": "fog", "sparkle": "twinkle",
           "ripple": "shimmer", "heat": "shimmer", "pan": "drift", "kenburns": "drift"}

DEFAULT_OPTIONS = {
    "wind": 0.35,               # -1..1: slant of the rain and the way mist and clouds travel
    "shimmer_where": "lower",   # lower = water ripple low down, bright = heat over bright parts, all
    "shimmer_top": 0.55,        # where the water ripple starts, as a fraction of the height
    "embers_from": "auto",      # auto, bright (rise from the bright parts) or bottom
    "sparkles": True,           # twinkle: add the small star-shaped glints
}

TAU = 2.0 * math.pi


class Cancelled(Exception):
    """Raised inside render() when the caller sets the cancel event."""


# ----------------------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------------------

def find_ffmpeg(ffmpeg=None):
    """The ffmpeg to use: the one given, then THEME_FFMPEG, then the one on PATH."""
    for cand in (ffmpeg, os.environ.get("THEME_FFMPEG"), shutil.which("ffmpeg")):
        if cand and (os.path.isfile(cand) or shutil.which(cand)):
            return str(cand)
    raise RuntimeError("ffmpeg was not found (give --ffmpeg, set THEME_FFMPEG, or put it on PATH)")


def _no_window():
    """Stops a console window flashing up when a windowed app starts ffmpeg."""
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


def parse_effects(effects, strength=0.5):
    """'drift,snow:0.8' or a list -> {name: strength}, with unknown names refused."""
    if isinstance(effects, dict):
        items = list(effects.items())
    else:
        if isinstance(effects, str):
            effects = [e for e in re.split(r"[,+\s]+", effects) if e]
        items = []
        for e in effects:
            name, _, own = str(e).partition(":")
            items.append((name, float(own) if own else None))
    out = {}
    for name, own in items:
        name = ALIASES.get(name.strip().lower(), name.strip().lower())
        if name not in EFFECTS:
            raise ValueError(f"unknown effect '{name}' (choose from: {', '.join(EFFECTS)})")
        out[name] = float(np.clip(strength if own is None else own, 0.0, 1.5))
    return out


def parse_size(size):
    if isinstance(size, str):
        w, h = re.split(r"[xX,]", size)
        size = (int(w), int(h))
    w, h = int(size[0]), int(size[1])
    # H.264 with yuv420p needs even sizes.
    return (max(64, w - w % 2), max(64, h - h % 2))


def _smooth(a, b, x):
    """Smooth step from 0 at a to 1 at b."""
    x = np.clip((x - a) / (b - a), 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _cycles(seconds, period, least=1):
    """How many whole cycles fit the loop for a motion that should take `period` seconds."""
    return max(least, int(round(seconds / period)))


def load_picture(path, size, margin=(0, 0)):
    """Opens any common picture and cover-fits it (centre crop, Lanczos) to size + margins."""
    im = Image.open(path)
    try:
        im.draft("RGB", (size[0], size[1]))     # lets huge JPEGs decode at a sensible size
    except Exception:
        pass
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        back = Image.new("RGBA", im.size, (0, 0, 0, 255))
        im = Image.alpha_composite(back, im)
    im = im.convert("RGB")
    want = (size[0] + 2 * margin[0], size[1] + 2 * margin[1])
    return ImageOps.fit(im, want, Image.LANCZOS, centering=(0.5, 0.5))


# ----------------------------------------------------------------------------------------
# Looping noise for mist and clouds
# ----------------------------------------------------------------------------------------

class LoopNoise:
    """Soft noise that scrolls at any speed and still loops exactly.

    The field is built from its spectrum, so it can be slid by fractions of a pixel with
    no blur.  At loop position t (0..1) it is a blend of the field slid by shift*t and the
    same field slid by shift*(t-1): the second copy is exactly one loop behind, so at
    t = 1 the picture is the unshifted field again, the same as at t = 0.  The blend
    weights are cos and sin of a quarter turn, which keeps the contrast steady.
    """

    def __init__(self, rng, w, h, feature, stretch, shift):
        self.w, self.h = w, h
        fx = np.fft.rfftfreq(w)[None, :]            # cycles per low-res pixel
        fy = np.fft.fftfreq(h)[:, None]
        k = np.sqrt(fx ** 2 + (stretch * fy) ** 2) * w * feature
        amp = k / (1.0 + k * k) ** 1.9              # blobs about `feature` wide, soft detail
        spec = amp * (rng.normal(size=amp.shape) + 1j * rng.normal(size=amp.shape))
        spec[0, 0] = 0.0
        base = np.fft.irfft2(spec, s=(h, w))
        self.spec = (spec / base.std()).astype(np.complex64)
        # Phase ramps that slide the field by `shift` low-res pixels (x, y) over one loop.
        self.ramp = (-TAU * (fx * shift[0] + fy * shift[1])).astype(np.float32)

    def field(self, t):
        a = math.cos(0.5 * math.pi * t)
        b = math.sin(0.5 * math.pi * t)
        mix = a * np.exp(1j * self.ramp * t) + b * np.exp(1j * self.ramp * (t - 1.0))
        return np.fft.irfft2(self.spec * mix, s=(self.h, self.w)).astype(np.float32)


# ----------------------------------------------------------------------------------------
# Particle stamping
# ----------------------------------------------------------------------------------------

def _splat_dots(canvas, x, y, sigma, amp, radius):
    """Adds soft round dots to a float canvas at sub-pixel positions (all at once)."""
    ix = np.floor(x).astype(np.intp)
    iy = np.floor(y).astype(np.intp)
    off = np.arange(-radius, radius + 1)
    inv = 1.0 / sigma[:, None]
    gx = np.exp(-0.5 * ((off[None, :] - (x - ix)[:, None]) * inv) ** 2)
    gy = np.exp(-0.5 * ((off[None, :] - (y - iy)[:, None]) * inv) ** 2)
    vals = (amp[:, None] * gy)[:, :, None] * gx[:, None, :]
    idx = (iy[:, None, None] + off[None, :, None]) * canvas.shape[1] + (ix[:, None, None] + off[None, None, :])
    np.add.at(canvas.reshape(-1), idx.reshape(-1), vals.reshape(-1).astype(np.float32))


def _streak_sprite(dx, dy, length, width):
    """A rain streak along the direction (dx, dy): bright head, fading tail.

    Returned as the offsets and values of its lit pixels only, so stamping many of them
    touches few pixels.
    """
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    r = int(math.ceil(length / 2 + width * 2 + 1))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    along = xx * ux + yy * uy
    across = xx * -uy + yy * ux
    s = along / length + 0.5                           # 0 at the tail, 1 at the head
    body = np.clip(np.minimum(s / 0.15, (1.0 - s) / 0.08), 0.0, 1.0) * (0.35 + 0.65 * np.clip(s, 0, 1))
    val = body * np.exp(-0.5 * (across / (width * 0.5)) ** 2)
    keep = val > 0.02
    return (yy[keep].astype(np.intp), xx[keep].astype(np.intp), val[keep].astype(np.float32), r)


# ----------------------------------------------------------------------------------------
# The renderer
# ----------------------------------------------------------------------------------------

class Motion:
    """Everything worked out once for a picture and a set of effects; frame(i) draws frame i.

    frame() only reads what __init__ prepared, so several threads can draw frames at once.
    """

    def __init__(self, picture, effects, seconds=20, fps=30, size=(2560, 1440),
                 strength=0.5, seed=1, options=None):
        self.picture = str(picture)
        self.size = parse_size(size)
        self.W, self.H = self.size
        self.fps = int(fps)
        self.seconds = float(seconds)
        self.N = max(2, int(round(self.seconds * self.fps)))
        self.seconds = self.N / self.fps
        self.strength = float(strength)
        self.seed = int(seed)
        self.fx = parse_effects(effects, self.strength)
        self.options = dict(DEFAULT_OPTIONS)
        self.options.update({k: v for k, v in (options or {}).items() if v is not None})
        unknown = set(self.options) - set(DEFAULT_OPTIONS)
        if unknown:
            raise ValueError(f"unknown option(s): {', '.join(sorted(unknown))}")
        # Sizes below are written for a 1440-line picture and scaled to the real height.
        self.s = self.H / 1440.0
        self.area = (self.W * self.H) / (2560.0 * 1440.0)
        W, H, s = self.W, self.H, self.s

        # --- how much spare picture the moving effects need round the edge ---------------
        self.drift_m = 0.0
        self.shim_amp = 0.0
        pad = 0
        if "shimmer" in self.fx:
            q = self.fx["shimmer"]
            if self.options["shimmer_where"] == "lower":
                self.shim_amp = (1.2 + 5.5 * q) * s
            else:
                self.shim_amp = (0.6 + 2.6 * q) * s
            pad = int(math.ceil(self.shim_amp * 1.7)) + 3
        mx = my = pad
        if "drift" in self.fx:
            self.drift_m = 0.02 + 0.08 * self.fx["drift"]
            mx += int(math.ceil(W * self.drift_m / 2)) + 2
            my += int(math.ceil(H * self.drift_m / 2)) + 2
        self.pad = pad
        self.mx, self.my = mx, my

        src = load_picture(picture, self.size, (mx, my))
        self.Ws, self.Hs = src.size
        self.src = np.asarray(src, dtype=np.uint8).copy()
        self.src.setflags(write=False)
        self.warp = bool(mx or my)

        # A small brightness map of the picture, used to place and colour effects.
        self.lw = 320 if W >= 640 else max(32, W // 2)
        self.lh = max(8, int(round(self.lw * H / W)))
        small = src.resize((self.lw, self.lh), Image.BILINEAR)
        self.small = np.asarray(small, dtype=np.float32)
        self.small_lum = self.small @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32) / 255.0

        def rng(name):
            # Each effect has its own random stream, so adding one does not reshuffle another.
            return np.random.default_rng([self.seed, sum(name.encode()) * 7919 + len(name)])

        if "drift" in self.fx:
            self._init_drift(rng("drift"))
        if "shimmer" in self.fx:
            self._init_shimmer(rng("shimmer"))
        if "twinkle" in self.fx:
            self._init_twinkle(rng("twinkle"), src)
        if "clouds" in self.fx:
            self._init_clouds(rng("clouds"))
        if "fog" in self.fx:
            self._init_fog(rng("fog"))
        if "rain" in self.fx:
            self._init_rain(rng("rain"))
        if "snow" in self.fx:
            self._init_snow(rng("snow"))
        if "embers" in self.fx:
            self._init_embers(rng("embers"))

    # ---------------------------------------------------------------- settings as text
    def settings(self):
        """What is needed to draw the same frames again (stored inside the mp4)."""
        return {
            "tool": "motion.py", "v": 1,
            "picture": os.path.abspath(self.picture).replace("\\", "/"),
            "effects": ",".join(f"{k}:{v:g}" for k, v in self.fx.items()),
            "seconds": self.seconds, "fps": self.fps, "size": [self.W, self.H],
            "strength": self.strength, "seed": self.seed, "options": self.options,
        }

    # ---------------------------------------------------------------- drift
    def _init_drift(self, rng):
        self.drift_phase = rng.uniform(0, TAU, 3)

    def _view(self, t):
        """Where the screen looks in the (slightly larger) picture at loop position t.

        Returns (scale, x0, y0): picture pixels per screen pixel, and the picture position
        of the screen's top-left corner.  Without drift it is a plain centred window.
        """
        W, H = self.W, self.H
        if not self.drift_m:
            return 1.0, float(self.mx), float(self.my)
        m = self.drift_m
        ph = self.drift_phase
        # One slow zoom breath per loop.  The scale never drops below 1, so the picture is
        # never enlarged past its own pixels and stays sharp.
        v = 1.0 + m * (0.45 - 0.25 * math.cos(TAU * t + ph[0]))
        room_x = (self.mx - self.pad - 2) - (v - 1.0) * W / 2
        room_y = (self.my - self.pad - 2) - (v - 1.0) * H / 2
        # A closed, slightly lopsided oval that uses the room the zoom leaves free.
        px = 0.9 * room_x * math.sin(TAU * t + ph[1])
        py = 0.9 * room_y * math.sin(TAU * t + ph[1] + 1.9)
        return v, self.Ws / 2 - W / 2 * v + px, self.Hs / 2 - H / 2 * v + py

    # ---------------------------------------------------------------- shimmer
    def _init_shimmer(self, rng):
        W, H, s = self.W, self.H, self.s
        where = self.options["shimmer_where"]
        if where not in ("lower", "bright", "all"):
            raise ValueError("shimmer_where must be lower, bright or all")
        self.shim_where = where
        # The ripple is drawn by bending a grid of tiles; these are the grid lines.  PIL
        # handles tiles one at a time, so the grid is kept as coarse as the waves allow:
        # the waves are long from side to side, so tiles are wide, and only as short as
        # the ripples are tight.
        if where == "lower":
            top = float(self.options["shimmer_top"])
            xs = np.linspace(0, W, 41).round()
            ys = [0.0]
            while ys[-1] < H:
                d = (ys[-1] / H - top) / max(1e-3, 1.0 - top)
                if d < -0.12:
                    step = H / 24.0                              # above the water: nothing bends
                else:
                    # an eighth of the tightest ripple at this depth
                    step = TAU * (max(d, 0.0) + 0.12) / 9.5 * (1.0 - top) * H / 8.0
                ys.append(ys[-1] + max(4.0, step))
            ys = np.array(ys).round()
        else:
            xs = np.linspace(0, W, 65).round()
            ys = np.arange(0, H, max(4, int(round(9 * s))))
        xs = np.unique(np.clip(np.append(xs, W), 0, W))
        ys = np.unique(np.clip(np.append(ys, H), 0, H))
        self.gx, self.gy = xs.astype(np.float64), ys.astype(np.float64)
        self.g_boxes = [[(int(xs[i]), int(ys[j]), int(xs[i + 1]), int(ys[j + 1]))
                         for i in range(len(xs) - 1)] for j in range(len(ys) - 1)]
        sec = self.seconds
        if where == "lower":
            # Water: bands that are tight far away and wide close by, rolling towards the
            # viewer, mostly pushing the picture sideways.
            self.shim_waves = [
                # (weight, band count, cycles across, cycles over the loop, phase, part going down)
                (0.60, 6.0, 1.0, _cycles(sec, 4.2), rng.uniform(0, TAU), 0.30),
                (0.40, 9.5, -2.0, _cycles(sec, 3.0), rng.uniform(0, TAU), 0.25),
            ]
        else:
            # Heat: small ripples that rise.
            lines = self.Hs / (95.0 * s)
            self.shim_waves = [
                (0.55, lines, 3.0, _cycles(sec, 1.7), rng.uniform(0, TAU), 0.5),
                (0.45, lines * 1.45, -5.0, _cycles(sec, 1.25), rng.uniform(0, TAU), 0.5),
                (0.30, lines * 0.6, 7.0, _cycles(sec, 2.3), rng.uniform(0, TAU), 0.4),
            ]
            if where == "bright":
                # Where the picture is hot: its bright parts, spread out and lifted a little
                # because heat haze sits above its source.
                lum = Image.fromarray(np.uint8(np.clip(self.small_lum * 255, 0, 255)))
                rad = self.lw / 60.0
                lum = ImageChops.lighter(lum.filter(ImageFilter.GaussianBlur(rad)),
                                         ImageChops.offset(lum, 0, -int(rad * 2)).filter(ImageFilter.GaussianBlur(rad * 1.5)))
                a = np.asarray(lum, dtype=np.float32) / 255.0
                top = max(0.25, float(np.percentile(a, 99.5)))
                self.shim_mask = _smooth(0.18 * top, 0.7 * top, a)

    def _mesh(self, t):
        """The bent grid for PIL: screen tiles and the picture corners each one shows."""
        v, x0, y0 = self._view(t)
        SX = np.broadcast_to(x0 + self.gx[None, :] * v, (len(self.gy), len(self.gx))).copy()
        SY = np.broadcast_to(y0 + self.gy[:, None] * v, (len(self.gy), len(self.gx))).copy()
        u = SX / self.Ws
        w = SY / self.Hs
        if self.shim_where == "lower":
            top = float(self.options["shimmer_top"])
            d = np.clip((w - top) / max(1e-3, 1.0 - top), 0.0, 1.0)
            mask = _smooth(0.0, 0.18, d) * (0.45 + 0.55 * d)
            mask[d <= 0] = 0.0
            depth = np.log(d + 0.12)
        else:
            if self.shim_where == "bright":
                ix = np.clip((u * self.lw).astype(np.intp), 0, self.lw - 1)
                iy = np.clip((w * self.lh).astype(np.intp), 0, self.lh - 1)
                mask = self.shim_mask[iy, ix]
            else:
                mask = np.ones_like(u)
            depth = w
        dx = np.zeros_like(u)
        dy = np.zeros_like(u)
        for wt, bands, across, cyc, ph, down in self.shim_waves:
            if self.shim_where == "lower":
                arg = bands * depth + TAU * across * u - TAU * cyc * t + ph
            else:
                arg = TAU * (bands * depth + across * u + cyc * t) + ph
            dx += wt * np.sin(arg)
            dy += wt * down * np.cos(arg * 1.0 + 0.9)
        amp = self.shim_amp * mask
        SX = SX + amp * dx
        SY = SY + amp * dy
        quads = np.stack([SX[:-1, :-1], SY[:-1, :-1], SX[1:, :-1], SY[1:, :-1],
                          SX[1:, 1:], SY[1:, 1:], SX[:-1, 1:], SY[:-1, 1:]], axis=-1)
        # Tiles that are not bent at all are joined into big ones (much quicker): whole
        # runs of rows first, then runs of tiles within a row.
        bent = mask > 0.002
        cell = bent[:-1, :-1] | bent[1:, :-1] | bent[1:, 1:] | bent[:-1, 1:]
        row_still = ~cell.any(axis=1)

        def big(j0, j1, i0, i1):
            """One tile covering rows j0..j1 and columns i0..i1 (end lines, inclusive)."""
            return ((int(self.gx[i0]), int(self.gy[j0]), int(self.gx[i1]), int(self.gy[j1])),
                    (float(SX[j0, i0]), float(SY[j0, i0]), float(SX[j1, i0]), float(SY[j1, i0]),
                     float(SX[j1, i1]), float(SY[j1, i1]), float(SX[j0, i1]), float(SY[j0, i1])))

        data = []
        j, nrows, ncols = 0, cell.shape[0], cell.shape[1]
        while j < nrows:
            if row_still[j]:
                k = j
                while k + 1 < nrows and row_still[k + 1]:
                    k += 1
                data.append(big(j, k + 1, 0, ncols))
                j = k + 1
                continue
            edges = np.flatnonzero(np.diff(cell[j].astype(np.int8))) + 1
            starts = [0, *edges.tolist()]
            ends = [*edges.tolist(), ncols]
            for a, b in zip(starts, ends):
                if cell[j, a]:
                    data.extend(zip(self.g_boxes[j][a:b], map(tuple, quads[j, a:b].tolist())))
                else:
                    data.append(big(j, j + 1, a, b))
            j += 1
        return data

    # ---------------------------------------------------------------- twinkle
    def _init_twinkle(self, rng, src):
        q = self.fx["twinkle"]
        s, sec = self.s, self.seconds
        Hs, Ws = self.Hs, self.Ws
        lum = src.convert("L")
        soft = lum.filter(ImageFilter.GaussianBlur(max(1.5, 5.0 * s)))
        # "Small and bright" = much brighter than its own blurred surroundings.
        peak = ImageChops.subtract(lum, soft)
        is_top = np.asarray(peak) == np.asarray(peak.filter(ImageFilter.MaxFilter(5)))
        d = np.asarray(peak, dtype=np.float32)
        R = max(2, int(round(7 * s)))                    # half-size of a twinkling patch
        R2 = max(4, int(round(15 * s)))                  # half-size of a sparkle glint
        edge = R2 + 1
        ok = is_top & (d >= 20)
        ok[:edge] = ok[-edge:] = False
        ok[:, :edge] = ok[:, -edge:] = False
        ys, xs = np.nonzero(ok)
        order = np.argsort(-d[ys, xs], kind="stable")[:20000]
        ys, xs = ys[order], xs[order]
        want = int(np.clip(420 * self.area * (0.5 + q), 12, 1500))

        def spaced(ys, xs, limit, gap, taken):
            """Keeps the strongest points that are at least `gap` apart (so patches never overlap)."""
            out = []
            for y, x in zip(ys.tolist(), xs.tolist()):
                cy, cx = y // gap, x // gap
                near = False
                for ny in (cy - 1, cy, cy + 1):
                    for nx in (cx - 1, cx, cx + 1):
                        for (py, px) in taken.get((ny, nx), ()):
                            if abs(py - y) < gap and abs(px - x) < gap:
                                near = True
                if near:
                    continue
                taken.setdefault((cy, cx), []).append((y, x))
                out.append((y, x))
                if len(out) >= limit:
                    break
            return np.array(out, dtype=np.intp).reshape(-1, 2)

        pts = spaced(ys, xs, want, 2 * R + 1, {})
        n = len(pts)
        self.tw_n = n
        off = np.arange(-R, R + 1)
        base_f = self.src.astype(np.float32)
        soft_rgb = np.asarray(src.filter(ImageFilter.GaussianBlur(max(1.5, 5.0 * s))), dtype=np.float32)
        if n:
            self.tw_iy = pts[:, 0][:, None, None] + off[None, :, None]
            self.tw_ix = pts[:, 1][:, None, None] + off[None, None, :]
            patch = base_f[self.tw_iy, self.tw_ix]                       # (n, P, P, 3)
            excess = np.maximum(0.0, patch - soft_rgb[self.tw_iy, self.tw_ix])
            g = np.exp(-0.5 * (off / (3.2 * s + 0.6)) ** 2)
            window = (g[:, None] * g[None, :])[None, :, :, None]
            self.tw_base = patch
            self.tw_excess = excess * window
            # Each point follows two slow sine waves with whole numbers of cycles.
            # (Kept in double precision so that frame N comes out the same as frame 0.)
            self.tw_k1 = rng.integers(_cycles(sec, 5.0), _cycles(sec, 2.2) + 1, n).astype(np.float64)
            self.tw_k2 = rng.integers(_cycles(sec, 2.0), _cycles(sec, 0.9) + 1, n).astype(np.float64)
            self.tw_p1 = rng.uniform(0, TAU, n)
            self.tw_p2 = rng.uniform(0, TAU, n)
            self.tw_amp = rng.uniform(0.55, 1.0, n) * (0.8 + 2.0 * q)

        # Sparkles: brief star-shaped glints.  They sit on the strongest points; a picture
        # with few points of its own gets some scattered over its bright areas instead
        # (glitter on snow, ice or water).
        self.sp_n = 0
        if self.options["sparkles"]:
            sp_want = int(np.clip(46 * self.area ** 0.5 * (0.5 + q), 4, 160))
            taken = {}
            sp = spaced(pts[:, 0], pts[:, 1], max(1, sp_want // 2) if n else 0, 2 * R2 + 1, taken) if n else np.zeros((0, 2), np.intp)
            need = sp_want - len(sp)
            if need > 0:
                wgt = np.clip(self.small_lum - np.percentile(self.small_lum, 60), 0, None) ** 2
                if wgt.sum() > 1e-6:
                    pick = rng.choice(wgt.size, size=need * 6, p=(wgt / wgt.sum()).ravel())
                    yy = ((pick // self.lw + rng.uniform(0, 1, pick.size)) * Hs / self.lh).astype(np.intp)
                    xx = ((pick % self.lw + rng.uniform(0, 1, pick.size)) * Ws / self.lw).astype(np.intp)
                    good = (yy >= edge) & (yy < Hs - edge) & (xx >= edge) & (xx < Ws - edge)
                    extra = spaced(yy[good], xx[good], need, 2 * R2 + 1, taken)
                    sp = np.concatenate([sp, extra]) if len(sp) else extra
            m = len(sp)
            self.sp_n = m
            if m:
                off2 = np.arange(-R2, R2 + 1).astype(np.float32)
                ax, ay = np.abs(off2)[None, :], np.abs(off2)[:, None]
                arm, thin = 4.2 * s + 0.8, 0.55 * s + 0.35
                glint = (np.exp(-ax / arm) * np.exp(-0.5 * (ay / thin) ** 2)
                         + np.exp(-ay / arm) * np.exp(-0.5 * (ax / thin) ** 2)
                         + 0.8 * np.exp(-0.5 * (ax ** 2 + ay ** 2) / (1.3 * s + 0.5) ** 2))
                glint *= _smooth(R2, R2 * 0.55, np.sqrt(ax ** 2 + ay ** 2))     # fade out before the patch edge
                o = off2.astype(np.intp)
                self.sp_iy = sp[:, 0][:, None, None] + o[None, :, None]
                self.sp_ix = sp[:, 1][:, None, None] + o[None, None, :]
                col = soft_rgb[sp[:, 0], sp[:, 1]] + base_f[sp[:, 0], sp[:, 1]]
                col = col / np.maximum(1.0, col.max(axis=1, keepdims=True))
                col = 0.55 * col + 0.45                                        # the light's own colour, towards white
                self.sp_add = (glint[None, :, :, None] * col[:, None, None, :]
                               * (rng.uniform(0.5, 1.0, m) * (60 + 150 * q))[:, None, None, None]).astype(np.float32)
                self.sp_k = rng.integers(_cycles(sec, 9.0), _cycles(sec, 3.5) + 1, m).astype(np.float64)
                self.sp_p = rng.uniform(0, TAU, m)

    def _twinkle(self, arr, t):
        if self.tw_n:
            v = (0.6 * np.sin(TAU * self.tw_k1 * t + self.tw_p1)
                 + 0.4 * np.sin(TAU * self.tw_k2 * t + self.tw_p2))
            gain = np.where(v > 0, self.tw_amp * np.abs(v) ** 1.5, 0.8 * v)     # brighten, or dim towards the sky
            new = self.tw_base + self.tw_excess * gain.astype(np.float32)[:, None, None, None]
            arr[self.tw_iy, self.tw_ix] = np.clip(new, 0, 255).astype(np.uint8)
        if self.sp_n:
            f = np.maximum(0.0, np.sin(TAU * self.sp_k * t + self.sp_p)) ** 8  # short flashes
            new = arr[self.sp_iy, self.sp_ix] + self.sp_add * f.astype(np.float32)[:, None, None, None]
            arr[self.sp_iy, self.sp_ix] = np.clip(new, 0, 255).astype(np.uint8)

    # ---------------------------------------------------------------- clouds and fog
    def _noise(self, rng, feature, stretch, speed, rise=0.0):
        """A looping noise layer; speed and rise are in screen pixels per second at 1440 lines."""
        k = self.lw / self.W * self.s * self.seconds
        return LoopNoise(rng, self.lw, self.lh, feature, stretch, (speed * k, rise * k))

    def _init_clouds(self, rng):
        q = self.fx["clouds"]
        way = 1.0 if self.options["wind"] >= 0 else -1.0
        self.cl_noise = [self._noise(rng, 0.45, 1.6, way * 26, 3), self._noise(rng, 0.2, 1.4, way * 40, -2)]
        self.cl_amp = 12 + 40 * q                         # how far from mid-grey the light and shadow go

    def _clouds(self, img, t):
        n = 0.75 * self.cl_noise[0].field(t) + 0.45 * self.cl_noise[1].field(t)
        grey = 128.0 + self.cl_amp * np.tanh(n * 0.9)
        g = Image.fromarray(np.uint8(np.clip(grey + 0.5, 0, 255))).resize(self.size, Image.BICUBIC)
        return ImageChops.soft_light(img, Image.merge("RGB", (g, g, g)))

    def _init_fog(self, rng):
        q = self.fx["fog"]
        way = 1.0 if self.options["wind"] >= 0 else -1.0
        self.fog_noise = [self._noise(rng, 0.42, 2.4, way * 18, -1.5), self._noise(rng, 0.2, 2.0, way * 34, 1.0)]
        self.fog_max = 0.08 + 0.30 * q
        # Mist takes its colour from the picture's lighter parts, pulled towards pale grey,
        # and is kept dim on dark pictures so it never turns a night scene milky.
        lum = self.small_lum
        light = self.small[lum >= np.percentile(lum, 75)].mean(axis=0)
        col = 0.55 * light + 0.45 * np.array([226, 230, 238], dtype=np.float32)
        cap = 70 + 2.4 * 255 * float(lum.mean())
        col *= min(1.0, cap / max(1.0, float(col @ np.array([0.2126, 0.7152, 0.0722]))))
        self.fog_img = Image.new("RGB", self.size, tuple(int(c) for c in np.clip(col, 0, 255)))
        # Thicker low down, thin at the top.
        y = (np.arange(self.lh, dtype=np.float32) + 0.5) / self.lh
        self.fog_profile = (0.3 + 0.7 * _smooth(0.15, 0.8, y))[:, None]

    def _fog(self, img, t):
        a = 0.6 * _smooth(-0.5, 1.7, self.fog_noise[0].field(t)) + 0.5 * _smooth(-0.3, 1.9, self.fog_noise[1].field(t))
        a = np.clip(a, 0, 1) * self.fog_profile * (self.fog_max * 255.0)
        mask = Image.fromarray(np.uint8(a + 0.5)).resize(self.size, Image.BICUBIC)
        return Image.composite(self.fog_img, img, mask)

    # ---------------------------------------------------------------- shared by particles
    def _canvas(self, pad):
        return np.zeros((self.H + 2 * pad, self.W + 2 * pad), dtype=np.float32)

    def _mask(self, canvas, pad):
        """The visible middle of a particle canvas as an 8-bit mask."""
        vis = canvas[pad:pad + self.H, pad:pad + self.W]
        return Image.fromarray(np.clip(vis * 255.0 + 0.5, 0, 255).astype(np.uint8))

    # ---------------------------------------------------------------- rain
    def _init_rain(self, rng):
        q = self.fx["rain"]
        s, sec, W, H = self.s, self.seconds, self.W, self.H
        slant = math.tan(math.radians(22.0 * float(np.clip(self.options["wind"], -1, 1))))
        count = self.area * (0.35 + 1.3 * q)
        # (drops, streak length, width, strength, fall speed) from far to near
        spec = [(300, 20, 1.0, 0.24, 1000), (190, 30, 1.2, 0.30, 1350),
                (110, 44, 1.5, 0.36, 1750), (45, 64, 2.0, 0.40, 2300)]
        self.rain_r = int(math.ceil(64 * s / 2 + 2.0 * s * 2 + 3))      # furthest a streak reaches
        self.rain_pad = 2 * self.rain_r + 1
        span_x, span_y = W + 2 * self.rain_r, H + 2 * self.rain_r
        self.rain_span = (span_x, span_y)
        self.rain_layers = []
        for num, length, width, alpha, speed in spec:
            n = max(3, int(round(num * count)))
            # Whole numbers of trips down (and across) the strip per loop.
            ky = max(1, int(round(speed * s * sec / span_y)))
            kx = int(round(ky * span_y * slant / span_x))
            oy, ox, val, r = _streak_sprite(kx * span_x, ky * span_y, max(3.0, length * s), max(0.9, width * s))
            assert r <= self.rain_r
            self.rain_layers.append({
                "x0": rng.uniform(0, 1, n), "y0": rng.uniform(0, 1, n), "kx": kx, "ky": ky,
                "amp": (rng.uniform(0.45, 1.0, n) * alpha * (0.55 + 0.9 * q)).astype(np.float32),
                "oy": oy, "ox": ox, "val": val,
            })
        self.rain_img = Image.new("RGB", self.size, (206, 216, 232))

    def _rain(self, img, t):
        pad = self.rain_pad
        span_x, span_y = self.rain_span
        canvas = self._canvas(pad)
        flat = canvas.reshape(-1)
        cw = canvas.shape[1]
        for L in self.rain_layers:
            # Centres run from one streak-reach before the screen to one after it, so a
            # drop wraps round only while it is wholly out of sight.
            off = pad - self.rain_r
            x = np.floor(((L["x0"] + L["kx"] * t) % 1.0) * span_x).astype(np.intp) % span_x + off
            y = np.floor(((L["y0"] + L["ky"] * t) % 1.0) * span_y).astype(np.intp) % span_y + off
            amp = L["amp"]
            idx = (y[:, None] + L["oy"][None, :]) * cw + x[:, None] + L["ox"][None, :]
            np.add.at(flat, idx.reshape(-1), (amp[:, None] * L["val"][None, :]).reshape(-1))
        return Image.composite(self.rain_img, img, self._mask(canvas, pad))

    # ---------------------------------------------------------------- snow
    def _init_snow(self, rng):
        q = self.fx["snow"]
        s, sec, W, H = self.s, self.seconds, self.W, self.H
        count = self.area * (0.35 + 1.3 * q)
        # (flakes, size range, strength, fall speed range, sway width) from far to near
        spec = [(520, (1.0, 1.7), 0.62, (45, 80), 6), (190, (2.0, 3.2), 0.78, (85, 140), 14),
                (40, (5.0, 8.5), 0.32, (160, 250), 26)]
        self.snow_layers = []
        self.snow_pad = 2 * (int(math.ceil(max(8.5 * s, 0.6) * 2.6)) + 1) + 2
        for num, (r0, r1), alpha, (v0, v1), sway in spec:
            n = max(3, int(round(num * count)))
            sig = rng.uniform(r0, r1, n) * s
            # Very small flakes are drawn at a safe minimum size and dimmed to match, so
            # they do not flicker as they cross pixel boundaries.
            draw = np.maximum(sig, 0.6)
            radius = int(math.ceil(draw.max() * 2.6)) + 1
            span_x, span_y = W + 2 * radius, H + 2 * radius
            ky = np.maximum(1, np.round(rng.uniform(v0, v1, n) * s * sec / span_y))
            self.snow_layers.append({
                "x0": rng.uniform(0, 1, n), "y0": rng.uniform(0, 1, n), "ky": ky,
                "sig": draw.astype(np.float32), "radius": radius, "span": (span_x, span_y),
                "amp": (rng.uniform(0.55, 1.0, n) * alpha * (0.6 + 0.8 * q) * (sig / draw) ** 2).astype(np.float32),
                "sway": rng.uniform(0.5, 1.0, n) * sway * s,
                "k1": rng.integers(_cycles(sec, 9.0), _cycles(sec, 4.0) + 1, n), "p1": rng.uniform(0, TAU, n),
                "k2": rng.integers(_cycles(sec, 3.5), _cycles(sec, 1.8) + 1, n), "p2": rng.uniform(0, TAU, n),
            })
        self.snow_img = Image.new("RGB", self.size, (244, 248, 255))

    def _snow(self, img, t):
        pad = self.snow_pad
        canvas = self._canvas(pad)
        for L in self.snow_layers:
            span_x, span_y = L["span"]
            r = L["radius"]
            sway = L["sway"] * (np.sin(TAU * L["k1"] * t + L["p1"]) + 0.35 * np.sin(TAU * L["k2"] * t + L["p2"]))
            x = (L["x0"] * span_x + sway) % span_x
            y = ((L["y0"] + L["ky"] * t) % 1.0) * span_y
            # Positions 0..span map to -r..W+r on screen, so the wrap happens off-screen.
            _splat_dots(canvas, x + (pad - r), y + (pad - r), L["sig"], L["amp"], r)
        return Image.composite(self.snow_img, img, self._mask(canvas, pad))

    # ---------------------------------------------------------------- embers
    def _init_embers(self, rng):
        q = self.fx["embers"]
        s, sec, W, H = self.s, self.seconds, self.W, self.H
        n = max(6, int(round(120 * self.area ** 0.75 * (0.35 + 1.3 * q))))
        mode = self.options["embers_from"]
        if mode not in ("auto", "bright", "bottom"):
            raise ValueError("embers_from must be auto, bright or bottom")
        # Bright, warm parts of the picture are where sparks would come from.
        lum = self.small_lum
        warm = np.clip(self.small[..., 0] - self.small[..., 2], 0, 255) / 255.0
        heat = np.clip(lum * (0.4 + warm) - 0.3, 0, None) ** 2
        # Skip the top fifth: sparks born there would have nowhere to rise to.
        heat[: self.lh // 5] = 0
        have_heat = float((heat > 0).mean()) > 0.004
        share = {"bright": 1.0, "bottom": 0.0}.get(mode, 0.65 if have_heat else 0.0)
        if share and not have_heat:
            share = 0.0
        from_heat = rng.uniform(0, 1, n) < share
        x0 = rng.uniform(0, W, n)
        y0 = H + rng.uniform(4, 40, n) * s
        rise = rng.uniform(0.35, 1.05, n) * H
        if from_heat.any():
            pick = rng.choice(heat.size, size=n, p=(heat / heat.sum()).ravel())
            hx = (pick % self.lw + rng.uniform(0, 1, n)) * W / self.lw
            hy = (pick // self.lw + rng.uniform(0, 1, n)) * H / self.lh
            x0 = np.where(from_heat, hx, x0)
            y0 = np.where(from_heat, hy, y0)
            rise = np.where(from_heat, rng.uniform(0.14, 0.5, n) * H, rise)
        speed = rng.uniform(45, 130, n) * s                       # screen pixels per second
        self.em = {
            "x0": x0, "y0": y0, "rise": rise, "u0": rng.uniform(0, 1, n),
            "k": np.maximum(1, np.round(speed * sec / rise)),     # whole lives per loop
            "lean": rng.normal(0, 70, n) * s + 60 * s * float(self.options["wind"]),
            "wob": rng.uniform(8, 34, n) * s,
            "k1": rng.integers(_cycles(sec, 6.0), _cycles(sec, 2.5) + 1, n), "p1": rng.uniform(0, TAU, n),
            "k2": rng.integers(_cycles(sec, 2.0), _cycles(sec, 1.0) + 1, n), "p2": rng.uniform(0, TAU, n),
            "f1": rng.integers(_cycles(sec, 1.1), _cycles(sec, 0.45) + 1, n), "q1": rng.uniform(0, TAU, n),
            "f2": rng.integers(_cycles(sec, 0.4), _cycles(sec, 0.22) + 1, n), "q2": rng.uniform(0, TAU, n),
            "sig": np.maximum(0.6, rng.uniform(0.9, 2.3, n) * s).astype(np.float32),
            "amp": (rng.uniform(0.5, 1.0, n) * (0.6 + 0.8 * q)).astype(np.float32),
        }
        self.em_r = int(math.ceil(float(self.em["sig"].max()) * 2.6)) + 1
        self.em_glow = 3.2
        self.em_rg = int(math.ceil(float(self.em["sig"].max()) * self.em_glow * 2.2)) + 1
        self.em_pad = 2 * self.em_rg + 3
        # Brightness to colour: dim sparks are deep orange-red, bright ones yellow-white.
        i = np.arange(256) / 255.0
        self.em_lut = [np.uint8(np.clip(255 * c, 0, 255)).tolist()
                       for c in (i ** 0.7, 0.8 * i ** 1.15, 0.55 * i ** 3.0)]

    def _embers(self, img, t):
        E = self.em
        pad = self.em_pad
        u = (E["u0"] + E["k"] * t) % 1.0                           # 0 = born, 1 = gone
        x = E["x0"] + E["lean"] * u + E["wob"] * u * (np.sin(TAU * E["k1"] * t + E["p1"])
                                                      + 0.4 * np.sin(TAU * E["k2"] * t + E["p2"]))
        y = E["y0"] - E["rise"] * u
        flick = 0.62 + 0.25 * np.sin(TAU * E["f1"] * t + E["q1"]) + 0.13 * np.sin(TAU * E["f2"] * t + E["q2"])
        # Lights quickly, glows, then dies away, and is fully dark at both ends of its life, so
        # the jump back to the start is never seen.
        life = _smooth(0.0, 0.07, u) * (1.0 - _smooth(0.45, 1.0, u))
        amp = (E["amp"] * flick * life).astype(np.float32)
        rg = self.em_rg
        keep = (x > -rg - 1) & (x < self.W + rg + 1) & (y > -rg - 1) & (y < self.H + rg + 1) & (amp > 0.004)
        canvas = self._canvas(pad)
        if keep.any():
            x, y, amp, sig = x[keep] + pad, y[keep] + pad, amp[keep], E["sig"][keep]
            _splat_dots(canvas, x, y, sig, amp * 1.7, self.em_r)                      # hot core
            _splat_dots(canvas, x, y, sig * self.em_glow, amp * 0.10, self.em_rg)      # soft glow
        m = self._mask(canvas, pad)
        glow = Image.merge("RGB", [m.point(lut) for lut in self.em_lut])
        return ImageChops.add(img, glow)

    # ---------------------------------------------------------------- one frame
    def frame(self, i):
        """Frame i as a PIL picture.  Frame N is the same as frame 0 (that is the loop)."""
        t = i / self.N
        fx = self.fx
        if "twinkle" in fx:
            arr = self.src.copy()
            self._twinkle(arr, t)
        else:
            arr = self.src
        img = Image.fromarray(arr)
        if "shimmer" in fx:
            img = img.transform(self.size, Image.MESH, self._mesh(t), resample=Image.BICUBIC)
        elif "drift" in fx:
            v, x0, y0 = self._view(t)
            img = img.transform(self.size, Image.AFFINE, (v, 0.0, x0, 0.0, v, y0), resample=Image.BICUBIC)
        elif self.warp:
            img = img.crop((self.mx, self.my, self.mx + self.W, self.my + self.H))
        if "clouds" in fx:
            img = self._clouds(img, t)
        if "fog" in fx:
            img = self._fog(img, t)
        if "rain" in fx:
            img = self._rain(img, t)
        if "snow" in fx:
            img = self._snow(img, t)
        if "embers" in fx:
            img = self._embers(img, t)
        return img

    def frame_bytes(self, i):
        return self.frame(i).tobytes()


# ----------------------------------------------------------------------------------------
# Rendering to a video file
# ----------------------------------------------------------------------------------------

def _half_cores():
    return max(1, (os.cpu_count() or 2) // 2)


def render(picture, out, effects, seconds=20, fps=30, size=(2560, 1440), strength=0.5, seed=1,
           progress=None, cancel=None, *, options=None, preview=False, ffmpeg=None,
           threads=None, workers=None, crf=None, preset=None):
    """Renders the looping backdrop video and returns its path.

    progress  called with a number from 0 to 1 as frames are written
    cancel    a threading.Event; when set the render stops, the half-made file is removed
              and Cancelled is raised
    options   see DEFAULT_OPTIONS (wind, shimmer_where, shimmer_top, embers_from, sparkles)
    preview   a small quick version for the app's preview pane (960 wide, 10 s at most)
    threads   ffmpeg encoder threads (default: half the cores, 8 at most)
    workers   threads drawing frames (default: a quarter of the cores, 4 at most)
    """
    size = parse_size(size)
    if preview:
        w = min(960, size[0])
        size = parse_size((w, round(size[1] * w / size[0])))
        seconds = min(float(seconds), 10.0)
    exe = find_ffmpeg(ffmpeg)
    motion = Motion(picture, effects, seconds, fps, size, strength, seed, options)
    W, H, N = motion.W, motion.H, motion.N
    threads = int(threads or min(8, _half_cores()))
    threads = max(1, min(threads, _half_cores()))
    workers = int(workers or min(4, max(1, (os.cpu_count() or 2) // 4)))
    crf = crf if crf is not None else (24 if preview else 18)
    preset = preset or ("veryfast" if preview else "medium")
    # A ceiling on the bit rate keeps busy effects (rain, snow) near the size of the
    # library's own backdrops: about 12 Mbit/s at 2560x1440.
    cap = max(1500, int(12000 * (W * H) / (2560 * 1440)))

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.stem + ".part" + out.suffix)
    log = tempfile.TemporaryFile()
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(motion.fps), "-i", "-",
           "-an", "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,"
                         "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1",
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high",
           "-maxrate", f"{cap}k", "-bufsize", f"{cap * 2}k",
           "-x264-params", f"keyint={motion.fps * 2}", "-threads", str(threads),
           "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-colorspace", "bt709",
           "-color_range", "tv", "-movflags", "+faststart",
           "-metadata", "comment=" + json.dumps(motion.settings(), separators=(",", ":")),
           str(part)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log, **_no_window())

    def fail_text():
        log.seek(0)
        return log.read().decode("utf-8", "replace")[-1500:]

    pool = ThreadPoolExecutor(max_workers=workers)
    waiting = deque()
    try:
        nxt = 0
        done = 0
        while done < N:
            while nxt < N and len(waiting) < workers * 2:
                waiting.append(pool.submit(motion.frame_bytes, nxt))
                nxt += 1
            data = waiting.popleft().result()
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            try:
                proc.stdin.write(data)
            except (BrokenPipeError, OSError):
                raise RuntimeError("ffmpeg stopped early:\n" + fail_text())
            done += 1
            if progress:
                progress(done / (N + 1))
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed:\n" + fail_text())
    except BaseException:
        for f in waiting:
            f.cancel()
        try:
            proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        try:
            part.unlink()
        except OSError:
            pass
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        log.close()
    os.replace(part, out)
    if progress:
        progress(1.0)
    return out


# ----------------------------------------------------------------------------------------
# Proving the loop
# ----------------------------------------------------------------------------------------

def read_settings(video, ffmpeg=None):
    """The render settings motion.py stored in the video's comment tag (or None)."""
    exe = find_ffmpeg(ffmpeg)
    res = subprocess.run([exe, "-v", "error", "-i", str(video), "-f", "ffmetadata", "-"],
                         capture_output=True, **_no_window())
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        if line.lower().startswith("comment="):
            text = re.sub(r"\\(.)", r"\1", line[len("comment="):])
            try:
                data = json.loads(text)
            except ValueError:
                return None
            return data if data.get("tool") == "motion.py" else None
    return None


def _decode(exe, video, size, before=(), after=()):
    """Decoded frames of the video as a list of arrays."""
    cmd = [exe, "-v", "error", *before, "-i", str(video), *after, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, **_no_window()).stdout
    n = size[0] * size[1] * 3
    return [np.frombuffer(raw[k * n:(k + 1) * n], dtype=np.uint8).reshape(size[1], size[0], 3).astype(np.int16)
            for k in range(len(raw) // n)]


def check(out, ffmpeg=None, quiet=False):
    """Checks that the video loops.  Returns a dict of numbers and prints them.

    loop_max_diff   biggest pixel difference between frame 0 and frame N drawn in memory
                    (frame N is "one past the end"; 0 means the motion is exactly periodic)
    wrap_step       average pixel change from the file's last frame back to its first
    normal_step     average pixel change between the file's first two frames
                    (the two should be alike: the wrap is just another step)
    encode_error    average difference between the file's first frame and frame 0 as drawn
    """
    exe = find_ffmpeg(ffmpeg)
    out = Path(out)
    info = read_settings(out, exe)
    result = {"file": str(out), "settings": info}
    size = None
    if info:
        size = tuple(info["size"])
        if os.path.isfile(info["picture"]):
            m = Motion(info["picture"], info["effects"], info["seconds"], info["fps"], size,
                       info["strength"], info["seed"], info.get("options"))
            first = np.asarray(m.frame(0), dtype=np.int16)
            wrap = np.asarray(m.frame(m.N), dtype=np.int16)
            last = np.asarray(m.frame(m.N - 1), dtype=np.int16)
            result["frames"] = m.N
            result["loop_max_diff"] = int(np.abs(first - wrap).max())
            result["loop_pixels_differing"] = int((first != wrap).any(axis=2).sum())
            result["drawn_wrap_step"] = float(np.abs(first - last).mean())
            result["drawn_normal_step"] = float(np.abs(np.asarray(m.frame(1), dtype=np.int16) - first).mean())
        else:
            result["note"] = "the source picture is no longer there, so only the file was checked"
    if size is None:
        # Not one of ours: read the size from ffmpeg's own description of the file.
        text = subprocess.run([exe, "-hide_banner", "-i", str(out)], capture_output=True, **_no_window()).stderr.decode("utf-8", "replace")
        found = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", text)
        if not found:
            raise RuntimeError(f"could not read {out}")
        size = (int(found.group(1)), int(found.group(2)))
    head = _decode(exe, out, size, after=("-frames:v", "2"))
    tail = _decode(exe, out, size, before=("-sseof", "-0.5"))
    if len(head) == 2 and tail:
        result["wrap_step"] = float(np.abs(tail[-1] - head[0]).mean())
        result["normal_step"] = float(np.abs(head[1] - head[0]).mean())
        result["wrap_step_max"] = int(np.abs(tail[-1] - head[0]).max())
        result["normal_step_max"] = int(np.abs(head[1] - head[0]).max())
        if info and "loop_max_diff" in result:
            result["encode_error"] = float(np.abs(head[0] - first).mean())
    if "loop_max_diff" in result:
        result["ok"] = result["loop_max_diff"] <= 1
    else:
        result["ok"] = result.get("wrap_step", 1e9) <= 2.0 * result.get("normal_step", 0) + 0.5
    if not quiet:
        print(f"check {out.name}")
        for key in ("frames", "loop_max_diff", "loop_pixels_differing", "drawn_normal_step", "drawn_wrap_step", "normal_step", "wrap_step",
                    "normal_step_max", "wrap_step_max", "encode_error", "note"):
            if key in result:
                val = result[key]
                print(f"  {key:18} {val:.4f}" if isinstance(val, float) else f"  {key:18} {val}")
        print("  loop " + ("OK" if result["ok"] else "NOT PROVEN"))
    return result


# ----------------------------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Make a looping animated backdrop from one still picture.")
    ap.add_argument("picture", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--effects", default="drift", help="comma list of: " + ", ".join(EFFECTS))
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="2560x1440")
    ap.add_argument("--strength", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--preview", action="store_true", help="small quick version (960 wide, 10 s at most)")
    ap.add_argument("--check", nargs="?", const=True, default=None, metavar="VIDEO",
                    help="prove the loop: of the video just made, or of VIDEO on its own")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--threads", type=int, help="ffmpeg threads (default and limit: half the cores)")
    ap.add_argument("--workers", type=int, help="threads drawing frames")
    ap.add_argument("--wind", type=float)
    ap.add_argument("--shimmer-where", choices=("lower", "bright", "all"))
    ap.add_argument("--shimmer-top", type=float)
    ap.add_argument("--embers-from", choices=("auto", "bright", "bottom"))
    ap.add_argument("--no-sparkles", action="store_true")
    a = ap.parse_args(argv)

    if isinstance(a.check, str):
        return 0 if check(a.check, a.ffmpeg)["ok"] else 1
    if not a.picture or not a.out:
        ap.error("give a picture and an output file (or --check VIDEO)")
    options = {"wind": a.wind, "shimmer_where": a.shimmer_where, "shimmer_top": a.shimmer_top,
               "embers_from": a.embers_from, "sparkles": False if a.no_sparkles else None}
    start = time.time()
    last = [0.0]

    def show(f):
        if f >= 1 or time.time() - last[0] > 2:
            last[0] = time.time()
            print(f"\r  {f * 100:5.1f}%", end="", flush=True)

    out = render(a.picture, a.out, a.effects, a.seconds, a.fps, a.size, a.strength, a.seed,
                 progress=show, options=options, preview=a.preview, ffmpeg=a.ffmpeg,
                 threads=a.threads, workers=a.workers)
    print(f"\rwrote {out} ({out.stat().st_size / 1e6:.1f} MB) in {time.time() - start:.0f} s")
    if a.check:
        return 0 if check(out, a.ffmpeg)["ok"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
