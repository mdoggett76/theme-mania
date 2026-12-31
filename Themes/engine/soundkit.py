"""Sound synthesis kit shared by the themes' sound schemes: voices, envelopes, noise sweeps, a small stereo reverb,
the wav writer and the preview page. A theme's sounds.py designs the sounds and calls build(sounds, MAP, LABELS).
"""
import base64
import json
import os
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import palette as P  # noqa: E402
import theme  # noqa: E402

SR = 48000
OUT = theme.build("sounds")


def hz(note):
    """'A4' / 'C#5' -> Hz"""
    names = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}
    n = names[note[0]] + (1 if "#" in note else -1 if note[1] == "b" else 0)
    octave = int(note[-1])
    return 440.0 * 2 ** ((n + (octave - 4) * 12) / 12)


def t_axis(dur):
    return np.arange(int(SR * dur)) / SR


def env(n, a=0.005, d=0.25, s=0.0, r=0.15, hold=0.0):
    """ADSR-ish envelope, n samples. exponential decay feels more 'electronic chime'."""
    t = np.arange(n) / SR
    e = np.zeros(n)
    att = t < a
    e[att] = t[att] / a
    rest = ~att
    tt = t[rest] - a
    e[rest] = s + (1 - s) * np.exp(-tt / max(d, 1e-4))
    if hold:
        rel_start = a + hold
        rr = t > rel_start
        e[rr] *= np.exp(-(t[rr] - rel_start) / r)
    tail = int(r * SR)
    if tail and tail < n:
        e[-tail:] *= np.linspace(1, 0, tail) ** 2
    return e


def tone(f0, dur, f1=None, shimmer=0.35, fm_ratio=2.0, bright=0.25, **ek):
    """sine voice with optional pitch glide f0->f1, light FM shimmer and a soft octave partial"""
    t = t_axis(dur)
    f = np.full_like(t, f0) if f1 is None else f0 * (f1 / f0) ** (t / dur)   # exponential glide
    phase = 2 * np.pi * np.cumsum(f) / SR
    e = env(len(t), **ek)
    mod = shimmer * e * np.sin(phase * fm_ratio)
    sig = np.sin(phase + mod) + bright * np.sin(2 * phase + 0.5 * mod) * e
    return sig * e


def noise_sweep(dur, f0, f1, q=6.0, **ek):
    """band-passed noise whose centre sweeps f0->f1 (resonant 2-pole, per-sample)"""
    n = int(SR * dur)
    x = np.random.default_rng(7).standard_normal(n)
    fc = f0 * (f1 / f0) ** (np.arange(n) / n)
    y = np.zeros(n)
    y1 = y2 = 0.0
    for i in range(n):
        w = 2 * np.pi * fc[i] / SR
        r = np.exp(-w / (2 * q))
        b1, b2 = 2 * r * np.cos(w), -r * r
        v = (1 - r) * x[i] + b1 * y1 + b2 * y2
        y2, y1 = y1, v
        y[i] = v
    y /= np.max(np.abs(y)) + 1e-9
    return y * env(n, **ek)


def place(track, sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    end = i + len(sig)
    if end > track.shape[1]:
        track = np.pad(track, ((0, 0), (0, end - track.shape[1])))
    l, r = np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)
    track[0, i:end] += sig * gain * l * 1.414
    track[1, i:end] += sig * gain * r * 1.414
    return track


