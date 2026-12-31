"""Aurora's sound scheme: shimmering crystal chimes, a slow airy pad, a gentle polar wind, crisp snow underfoot and
a faint crackle of frost, all synthesised.

Language: pleasant events are shimmering chimes over a soft pad (info, connect, unlock); warnings are a slow swelling
pad with a chime; errors are a low, cold drone with snow crunching and frost crackling. Notes come from a Lydian scale
(bright and dreamy), and a long, wide reverb (a clear, still night) keeps it calm.

  python themes/aurora/sounds.py  -> build/aurora/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(61)
NIGHT = dict(mix=0.36, size=1.9)         # a clear, still night: a long, soft tail


def shimmer(f, dur=1.2, gain=1.0):
    """a shimmering crystal chime: two slightly detuned bell tones beating, with a sparkle on top"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) + np.sin(2 * np.pi * f * 1.004 * t)) * 0.5 * np.exp(-t / 0.6)
    x += 0.3 * np.sin(2 * np.pi * f * 3.01 * t) * np.exp(-t / 0.2) + 0.12 * np.sin(2 * np.pi * f * 5.03 * t) * np.exp(-t / 0.08)
    return x * np.minimum(1, t / 0.004) * gain


def pad(notes, dur=2.0, gain=1.0):
    """a slow, airy pad: soft detuned sines for each note, swelling in and fading"""
    t = t_axis(dur)
    x = np.zeros(len(t))
    for f in notes:
        for d in (0.997, 1.003):
            x += np.sin(2 * np.pi * f * d * t + RNG.uniform(0, 6))
    x /= 2 * len(notes)
    return x * env(len(t), a=dur * 0.35, d=dur, s=0.9, r=dur * 0.45) * (1 + 0.1 * np.sin(2 * np.pi * 0.7 * t)) * gain


def wind(dur=2.0, f0=400, f1=700, gain=1.0):
    """a gentle polar wind"""
    return noise_sweep(dur, f0, f1, q=2.5, a=dur * 0.35, d=dur, s=0.85, r=dur * 0.45) * gain


def crunch(dur=0.25, gain=1.0):
    """a footstep in crisp snow: a burst of granular crackle"""
    n = int(SR * dur)
    x = np.zeros(n)
    for _ in range(int(dur * 260)):
        i = int(RNG.integers(0, max(1, n - 200)))
        ln = int(RNG.integers(20, 120))
        x[i:i + ln] += RNG.standard_normal(ln) * np.exp(-np.arange(ln) / (ln / 4)) * RNG.uniform(0.2, 1)
    e = np.sin(np.pi * np.clip(np.arange(n) / n, 0, 1)) ** 0.7
    return x * e * gain * 0.35


def frost(dur=0.8, gain=1.0):
    """frost crackling: very sparse, tiny high ticks"""
    n = int(SR * dur)
    x = np.zeros(n)
    for _ in range(int(dur * 30)):
        i = int(RNG.integers(0, max(1, n - 60)))
        x[i:i + 60] += RNG.standard_normal(60) * np.exp(-np.arange(60) / 6) * RNG.uniform(0.2, 1)
    return x * gain * 0.5


def drone(f=65, dur=2.0, gain=1.0):
    """a low, cold drone"""
    t = t_axis(dur)
    return (np.sin(2 * np.pi * f * t) + 0.6 * np.sin(2 * np.pi * f * 1.5 * 1.002 * t)) * env(len(t), a=dur * 0.25, d=dur,
                                                                                            s=0.9, r=dur * 0.4) * gain * 0.5


