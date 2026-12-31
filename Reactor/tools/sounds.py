"""Reactor sound scheme: synthesised, short, clean sci-fi tones.

Colour language from the theme: green events rise (info, connect, unlock), amber warnings pulse,
red errors fall. Everything shares one timbre (sine + soft FM shimmer + small stereo reverb).

  python tools/sounds.py          -> build/sounds/*.wav + build/sounds/preview.html
"""
import base64
import json
import os
import wave

import numpy as np

SR = 48000
PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PROJ, "build", "sounds")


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


def finish(track, peak_db=-3.0):
    track = reverb(track)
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


def sounds():
    s = {}
    # neutral / default: one soft glassy tick-chime
    s["default"] = finish(chime(["E6"], 0, d=0.18, shimmer=0.5), -8)
    # info (green, rising fifth)
    s["asterisk"] = finish(chime(["A5", "E6"], 0.07, d=0.28), -6)
    # system notification: gentle single, lower
    s["notify_system"] = finish(chime(["C#6"], 0, d=0.3, shimmer=0.25), -8)
    # warning (amber): two equal pulses, slightly detuned
    tr = S()
    for k in range(2):
        tr = place(tr, tone(hz("F#5"), 0.25, d=0.09, shimmer=0.6, fm_ratio=1.5), k * 0.14, 0.8)
        tr = place(tr, tone(hz("F#5") * 1.006, 0.25, d=0.09, shimmer=0.6, fm_ratio=1.5), k * 0.14, 0.4, 0.3)
    s["exclamation"] = finish(tr, -5)
    # critical stop (red): falling minor third with a low thump
    tr = S()
    tr = place(tr, tone(hz("C5"), 0.5, hz("A4"), d=0.22, shimmer=0.8, fm_ratio=1.41), 0, 0.8)
    tr = place(tr, tone(hz("A4"), 0.7, hz("F#4"), d=0.3, shimmer=0.8, fm_ratio=1.41), 0.11, 0.7)
    tr = place(tr, tone(70, 0.35, 45, d=0.08, shimmer=0, bright=0), 0, 0.9)
    s["critical"] = finish(tr, -4)
    # toast notification: light rising triad
    s["notify"] = finish(chime(["A5", "C#6", "E6"], 0.06, d=0.25), -6)
    # IM / SMS: quick double blip
    s["message"] = finish(chime(["E6", "A6"], 0.085, d=0.08, shimmer=0.2, spread=0.3), -7)
    # mail: shimmer sweep up into a chime
    tr = S()
    tr = place(tr, noise_sweep(0.35, 900, 6000, q=8, a=0.12, d=0.2, r=0.1) * 0.25, 0, 1)
    tr = place(tr, tone(hz("B5"), 0.8, d=0.3), 0.18, 0.7, -0.2)
    tr = place(tr, tone(hz("E6"), 0.8, d=0.3), 0.25, 0.6, 0.2)
    s["mail"] = finish(tr, -6)
    # reminder: bell-like, three gentle repeats of a fourth
    tr = S()
    for k in range(3):
        tr = place(tr, tone(hz("D6"), 0.6, d=0.22, shimmer=0.9, fm_ratio=3.5), k * 0.32, 0.6)
        tr = place(tr, tone(hz("A5"), 0.6, d=0.22, shimmer=0.9, fm_ratio=3.5), k * 0.32 + 0.08, 0.5)
    s["reminder"] = finish(tr, -5)
    # device connect: rising sweep "power up" + landing chime
    tr = S()
    tr = place(tr, tone(220, 0.28, 880, d=1, s=0.6, r=0.05, shimmer=0.4), 0, 0.5)
    tr = place(tr, chime(["A5", "E6"], 0.05, d=0.25)[0], 0.24, 0.6)
    s["connect"] = finish(tr, -5)
    # device disconnect: mirror
    tr = S()
    tr = place(tr, tone(hz("E6"), 0.3, d=0.15), 0, 0.6)
    tr = place(tr, tone(880, 0.3, 220, d=1, s=0.6, r=0.08, shimmer=0.4), 0.08, 0.5)
    s["disconnect"] = finish(tr, -5)
    # device fail: glitchy red buzz
    tr = S()
    for k in range(3):
        tr = place(tr, tone(hz("G4"), 0.09, hz("F4"), d=0.05, shimmer=2.5, fm_ratio=0.5, bright=0.6), k * 0.1, 0.7)
    s["device_fail"] = finish(tr, -5)
    # low battery (amber): slow descending pair
    tr = place(S(), tone(hz("E5"), 0.5, d=0.25, shimmer=0.6, fm_ratio=1.5), 0, 0.8)
    tr = place(tr, tone(hz("C#5"), 0.6, d=0.3, shimmer=0.6, fm_ratio=1.5), 0.22, 0.8)
    s["battery_low"] = finish(tr, -5)
    # critical battery (red): urgent repeated falling pair
    tr = S()
    for k in range(2):
        tr = place(tr, tone(hz("C5"), 0.3, hz("A4"), d=0.14, shimmer=0.9, fm_ratio=1.41), k * 0.38, 0.8)
        tr = place(tr, tone(hz("A4"), 0.3, hz("F#4"), d=0.14, shimmer=0.9, fm_ratio=1.41), k * 0.38 + 0.12, 0.8)
    s["battery_critical"] = finish(tr, -4)
    # UAC: reactor hum swells, then an attention chime
    tr = S()
    hum = tone(110, 0.7, d=1, s=0.8, a=0.35, r=0.2, shimmer=0.15, bright=0.5)
    tr = place(tr, hum, 0, 0.35)
    tr = place(tr, chime(["E5", "B5", "E6"], 0.05, d=0.3)[0], 0.38, 0.7)
    s["uac"] = finish(tr, -5)
    # logon: reactor power-up (low hum rising, harmonics bloom, chord lands)
    tr = S(3)
    tr = place(tr, tone(55, 2.2, 110, a=0.6, d=2, s=0.8, r=0.6, shimmer=0.25, bright=0.6), 0, 0.45)
    tr = place(tr, noise_sweep(1.4, 300, 4000, q=5, a=0.9, d=1, r=0.3) * 0.18, 0.1, 1)
    tr = place(tr, tone(220, 1.2, 440, a=0.4, d=1, s=0.5, r=0.4, shimmer=0.3), 0.5, 0.3)
    for i, nt in enumerate(["A4", "E5", "A5", "C#6", "E6"]):
        tr = place(tr, tone(hz(nt), 1.6, d=0.7, shimmer=0.3), 1.25 + i * 0.07, 0.42, (i - 2) * 0.2)
    s["logon"] = finish(tr, -4)
    # unlock: short power-up
    tr = S()
    tr = place(tr, tone(110, 0.35, 220, a=0.12, d=1, s=0.6, r=0.1, shimmer=0.2, bright=0.5), 0, 0.4)
    tr = place(tr, chime(["A5", "E6", "A6"], 0.045, d=0.25)[0], 0.25, 0.6)
    s["unlock"] = finish(tr, -5)
    # exit / log off: power-down
    tr = S(2)
    tr = place(tr, chime(["E6", "A5", "E5"], 0.08, d=0.3)[0], 0, 0.5)
    tr = place(tr, tone(220, 1.2, 55, a=0.02, d=1, s=0.7, r=0.4, shimmer=0.25, bright=0.5), 0.15, 0.45)
    s["logoff"] = finish(tr, -4)
    # empty recycle bin: dissolve (noise sweeping down with a fading red note)
    tr = S()
    tr = place(tr, noise_sweep(0.7, 5000, 400, q=4, a=0.01, d=0.4, r=0.2) * 0.5, 0, 1)
    tr = place(tr, tone(hz("A4"), 0.6, hz("D4"), d=0.25, shimmer=0.7, fm_ratio=1.41), 0.03, 0.35)
    s["empty_bin"] = finish(tr, -6)
    # nudge
    tr = S()
    for k in range(4):
        tr = place(tr, tone(140, 0.07, d=0.04, shimmer=1.5, fm_ratio=0.5, bright=0.6), k * 0.075, 0.8, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6)
    return s


