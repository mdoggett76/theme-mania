"""Jurassic's sound scheme: deep animal calls, hollow log drums, heavy footfalls, a seed-pod rattle and a breathy
bone flute, all synthesised.

Language: pleasant events are log-drum notes and soft flute notes that rise (info, connect, unlock); warnings are a
short, questioning call with a rattle; errors are a heavy footfall and a low falling bellow. Notes come from A minor
pentatonic in a low to middle register, so the set sits deep and earthy, and a medium reverb gives the open valley.

  python themes/jurassic/sounds.py  -> build/jurassic/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(65)
VALLEY = dict(mix=0.24, size=1.2)        # a wide valley with a tree line: a medium, soft tail


def call(f0, f1, dur=0.9, gain=1.0, rough=0.25, bend=1.0):
    """a big animal's call: a low voiced tone gliding f0 -> f1, with a throat's resonances and a slight roughness"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** ((t / dur) ** bend) * (1 + 0.012 * np.sin(2 * np.pi * 5 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    mid = (f0 * f1) ** 0.5
    x = np.zeros(len(t))
    for k in range(1, 15):                                      # harmonics, shaped by two throat resonances
        w = (1 / k) * (0.6 + 2.2 * np.exp(-((k * mid - 380) / 170) ** 2) + 1.0 * np.exp(-((k * mid - 950) / 260) ** 2))
        x += w * np.sin(k * ph + 0.7 * k)
    x /= np.abs(x).max() + 1e-9
    am = 1 - rough * (0.5 + 0.5 * np.sin(2 * np.pi * 31 * t + 0.8 * np.sin(2 * np.pi * 3 * t)))
    return x * am * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.7 * gain * 0.8


def log(f, dur=0.6, gain=1.0):
    """a hollow log drum: a low, woody, quickly damped note with a soft beater thud"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.15) + 0.4 * np.sin(2 * np.pi * f * 2.3 * t) * np.exp(-t / 0.05)
         + 0.15 * np.sin(2 * np.pi * f * 4.1 * t) * np.exp(-t / 0.02))
    thud = np.convolve(RNG.standard_normal(len(t)), np.hanning(48) / 24, "same") * np.exp(-t / 0.004) * 0.5
    return (x + thud) * np.minimum(1, t / 0.0015) * gain


def stomp(dur=0.55, gain=1.0):
    """a very heavy footfall: a deep thump (with an octave so small speakers carry it) and a puff of earth"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(46 + 44 * np.exp(-t / 0.045)) / SR
    earth = noise_sweep(dur, 320, 110, q=0.8, a=0.003, d=0.07, s=0.0, r=0.1)
    return ((np.sin(ph) + 0.45 * np.sin(2 * ph) * np.exp(-t / 0.06)) * np.exp(-t / 0.13) + 0.5 * earth) * gain


def rattle(dur=0.3, n=9, gain=1.0):
    """dry seed pods shaken: a handful of short, bright ticks, a little uneven"""
    x = np.zeros(int(SR * dur))
    for k in range(n):
        i = int((k / n + RNG.uniform(-0.25, 0.25) / n) * (len(x) - 900))
        i = max(0, i)
        tick = np.convolve(np.convolve(RNG.standard_normal(700), [1, -0.9], "same"), np.hanning(7) / 3.5, "same") * np.exp(-np.arange(700) / 110)
        x[i:i + 700] += tick * RNG.uniform(0.5, 1.0)
    return x / (np.abs(x).max() + 1e-9) * gain * 0.6


