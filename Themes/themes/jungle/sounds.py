"""Jungle's sound scheme: birdcalls, bamboo knocks, insect trills, a tree frog and rustling leaves, all synthesised.

Language: pleasant events are bird whistles and hollow bamboo notes that rise (info, connect, unlock), warnings are
an alarm bird's repeated call, errors are a low frog croak with a falling knock. Pentatonic notes keep it consonant,
and a short, bright, open-air reverb (canopy, no walls) keeps it outdoors.

  python themes/jungle/sounds.py  -> build/jungle/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(7)
AIR = dict(mix=0.18, size=0.7)           # open air under the canopy: little, short reverb


def whistle(f0, f1, dur=0.14, vib=0.0, gain=1.0, bend=1.0):
    """a bird whistle: a pure tone gliding f0 -> f1 (curve 'bend'), quick attack, optional warble"""
    t = t_axis(dur)
    u = (t / dur) ** bend
    f = f0 * (f1 / f0) ** u * (1 + vib * np.sin(2 * np.pi * 38 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.6
    return (np.sin(ph) + 0.08 * np.sin(2 * ph)) * e * gain


def trill(f, dur, rate=24, gain=1.0, depth=0.12):
    """a fast bird trill: a whistle pulsing on and off with a little pitch flick per note"""
    t = t_axis(dur)
    gate = (0.5 + 0.5 * np.sin(2 * np.pi * rate * t)) ** 3
    fr = f * (1 + depth * (0.5 + 0.5 * np.sin(2 * np.pi * rate * t + 1.2)))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    return np.sin(ph) * gate * env(len(t), a=0.02, d=dur, s=0.8, r=0.05) * gain


def bamboo(f, dur=0.5, gain=1.0):
    """a hollow bamboo / wooden knock: a damped tone with inharmonic partials and a click"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.12) + 0.45 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / 0.05)
         + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t / 0.02))
    click = RNG.standard_normal(len(t)) * np.exp(-t / 0.002) * 0.3
    return (x + click) * np.minimum(1, t / 0.001) * gain


