"""Tileable textures made with numpy for the Jurassic sky: the cloud layer and the cloud-shadow mask.

Both wrap exactly (they are synthesised in the frequency domain), so they can slide across the sky / the meadow and
repeat without a seam. Written as 16-bit PNG files under build/jurassic/blender/ (a small PNG writer: no Pillow
inside Blender).
"""
import os
import struct
import zlib

import numpy as np


def write_png16(path, rgb):
    """rgb: float array (h, w, 3) in 0..1, row 0 = bottom of the image (Blender's v = 0)"""
    a = (np.clip(rgb[::-1], 0, 1) * 65535.0 + 0.5).astype(">u2")
    h, w, _ = a.shape
    raw = np.zeros((h, 1 + w * 6), np.uint8)
    raw[:, 1:] = a.reshape(h, w * 3).view(np.uint8).reshape(h, w * 6)

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw.tobytes(), 3)) + chunk(b"IEND", b""))


def fft_noise(h, w, beta, seed, lo_cut=0.0, hi_cut=0.0, stretch=1.0):
    """periodic fractal noise, zero mean, unit variance. beta: spectral slope; lo_cut: damp scales larger than
    tile / lo_cut; stretch > 1 makes features longer along x"""
    rng = np.random.RandomState(seed)
    fy = np.fft.fftfreq(h)[:, None] * h
    fx = np.fft.rfftfreq(w)[None, :] * w * stretch
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = f ** (-beta)
    if lo_cut:
        amp *= 1 - np.exp(-(f / lo_cut) ** 2)
    if hi_cut:
        amp *= np.exp(-(f / hi_cut) ** 2)
    amp[0, 0] = 0.0
    spec = amp * np.exp(2j * np.pi * rng.rand(*amp.shape))
    n = np.fft.irfft2(spec, s=(h, w))
    return ((n - n.mean()) / n.std()).astype(np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cloud_layer(path, size, tile_m, sun_az_deg, seed=11, lo=0.25, hi=1.0):
    """R: raw cloud field (0.5 = mean; the shader thresholds it), G: how much sun reaches each point of the layer
    (bright on the side facing the sun, shaded on the far side and in the thick middles), B: thickness."""
    n = fft_noise(size, size, 1.72, seed, lo_cut=3.2)
    cells = np.abs(fft_noise(size, size, 1.55, seed + 1, lo_cut=14.0))             # billowy lumps
    raw = n * 0.8 + (cells - 0.8) * 0.55
    dens = smoothstep(lo, hi, raw)
    px = tile_m / size
    az = np.radians(sun_az_deg)
    opt = np.zeros_like(dens)
    steps, reach = 28, 700.0                                                       # march towards the sun, 700 m
    for j in range(1, steps + 1):
        dx, dy = int(round(np.cos(az) * reach / px * j / steps)), int(round(np.sin(az) * reach / px * j / steps))
        opt += np.roll(dens, (-dy, -dx), axis=(0, 1))
    opt *= reach / steps
    lit = np.exp(-opt / 260.0)
    out = np.stack([np.clip(raw / 6.0 + 0.5, 0, 1), lit, dens], axis=-1)
    write_png16(path, out)
    return path


def shadow_mask(path, w, h, seed=5, cover=0.38):
    """soft cloud shadows: 1 = sunlit, lower = shaded. Tile is w x h pixels, twice as long across the wind."""
    n = fft_noise(h, w, 1.9, seed, lo_cut=1.6, hi_cut=40.0)
    thr = np.quantile(n, 1 - cover)
    shade = smoothstep(thr - 0.25, thr + 0.75, n)
    write_png16(path, np.repeat((1.0 - shade)[..., None], 3, axis=-1))
    return path