def flute(f, dur=0.45, gain=1.0):
    """a bone flute / ocarina: a soft, round, breathy tone with a slow waver that comes in late"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (1 + 0.006 * np.clip(t / dur * 2 - 0.6, 0, 1) * np.sin(2 * np.pi * 5 * t))) / SR
    breath = np.convolve(RNG.standard_normal(len(t)), np.hanning(24) / 12, "same") * 0.05
    e = np.minimum(1, t / 0.03) * np.clip((dur - t) / 0.12, 0, 1) ** 1.5
    return (np.sin(ph) + 0.1 * np.sin(3 * ph) + breath * (0.6 + 0.4 * np.exp(-t / 0.05) * 3)) * e * gain * 0.75


def crunch(dur=0.35, density=45, gain=1.0):
    """twigs and dry fern snapping underfoot: irregular little cracks"""
    n = int(SR * dur)
    x = np.zeros(n)
    for _ in range(int(dur * density)):
        i = RNG.integers(0, n - 300)
        x[i:i + 300] += RNG.standard_normal(300) * np.exp(-np.arange(300) / RNG.uniform(15, 60)) * RNG.uniform(0.3, 1.0)
    x = np.convolve(x, np.hanning(26) / 13, "same")             # dry wood, not hiss
    return x / (np.abs(x).max() + 1e-9) * np.linspace(1, 0.2, n) * gain * 0.6


def wind(dur=1.5, f0=260, f1=420, gain=1.0):
    """air moving over the meadow: soft, low band-passed noise swelling and easing"""
    return noise_sweep(dur, f0, f1, q=2.0, a=dur * 0.35, d=dur, s=0.85, r=dur * 0.45) * gain


def sounds():
    s = {}
    # default: one knock on the log drum
    s["default"] = finish(place(S(1.3), log(hz("D4"), 0.5), 0, 0.9), -7, **VALLEY)
    # information: two log notes rising, a flute note above
    tr = place(S(1.5), log(hz("A3")), 0, 0.85, -0.2)
    tr = place(tr, log(hz("D4")), 0.13, 0.8, 0.2)
    tr = place(tr, flute(hz("A4"), 0.4), 0.13, 0.35)
    s["asterisk"] = finish(tr, -6, **VALLEY)
    # system notification: a single soft flute note
    s["notify_system"] = finish(place(S(1.2), flute(hz("E5"), 0.3), 0, 0.8), -12, **VALLEY)   # a held note: lower peak
    # warning: a short questioning call that rises, and a shake of the rattle
    tr = place(S(1.6), call(150, 215, 0.5, bend=1.6), 0, 0.85)
    tr = place(tr, rattle(0.28, 8), 0.46, 0.3, 0.2)
    s["exclamation"] = finish(tr, -5, **VALLEY)
    # critical stop: a heavy footfall, a low bellow falling away, a second footfall
    tr = place(S(2.2), stomp(), 0, 0.95)
    tr = place(tr, call(190, 105, 0.95, rough=0.4, bend=0.8), 0.1, 0.85)
    tr = place(tr, stomp(), 0.62, 0.75, 0.2)
    s["critical"] = finish(tr, -4, **VALLEY)
    # notification: three log notes up the scale
    tr = S(1.6)
    for i, nt in enumerate(("A3", "C4", "E4")):
        tr = place(tr, log(hz(nt), 0.6), i * 0.09, 0.8, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **VALLEY)
    # instant message: two quick, higher knocks
    tr = place(S(), log(hz("E4"), 0.3), 0, 0.85, -0.3)
    tr = place(tr, log(hz("A4"), 0.35), 0.1, 0.85, 0.3)
    s["message"] = finish(tr, -6, **VALLEY)
    # new mail: a shake of the rattle, then two flute notes rising
    tr = place(S(2), rattle(0.26, 8), 0, 0.4)
    tr = place(tr, flute(hz("E4"), 0.22), 0.24, 0.75, -0.15)
    tr = place(tr, flute(hz("A4"), 0.42), 0.42, 0.75, 0.15)
    tr = place(tr, log(hz("A3"), 0.5), 0.42, 0.4)
    s["mail"] = finish(tr, -6, **VALLEY)
    # calendar reminder: a pair of log notes, twice, over a breath of wind
    tr = place(S(2.6), wind(2.2), 0, 0.22)
    for k in range(2):
        tr = place(tr, log(hz("E4"), 0.5), k * 0.9 + 0.1, 0.8, -0.2)
        tr = place(tr, log(hz("A3"), 0.6), k * 0.9 + 0.26, 0.8, 0.2)
    s["reminder"] = finish(tr, -5, **VALLEY)
    # device connect: a soft footfall, then two log notes rising
    tr = place(S(1.5), stomp(0.4), 0, 0.5)
    tr = place(tr, log(hz("D4"), 0.5), 0.1, 0.75)
    tr = place(tr, log(hz("A4"), 0.5), 0.2, 0.7, 0.2)
    s["connect"] = finish(tr, -5, **VALLEY)
    # device disconnect: the mirror, two log notes falling and a soft footfall
    tr = place(S(1.5), log(hz("A4"), 0.5), 0, 0.7, 0.2)
    tr = place(tr, log(hz("D4"), 0.5), 0.1, 0.75)
    tr = place(tr, stomp(0.4), 0.22, 0.5)
    s["disconnect"] = finish(tr, -5, **VALLEY)
    # device failed: three dull knocks on a dead log, stepping down
    tr = S(1.2)
    for k, nt in enumerate(("D4", "C4", "A3")):
        tr = place(tr, log(hz(nt) * 0.5, 0.2), k * 0.14, 0.9)
    s["device_fail"] = finish(tr, -5, **VALLEY)
    # low battery: two slow flute notes stepping down, a tired little call far off
    tr = place(S(2.2), flute(hz("E4"), 0.4), 0, 0.8)
    tr = place(tr, flute(hz("C4"), 0.55), 0.42, 0.8)
    tr = place(tr, call(170, 130, 0.5, rough=0.2), 1.0, 0.3, -0.4)
    s["battery_low"] = finish(tr, -13, **VALLEY)
    # critical battery: urgent pairs of footfall and log knock
    tr = S(1.8)
    for k in range(2):
        tr = place(tr, stomp(0.35), k * 0.45, 0.8)
        tr = place(tr, log(hz("A3"), 0.3), k * 0.45 + 0.16, 0.8)
        tr = place(tr, log(hz("A3"), 0.3), k * 0.45 + 0.28, 0.7)
    s["battery_critical"] = finish(tr, -7, **VALLEY)
    # user account control: a low call swells, then two log notes ask for attention
    tr = place(S(2.2), call(125, 160, 0.7, rough=0.2), 0, 0.6)
    tr = place(tr, log(hz("D4"), 0.5), 0.66, 0.75, -0.2)
    tr = place(tr, log(hz("A4"), 0.5), 0.84, 0.7, 0.2)
    s["uac"] = finish(tr, -5, **VALLEY)
    # sign in: wind over the meadow, footfalls coming nearer, a long rising call, then log drum and flute climb
    tr = S(4.2)
    tr = place(tr, wind(3.4, 240, 420), 0, 0.3)
    for k in range(3):
        tr = place(tr, stomp(), 0.15 + k * 0.42, 0.35 + 0.2 * k, -0.5 + 0.25 * k)
    tr = place(tr, call(110, 185, 1.3, rough=0.22, bend=1.3), 1.15, 0.7)
    for i, nt in enumerate(("A3", "C4", "D4", "E4", "A4")):
        tr = place(tr, log(hz(nt), 0.7), 2.25 + i * 0.11, 0.6, (i - 2) * 0.18)
    tr = place(tr, flute(hz("A4"), 0.3), 2.58, 0.45, -0.2)
    tr = place(tr, flute(hz("E5"), 0.8), 2.8, 0.45, 0.2)
    s["logon"] = finish(tr, -4, **VALLEY)
    # unlock: a knock and two rising flute notes
    tr = place(S(1.5), log(hz("A3"), 0.4), 0, 0.7)
    tr = place(tr, flute(hz("D5"), 0.16), 0.08, 0.7, -0.15)
    tr = place(tr, flute(hz("A5"), 0.34), 0.2, 0.65, 0.15)
    s["unlock"] = finish(tr, -7, **VALLEY)
    # sign out: the flute walks down, a call fades into the distance, a last far footfall
    tr = S(3.6)
    for i, nt in enumerate(("E5", "D5", "A4", "E4")):
        tr = place(tr, flute(hz(nt), 0.24 if i < 3 else 0.7), i * 0.2, 0.6, (1.5 - i) * 0.2)
    tr = place(tr, call(170, 115, 1.3, rough=0.2, bend=0.8) * np.linspace(1, 0.15, int(SR * 1.3)), 0.75, 0.45, 0.3)
    tr = place(tr, stomp(), 2.0, 0.3, 0.4)
    s["logoff"] = finish(tr, -9, **VALLEY)
    # empty recycle bin: one great footfall flattens it - twigs snap, pods scatter
    tr = place(S(2), stomp(0.6), 0, 0.95)
    tr = place(tr, crunch(0.4), 0.03, 0.5)
    tr = place(tr, rattle(0.3, 7), 0.3, 0.3, 0.3)
    s["empty_bin"] = finish(tr, -5, **VALLEY)
    # nudge: a quick shake of the rattle and two knocks
    tr = place(S(), rattle(0.2, 7), 0, 0.5)
    tr = place(tr, log(hz("E4"), 0.25), 0.16, 0.8, -0.3)
    tr = place(tr, log(hz("E4"), 0.25), 0.26, 0.8, 0.3)
    s["nudge"] = finish(tr, -6, **VALLEY)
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