def sounds():
    s = {}
    s["default"] = finish(place(S(1.6), shimmer(hz("E6"), 1.0), 0, 0.85), -8, **NIGHT)
    tr = place(S(1.8), shimmer(hz("C6")), 0, 0.8, -0.2)
    tr = place(tr, shimmer(hz("F#6")), 0.15, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **NIGHT)
    s["notify_system"] = finish(place(S(1.8), shimmer(hz("G6"), 1.2), 0, 0.7), -9, **NIGHT)
    tr = place(S(2.6), pad([hz("D4"), hz("A4"), hz("E5")], 2.0), 0, 0.7)
    tr = place(tr, shimmer(hz("B5"), 1.2), 0.45, 0.6)
    s["exclamation"] = finish(tr, -5, **NIGHT)
    tr = place(S(3), drone(62, 2.4), 0, 0.9)
    tr = place(tr, crunch(0.3), 0.15, 0.6, -0.3)
    tr = place(tr, crunch(0.3), 0.45, 0.5, 0.3)
    tr = place(tr, frost(1.2), 0.3, 0.5)
    s["critical"] = finish(tr, -4, **NIGHT)
    tr = S(2)
    for i, nt in enumerate(("C6", "E6", "F#6")):
        tr = place(tr, shimmer(hz(nt), 1.0), i * 0.12, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **NIGHT)
    tr = place(S(1.4), shimmer(hz("B6"), 0.6), 0, 0.7, -0.3)
    tr = place(tr, shimmer(hz("E7"), 0.6), 0.1, 0.6, 0.3)
    s["message"] = finish(tr, -6, **NIGHT)
    tr = place(S(2.2), frost(0.4), 0, 0.5)
    tr = place(tr, shimmer(hz("D6"), 0.9), 0.25, 0.65, -0.15)
    tr = place(tr, shimmer(hz("A6"), 0.9), 0.38, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **NIGHT)
    tr = place(S(3.2), wind(2.8), 0, 0.25)
    tr = place(tr, shimmer(hz("G5"), 1.0), 0.2, 0.6, -0.2)
    tr = place(tr, shimmer(hz("D6"), 1.0), 0.35, 0.55, 0.2)
    tr = place(tr, shimmer(hz("G5"), 1.0), 1.2, 0.55, -0.2)
    tr = place(tr, shimmer(hz("D6"), 1.0), 1.35, 0.5, 0.2)
    s["reminder"] = finish(tr, -5, **NIGHT)
    tr = place(S(1.8), crunch(0.2), 0, 0.5)
    tr = place(tr, shimmer(hz("G5"), 0.8), 0.18, 0.6)
    tr = place(tr, shimmer(hz("D6"), 0.8), 0.3, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **NIGHT)
    tr = place(S(1.8), shimmer(hz("D6"), 0.8), 0, 0.55, 0.2)
    tr = place(tr, shimmer(hz("G5"), 0.8), 0.12, 0.6)
    tr = place(tr, crunch(0.2), 0.3, 0.4)
    s["disconnect"] = finish(tr, -5, **NIGHT)
    tr = S(1.4)
    for k in range(3):
        tr = place(tr, crunch(0.14), k * 0.15, 0.8)
    s["device_fail"] = finish(tr, -5, **NIGHT)
    tr = place(S(2.4), shimmer(hz("E6"), 1.1), 0, 0.8)
    tr = place(tr, shimmer(hz("C6"), 1.2), 0.38, 0.8)
    s["battery_low"] = finish(tr, -5, **NIGHT)
    tr = S(2)
    for k in range(3):
        tr = place(tr, shimmer(hz("F#6"), 0.4), k * 0.25, 0.65)
    s["battery_critical"] = finish(tr, -4, **NIGHT)
    tr = place(S(2.6), pad([hz("C4"), hz("G4"), hz("D5")], 1.6), 0, 0.55)
    tr = place(tr, shimmer(hz("G5"), 0.9), 0.5, 0.6, -0.2)
    tr = place(tr, shimmer(hz("D6"), 0.9), 0.68, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **NIGHT)
    tr = S(5)
    tr = place(tr, wind(4.0, 300, 600), 0, 0.25, -0.2)
    tr = place(tr, pad([hz("C4"), hz("G4"), hz("D5"), hz("F#5")], 4.2), 0, 0.5)
    tr = place(tr, frost(1.0), 0.6, 0.3, 0.4)
    for i, nt in enumerate(("C5", "E5", "F#5", "G5", "B5", "E6")):
        tr = place(tr, shimmer(hz(nt), 1.4), 1.4 + i * 0.13, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **NIGHT)
    tr = place(S(1.8), frost(0.25), 0, 0.4)
    tr = place(tr, shimmer(hz("E6"), 0.7), 0.1, 0.7)
    tr = place(tr, shimmer(hz("B6"), 0.7), 0.22, 0.65)
    s["unlock"] = finish(tr, -5, **NIGHT)
    tr = S(4.5)
    for i, nt in enumerate(("E6", "B5", "G5", "E5")):
        tr = place(tr, shimmer(hz(nt), 1.3), i * 0.14, 0.5, (1 - i) * 0.2)
    tr = place(tr, pad([hz("E4"), hz("B4")], 3.0) * np.linspace(1, 0, int(SR * 3.0)), 0.3, 0.45)
    s["logoff"] = finish(tr, -4, **NIGHT)
    tr = place(S(2), crunch(0.3), 0, 0.6)
    tr = place(tr, crunch(0.3), 0.3, 0.55, 0.3)
    tr = place(tr, wind(1.2, 700, 400), 0.2, 0.35)
    s["empty_bin"] = finish(tr, -5, **NIGHT)
    tr = S(1.4)
    for k in range(5):
        tr = place(tr, shimmer(hz("B6") * (1.06 if k % 2 else 1), 0.3), k * 0.06, 0.55, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **NIGHT)
    return s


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

if __name__ == "__main__":
    build(sounds, MAP, LABELS)