def croak(f0=120, dur=0.35, pulses=14, gain=1.0):
    """a tree-frog croak: a low buzzy tone gated into quick pulses, pitch sagging"""
    t = t_axis(dur)
    f = f0 * (1 - 0.15 * t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    buzz = np.sign(np.sin(ph)) * 0.5 + np.sin(ph)
    gate = (0.5 + 0.5 * np.sin(2 * np.pi * pulses / dur * t)) ** 2
    return buzz * gate * env(len(t), a=0.01, d=dur, s=0.7, r=0.06) * gain * 0.5


def insects(dur, f=4200, rate=60, gain=1.0):
    """a cicada / cricket shimmer: narrow-band noise chopped very fast"""
    x = noise_sweep(dur, f, f * 1.05, q=12, a=dur * 0.2, d=dur, s=0.9, r=dur * 0.3)
    t = np.arange(len(x)) / SR
    return x * (0.5 + 0.5 * np.sin(2 * np.pi * rate * t)) ** 2 * gain


def rustle(dur=0.4, gain=1.0, hi=True):
    """leaves rustling: soft broadband noise in little irregular bursts"""
    n = int(SR * dur)
    x = noise_sweep(dur, 2500 if hi else 900, 6000 if hi else 2500, q=0.9, a=0.03, d=dur, s=0.8, r=dur * 0.4)
    bursts = np.zeros(n)
    for _ in range(int(dur * 30)):
        i = RNG.integers(0, max(1, n - 400))
        bursts[i:i + 400] += np.hanning(400)
    return x * np.clip(bursts, 0, 1) * gain


def sounds():
    s = {}
    # default: one short rising whistle
    s["default"] = finish(place(S(), whistle(hz("E6"), hz("A6"), 0.12), 0, 0.9), -8, **AIR)
    # information: two whistled notes, rising
    tr = place(S(), whistle(hz("A5"), hz("C#6"), 0.12), 0, 0.8, -0.2)
    tr = place(tr, whistle(hz("C#6"), hz("E6"), 0.14), 0.12, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **AIR)
    # system notification: a single bamboo note
    s["notify_system"] = finish(place(S(), bamboo(hz("E5"), 0.5), 0, 0.8), -9, **AIR)
    # warning: an alarm bird calling twice
    tr = S(1.5)
    for k in range(2):
        tr = place(tr, whistle(hz("B5"), hz("F#5"), 0.16, bend=0.5), k * 0.22, 0.9)
    s["exclamation"] = finish(tr, -5, **AIR)
    # critical stop: a frog croak, a falling knock and a startled flutter of leaves
    tr = place(S(1.5), croak(110, 0.4), 0, 0.9)
    tr = place(tr, bamboo(hz("A3"), 0.6), 0.05, 0.7)
    tr = place(tr, rustle(0.5), 0.15, 0.5, 0.3)
    s["critical"] = finish(tr, -4, **AIR)
    # notification: three bamboo notes up the scale
    tr = S()
    for i, nt in enumerate(("A5", "C#6", "E6")):
        tr = place(tr, bamboo(hz(nt), 0.45), i * 0.08, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **AIR)
    # instant message: a quick two-note chirp
    tr = place(S(), whistle(hz("E6"), hz("B6"), 0.06), 0, 0.85, -0.3)
    tr = place(tr, whistle(hz("A6"), hz("C#7"), 0.06), 0.08, 0.85, 0.3)
    s["message"] = finish(tr, -7, **AIR)
    # new mail: a little trill landing on two bamboo notes
    tr = place(S(2), trill(hz("C#6"), 0.3, 26), 0, 0.5)
    tr = place(tr, bamboo(hz("B5"), 0.5), 0.32, 0.65, -0.15)
    tr = place(tr, bamboo(hz("E6"), 0.5), 0.4, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **AIR)
    # calendar reminder: a toucan-like croaky call, twice
    tr = S(2.5)
    for k in range(2):
        for j in range(3):
            tr = place(tr, whistle(hz("D5"), hz("A4"), 0.09, vib=0.05), k * 0.9 + j * 0.13, 0.75, (j - 1) * 0.2)
    s["reminder"] = finish(tr, -5, **AIR)
    # device connect: leaves rustle, a rising whistle lands on two knocks
    tr = place(S(1.5), rustle(0.25), 0, 0.35)
    tr = place(tr, whistle(hz("E5"), hz("A5"), 0.16), 0.1, 0.6)
    tr = place(tr, bamboo(hz("A5"), 0.4), 0.26, 0.6)
    tr = place(tr, bamboo(hz("E6"), 0.4), 0.33, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **AIR)
    # device disconnect: the mirror, knock then a falling whistle into the leaves
    tr = place(S(1.5), bamboo(hz("E6"), 0.4), 0, 0.55, 0.2)
    tr = place(tr, whistle(hz("A5"), hz("E5"), 0.18), 0.08, 0.6)
    tr = place(tr, rustle(0.25), 0.22, 0.3)
    s["disconnect"] = finish(tr, -5, **AIR)
    # device failed: three short croaks
    tr = S()
    for k in range(3):
        tr = place(tr, croak(140 - k * 12, 0.12, 4), k * 0.13, 0.85)
    s["device_fail"] = finish(tr, -5, **AIR)
    # low battery: two slow bamboo notes stepping down
    tr = place(S(1.5), bamboo(hz("E5"), 0.6), 0, 0.8)
    tr = place(tr, bamboo(hz("C#5"), 0.7), 0.3, 0.8)
    s["battery_low"] = finish(tr, -5, **AIR)
    # critical battery: urgent repeated alarm-bird pair
    tr = S(1.5)
    for k in range(2):
        tr = place(tr, whistle(hz("C6"), hz("A5"), 0.1), k * 0.4, 0.85)
        tr = place(tr, whistle(hz("C6"), hz("A5"), 0.1), k * 0.4 + 0.14, 0.85)
    s["battery_critical"] = finish(tr, -4, **AIR)
    # user account control: the insects swell, then a bird asks for attention
    tr = place(S(2), insects(0.9), 0, 0.25)
    tr = place(tr, whistle(hz("E5"), hz("B5"), 0.2), 0.45, 0.6, -0.2)
    tr = place(tr, whistle(hz("B5"), hz("E6"), 0.2), 0.62, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **AIR)
    # sign in: the jungle wakes: insects rise, leaves stir, a dawn chorus, a pentatonic run of bamboo
    tr = S(3.5)
    tr = place(tr, insects(2.8, 4300), 0, 0.22, -0.3)
    tr = place(tr, insects(2.4, 5200, 45), 0.3, 0.16, 0.4)
    tr = place(tr, rustle(1.2, hi=False), 0.2, 0.35)
    for k, (a, b, at, p) in enumerate(((hz("E6"), hz("A6"), 0.6, -0.5), (hz("A6"), hz("C#7"), 0.85, 0.5),
                                      (hz("B5"), hz("E6"), 1.05, -0.2))):
        tr = place(tr, whistle(a, b, 0.14), at, 0.4, p)
    tr = place(tr, trill(hz("C#6"), 0.35, 22), 1.2, 0.3, 0.3)
    for i, nt in enumerate(("A4", "C#5", "E5", "A5", "C#6")):
        tr = place(tr, bamboo(hz(nt), 0.9), 1.55 + i * 0.09, 0.45, (i - 2) * 0.2)
    s["logon"] = finish(tr, -4, **AIR)
    # unlock: a rustle and two rising chirps
    tr = place(S(1.5), rustle(0.2), 0, 0.35)
    tr = place(tr, whistle(hz("A5"), hz("E6"), 0.09), 0.12, 0.7)
    tr = place(tr, whistle(hz("C#6"), hz("A6"), 0.09), 0.22, 0.65)
    s["unlock"] = finish(tr, -5, **AIR)
    # sign out: the bamboo run falls, a last call, the insects fade
    tr = S(3)
    for i, nt in enumerate(("E6", "C#6", "A5", "E5")):
        tr = place(tr, bamboo(hz(nt), 0.8), i * 0.1, 0.45, (1 - i) * 0.2)
    tr = place(tr, whistle(hz("A5"), hz("E5"), 0.3, bend=0.6), 0.5, 0.4)
    tr = place(tr, insects(1.8, 4000) * np.linspace(1, 0, int(SR * 1.8)), 0.3, 0.22)
    s["logoff"] = finish(tr, -4, **AIR)
    # empty recycle bin: a branch shaken: big rustle with a few twig knocks
    tr = place(S(1.5), rustle(0.7, hi=False), 0, 0.7)
    for k in range(4):
        tr = place(tr, bamboo(hz("E4") * (1 + 0.3 * k), 0.15), 0.05 + k * 0.09, 0.35, RNG.uniform(-0.6, 0.6))
    s["empty_bin"] = finish(tr, -6, **AIR)
    # nudge: a chattering little bird
    tr = S()
    for k in range(5):
        tr = place(tr, whistle(hz("A6") * (1.06 if k % 2 else 1), hz("E6"), 0.05), k * 0.06, 0.75, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **AIR)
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
