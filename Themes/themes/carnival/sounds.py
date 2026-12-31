"""Carnival's sound scheme: a fairground organ, glockenspiel bells, a slide whistle, a clown's horn and the circus
drums, all synthesised.

Language: pleasant events are soft organ pipes and bells that rise (info, connect, unlock); warnings are a short drum
roll with a falling organ third; errors are the clown's horn and the bass drum. Notes come from C major, the pipes are
flute-like rather than reedy and nothing is held long, so it stays playful without nagging at desktop volume. A
short, light reverb keeps it out of doors on the showground.

  python themes/carnival/sounds.py  -> build/carnival/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(53)
FAIR = dict(mix=0.16, size=0.8)          # open air between the tents: little, short reverb


def pipe(f, dur=0.3, gain=1.0, trem=5.5):
    """a fairground-organ (calliope) pipe: a flute-like tone with a breathy chiff as it speaks and a gentle tremulant"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (1 + 0.004 * np.sin(2 * np.pi * trem * t))) / SR
    x = np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.16 * np.sin(3 * ph) + 0.05 * np.sin(4 * ph)
    chiff = RNG.standard_normal(len(t)) * np.exp(-t / 0.012) * 0.16
    e = np.minimum(1, t / 0.012) * np.clip((dur - t) / 0.06, 0, 1) ** 1.5           # speaks, holds, stops
    return (x * (1 + 0.07 * np.sin(2 * np.pi * trem * t)) + chiff) * e * gain * 0.6


def bell(f, dur=0.9, gain=1.0):
    """a glockenspiel bar: a clear struck tone with bright partials that die away quickly"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.32) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / 0.12)
         + 0.16 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t / 0.045))
    tick = RNG.standard_normal(len(t)) * np.exp(-t / 0.0015) * 0.15
    return (x + tick) * np.minimum(1, t / 0.001) * gain


def drum(dur=0.4, f=96, gain=1.0):
    """the bass drum: a soft, round thump whose pitch drops"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (0.55 + 0.45 * np.exp(-t / 0.05))) / SR
    beat = RNG.standard_normal(len(t)) * np.exp(-t / 0.004) * 0.25
    return (np.sin(ph) + 0.3 * np.sin(2 * ph) * np.exp(-t / 0.04) + beat) * np.exp(-t / 0.11) * gain


def roll(dur=0.6, rate=26, gain=1.0, swell=True):
    """a snare-drum roll: quick strokes of noise, growing (the 'and now...' roll)"""
    x = noise_sweep(dur, 2400, 3400, q=0.8, a=0.005, d=dur, s=1.0, r=0.04)
    t = np.arange(len(x)) / SR
    strokes = (0.5 + 0.5 * np.sin(2 * np.pi * rate * t)) ** 3
    return x * strokes * ((0.35 + 0.65 * t / dur) if swell else 1.0) * gain


def cymbal(dur=0.6, gain=1.0):
    """a small cymbal: a bright splash of noise that fades"""
    return noise_sweep(dur, 6500, 9000, q=0.6, a=0.002, d=dur * 0.3, s=0.0, r=dur * 0.5) * gain


def slide(f0, f1, dur=0.3, gain=1.0):
    """a slide whistle: a pure tone sliding f0 -> f1 with a little wobble"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur) * (1 + 0.01 * np.sin(2 * np.pi * 7 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) + 0.1 * np.sin(2 * ph)) * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.6 * gain


def honk(f=233, dur=0.2, gain=1.0):
    """the clown's rubber-bulb horn: a short reedy toot that sags in pitch"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (1.04 - 0.1 * t / dur)) / SR
    x = sum(w * np.sin(k * ph) for k, w in ((1, 1.0), (2, 0.6), (3, 0.5), (4, 0.25), (5, 0.18), (6, 0.08)))
    e = np.minimum(1, t / 0.008) * np.clip((dur - t) / 0.05, 0, 1)
    return x * e * gain * 0.4