def reverb(x, mix=0.22, size=1.0):
    """small stereo feedback-delay network: enough air to sound 'designed', short tail"""
    delays = [int(SR * d * size) for d in (0.0297, 0.0371, 0.0411, 0.0437)]
    tail = int(SR * 0.9 * size)
    n = x.shape[1] + tail
    out = np.zeros((2, n))
    dry = np.pad(x, ((0, 0), (0, tail)))
    mono = dry.mean(0)
    bufs = [np.zeros(n) for _ in delays]
    g = 0.72
    for k, d in enumerate(delays):
        b = bufs[k]
        for start in range(0, n, d):            # block feedback comb (vectorised per block)
            seg = mono[start:start + d]
            prev = b[start - d:start - d + len(seg)] if start >= d else 0
            b[start:start + len(seg)] = seg + g * prev
    wet_l = (bufs[0] - bufs[2]) * 0.25
    wet_r = (bufs[1] - bufs[3]) * 0.25
    # gentle low-pass on the wet signal
    for w in (wet_l, wet_r):
        for i in range(1, n):
            w[i] = w[i - 1] + 0.35 * (w[i] - w[i - 1])
    out[0] = dry[0] + mix * wet_l
    out[1] = dry[1] + mix * wet_r
    # trim silent tail
    mag = np.abs(out).max(0)
    last = np.nonzero(mag > 1e-3 * mag.max())[0]
    return out[:, : (last[-1] + int(0.02 * SR)) if len(last) else n]


def finish(track, peak_db=-3.0, mix=0.22, size=1.0):
    track = reverb(track, mix, size)
    fade = int(0.01 * SR)
    track[:, -fade:] *= np.linspace(1, 0, fade)
    track *= 10 ** (peak_db / 20) / (np.abs(track).max() + 1e-9)
    return track


# ------------------------------------------------------------ the sounds
def S(dur=1.0):
    return np.zeros((2, int(SR * dur)))


def chime(notes, step, gain=0.8, d=0.35, spread=0.5, **kw):
    tr = S()
    for i, nt in enumerate(notes):
        pan = (i / max(1, len(notes) - 1) - 0.5) * spread
        tr = place(tr, tone(hz(nt), 0.9, d=d, **kw), i * step, gain, pan)
    return tr


def write_wav(path, x):
    pcm = (np.clip(x.T, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def build(sounds, MAP, LABELS):
    """render the theme's sounds into build/<theme>/sounds with scheme.json and a preview page"""
    os.makedirs(OUT, exist_ok=True)
    s = sounds()
    rows = []
    for key, x in s.items():
        p = os.path.join(OUT, f"{theme.NAME} {LABELS[key]}.wav".replace("/", "-"))
        write_wav(p, x)
        rows.append((key, os.path.basename(p), x.shape[1] / SR))
    files = {k: f for k, f, _ in rows}
    json.dump({ev: files[k] for ev, k in MAP.items()}, open(os.path.join(OUT, "scheme.json"), "w"), indent=1)
    # self-contained preview page
    items = "".join(
        f'<div class="r"><span>{LABELS[k]}</span><em>{d:.1f}s</em>'
        f'<audio controls preload="none" src="data:audio/wav;base64,'
        f'{base64.b64encode(open(os.path.join(OUT, f), "rb").read()).decode()}"></audio></div>'
        for k, f, d in rows)
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{theme.NAME} sounds</title><style>
body{{background:{P.hexs(P.BG_0)};color:{P.hexs(P.TEXT)};font:15px Segoe UI,sans-serif;padding:24px;max-width:720px}}
h1{{font-weight:600;background:linear-gradient(90deg,{P.hexs(P.GREEN_HI)},{P.hexs(P.GRAD_END_HI)});-webkit-background-clip:text;color:transparent}}
.r{{display:flex;align-items:center;gap:14px;padding:8px 12px;margin:6px 0;border-radius:8px;
background:{P.hexs(P.BG_2)};border:1px solid;border-image:linear-gradient(90deg,{P.hexs(P.GREEN)},{P.hexs(P.GRAD_END)}) 1}}
.r span{{flex:1}} .r em{{color:#8a96a3;font-style:normal;width:40px}} audio{{height:32px}}
</style></head><body><h1>{theme.NAME} sound scheme</h1>{items}</body></html>"""
    open(os.path.join(OUT, "preview.html"), "w", encoding="utf-8").write(html)
    for k, f, d in rows:
        print(f"{d:5.2f}s  {f}")