# event -> sound   (AppEvents\Schemes\Apps\<app>\<event>)
MAP = {
    r".Default\.Default": "default", r".Default\SystemAsterisk": "asterisk",
    r".Default\SystemNotification": "notify_system", r".Default\SystemExclamation": "exclamation",
    r".Default\SystemHand": "critical", r".Default\Notification.Default": "notify",
    r".Default\Notification.IM": "message", r".Default\Notification.SMS": "message",
    r".Default\Notification.Mail": "mail", r".Default\MailBeep": "mail", r".Default\FaxBeep": "mail",
    r".Default\Notification.Reminder": "reminder", r".Default\DeviceConnect": "connect",
    r".Default\DeviceDisconnect": "disconnect", r".Default\DeviceFail": "device_fail",
    r".Default\LowBatteryAlarm": "battery_low", r".Default\CriticalBatteryAlarm": "battery_critical",
    r".Default\WindowsUAC": "uac", r".Default\WindowsLogon": "logon", r".Default\WindowsUnlock": "unlock",
    r".Default\SystemExit": "logoff", r".Default\WindowsLogoff": "logoff",
    r".Default\MessageNudge": "nudge", r"Explorer\EmptyRecycleBin": "empty_bin",
}

LABELS = {
    "default": "Default beep", "asterisk": "Information", "notify_system": "System notification",
    "exclamation": "Warning", "critical": "Critical stop", "notify": "Notification",
    "message": "Instant message / SMS", "mail": "New mail", "reminder": "Calendar reminder",
    "connect": "Device connect", "disconnect": "Device disconnect", "device_fail": "Device failed",
    "battery_low": "Low battery", "battery_critical": "Critical battery", "uac": "User Account Control",
    "logon": "Sign in", "unlock": "Unlock", "logoff": "Sign out / exit", "empty_bin": "Empty Recycle Bin",
    "nudge": "Message nudge",
}


def write_wav(path, x):
    pcm = (np.clip(x.T, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main():
    os.makedirs(OUT, exist_ok=True)
    s = sounds()
    rows = []
    for key, x in s.items():
        p = os.path.join(OUT, f"Reactor {LABELS[key]}.wav".replace("/", "-"))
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
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Reactor sounds</title><style>
body{{background:#0B0D10;color:#F2F5F7;font:15px Segoe UI,sans-serif;padding:24px;max-width:720px}}
h1{{font-weight:600;background:linear-gradient(90deg,#40FFA0,#FF4560);-webkit-background-clip:text;color:transparent}}
.r{{display:flex;align-items:center;gap:14px;padding:8px 12px;margin:6px 0;border-radius:8px;
background:#181C22;border:1px solid;border-image:linear-gradient(90deg,#00E676,#DA1636) 1}}
.r span{{flex:1}} .r em{{color:#8a96a3;font-style:normal;width:40px}} audio{{height:32px}}
</style></head><body><h1>Reactor sound scheme</h1>{items}</body></html>"""
    open(os.path.join(OUT, "preview.html"), "w", encoding="utf-8").write(html)
    for k, f, d in rows:
        print(f"{d:5.2f}s  {f}")


if __name__ == "__main__":
    main()