def sounds():
    s = {}
    # default: one bell
    s["default"] = finish(place(S(1.2), bell(hz("G5"), 0.6), 0, 0.85), -8, **FAIR)
    # information: two organ pipes rising, a bell on top
    tr = place(S(1.4), pipe(hz("C5"), 0.16), 0, 0.75, -0.2)
    tr = place(tr, pipe(hz("E5"), 0.26), 0.14, 0.75, 0.2)
    tr = place(tr, bell(hz("G6"), 0.6), 0.14, 0.3)
    s["asterisk"] = finish(tr, -7, **FAIR)
    # system notification: a single soft bell
    s["notify_system"] = finish(place(S(1.2), bell(hz("E6"), 0.7), 0, 0.8), -9, **FAIR)
    # warning: a short drum roll, then the organ falls a third
    tr = place(S(1.6), roll(0.32, swell=True), 0, 0.5)
    tr = place(tr, pipe(hz("G4"), 0.18), 0.34, 0.8, -0.15)
    tr = place(tr, pipe(hz("E4"), 0.3), 0.52, 0.8, 0.15)
    s["exclamation"] = finish(tr, -9, **FAIR)       # held pipes carry: lower peak, same loudness as the bells
    # critical stop: the bass drum and two honks of the clown's horn, the second lower
    tr = place(S(1.6), drum(0.45), 0, 0.9)
    tr = place(tr, honk(262, 0.16), 0.05, 0.8, -0.2)
    tr = place(tr, honk(208, 0.3), 0.26, 0.85, 0.2)
    tr = place(tr, drum(0.45, 84), 0.28, 0.7)
    s["critical"] = finish(tr, -5, **FAIR)
    # notification: three bells up the chord
    tr = S(1.6)
    for i, nt in enumerate(("C6", "E6", "G6")):
        tr = place(tr, bell(hz(nt), 0.7), i * 0.08, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -7, **FAIR)
    # instant message: two quick toots on the organ
    tr = place(S(), pipe(hz("G5"), 0.09), 0, 0.8, -0.3)
    tr = place(tr, pipe(hz("C6"), 0.14), 0.1, 0.8, 0.3)
    s["message"] = finish(tr, -7, **FAIR)
    # new mail: a little organ run up the chord, a bell at the top
    tr = S(2)
    for i, nt in enumerate(("C5", "E5", "G5", "C6")):
        tr = place(tr, pipe(hz(nt), 0.1 if i < 3 else 0.3), i * 0.09, 0.65, (i - 1.5) * 0.25)
    tr = place(tr, bell(hz("C7"), 0.7), 0.27, 0.4)
    s["mail"] = finish(tr, -7, **FAIR)
    # calendar reminder: the carousel's bell pair, twice
    tr = S(2.4)
    for k in range(2):
        tr = place(tr, bell(hz("E6"), 0.6), k * 0.8, 0.7, -0.2)
        tr = place(tr, bell(hz("C6"), 0.7), k * 0.8 + 0.16, 0.7, 0.2)
    s["reminder"] = finish(tr, -6, **FAIR)
    # device connect: the slide whistle goes up to a bell
    tr = place(S(1.4), slide(500, 1000, 0.2), 0, 0.6)
    tr = place(tr, bell(hz("C6"), 0.6), 0.18, 0.7)
    s["connect"] = finish(tr, -6, **FAIR)
    # device disconnect: the mirror, a bell and the whistle sliding down
    tr = place(S(1.4), bell(hz("C6"), 0.5), 0, 0.65)
    tr = place(tr, slide(1000, 500, 0.22), 0.1, 0.6)
    s["disconnect"] = finish(tr, -8, **FAIR)
    # device failed: three short horn toots stepping down
    tr = S(1.2)
    for k, f in enumerate((262, 233, 196)):
        tr = place(tr, honk(f, 0.1), k * 0.14, 0.7)
    s["device_fail"] = finish(tr, -6, **FAIR)
    # low battery: two slow organ notes stepping down, a soft drum
    tr = place(S(2), pipe(hz("E5"), 0.36), 0, 0.75)
    tr = place(tr, pipe(hz("C5"), 0.5), 0.4, 0.75)
    tr = place(tr, drum(0.4, 80), 0.9, 0.4)
    s["battery_low"] = finish(tr, -13, **FAIR)
    # critical battery: horn and drum together, twice, quickly
    tr = S(1.6)
    for k in range(2):
        tr = place(tr, honk(233, 0.14), k * 0.4, 0.8)
        tr = place(tr, drum(0.3), k * 0.4, 0.7)
        tr = place(tr, honk(196, 0.14), k * 0.4 + 0.17, 0.8)
    s["battery_critical"] = finish(tr, -5, **FAIR)
    # user account control: the ring's drum roll, then two pipes ask for attention
    tr = place(S(2), roll(0.5), 0, 0.5)
    tr = place(tr, pipe(hz("G5"), 0.16), 0.52, 0.7, -0.2)
    tr = place(tr, pipe(hz("C6"), 0.3), 0.7, 0.7, 0.2)
    s["uac"] = finish(tr, -9, **FAIR)
    # sign in: the show opens - a drum roll, the organ's fanfare in thirds, a cymbal and a sprinkle of bells
    tr = S(4)
    tr = place(tr, roll(0.9), 0, 0.45)
    tr = place(tr, drum(0.5), 0.9, 0.8)
    tr = place(tr, cymbal(0.9), 0.9, 0.3)
    for i, (nt, low, d) in enumerate((("G5", "E5", 0.14), ("G5", "E5", 0.14), ("A5", "F5", 0.14), ("G5", "E5", 0.22),
                                      ("C6", "G5", 0.7))):
        at = 0.92 + (0.0, 0.17, 0.34, 0.51, 0.8)[i]
        tr = place(tr, pipe(hz(nt), d), at, 0.6, 0.2)
        tr = place(tr, pipe(hz(low), d), at, 0.45, -0.2)
    tr = place(tr, pipe(hz("C4"), 0.7), 1.72, 0.4)
    for i, nt in enumerate(("C6", "E6", "G6", "C7", "E7")):
        tr = place(tr, bell(hz(nt), 1.0), 1.8 + i * 0.08, 0.35, (i - 2) * 0.2)
    s["logon"] = finish(tr, -5, **FAIR)
    # unlock: a bell, then two rising pipes
    tr = place(S(1.4), bell(hz("G6"), 0.5), 0, 0.5)
    tr = place(tr, pipe(hz("E5"), 0.1), 0.06, 0.7, -0.15)
    tr = place(tr, pipe(hz("G5"), 0.22), 0.17, 0.7, 0.15)
    s["unlock"] = finish(tr, -6, **FAIR)
    # sign out: the organ walks down the chord, a last bell and a soft drum as the lights go out
    tr = S(3.2)
    for i, nt in enumerate(("C6", "G5", "E5", "C5")):
        tr = place(tr, pipe(hz(nt), 0.2 if i < 3 else 0.7), i * 0.2, 0.6, (1.5 - i) * 0.2)
    tr = place(tr, pipe(hz("C4"), 0.7), 0.6, 0.35)
    tr = place(tr, bell(hz("C6"), 1.2), 0.62, 0.4)
    tr = place(tr, drum(0.5, 78), 1.25, 0.4)
    s["logoff"] = finish(tr, -7, **FAIR)
    # empty recycle bin: the slide whistle falls, the bass drum lands and a cymbal splashes
    tr = place(S(1.8), slide(1400, 300, 0.38), 0, 0.6)
    tr = place(tr, drum(0.5, 90), 0.38, 0.9)
    tr = place(tr, cymbal(0.5), 0.39, 0.3)
    s["empty_bin"] = finish(tr, -6, **FAIR)
    # nudge: a quick two-bell jingle
    tr = S()
    for k in range(5):
        tr = place(tr, bell(hz("G6" if k % 2 else "E6"), 0.25), k * 0.06, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -7, **FAIR)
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
