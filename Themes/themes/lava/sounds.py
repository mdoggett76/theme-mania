"""Lava's sound scheme: deep rumbles, steam hisses, crackling cooling rock, lava bubbles and warm obsidian chimes,
all synthesised.

Language: pleasant events are warm, bell-like obsidian chimes and rising lava-bubble pops (info, connect, unlock);
warnings are a rumble with a hiss of steam; errors are a deep rumble with a rock crack. Notes come from a minor
pentatonic in a low register, and a large, dark reverb (a cavern of cooled rock) keeps it heavy.

  python themes/lava/sounds.py  -> build/lava/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(11)
CAVE = dict(mix=0.3, size=1.5)           # a dark cavern: more and longer reverb than the jungle's open air


def obsidian(f, dur=0.9, gain=1.0):
    """a warm struck-glass chime: a sine with a few inharmonic partials, a soft attack and a long decay"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.45) + 0.35 * np.sin(2 * np.pi * f * 2.02 * t) * np.exp(-t / 0.25)
         + 0.18 * np.sin(2 * np.pi * f * 3.9 * t) * np.exp(-t / 0.09) + 0.08 * np.sin(2 * np.pi * f * 6.3 * t) * np.exp(-t / 0.04))
    return x * np.minimum(1, t / 0.004) * gain


def bubble(f0=180, f1=520, dur=0.12, gain=1.0):
    """a thick lava bubble popping: a quick rising sine (a 'bloop') with a tiny click at the burst"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur) ** 0.7
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.8
    x = np.sin(ph) * e
    k = int(len(t) * 0.92)
    x[k:k + 60] += RNG.standard_normal(min(60, len(t) - k)) * 0.25
    return x * gain


def rumble(dur=1.0, f=55, gain=1.0, a=0.15, r=0.4):
    """a deep volcanic rumble: low band-passed noise with a slow wobble"""
    x = noise_sweep(dur, f, f * 0.8, q=1.4, a=a, d=dur, s=0.9, r=r)
    t = np.arange(len(x)) / SR
    return x * (0.75 + 0.25 * np.sin(2 * np.pi * 3.1 * t + 0.6 * np.sin(2 * np.pi * 0.9 * t))) * gain


def hiss(dur=0.6, f0=3000, f1=7000, gain=1.0):
    """a jet of steam: bright noise swelling and fading"""
    return noise_sweep(dur, f0, f1, q=0.8, a=dur * 0.15, d=dur, s=0.85, r=dur * 0.5) * gain


def crackle(dur=0.5, density=40, gain=1.0):
    """cooling rock crackling: sparse sharp clicks of different sizes"""
    n = int(SR * dur)
    x = np.zeros(n)
    for _ in range(int(dur * density)):
        i = int(RNG.integers(0, max(1, n - 300)))
        ln = int(RNG.integers(30, 260))
        x[i:i + ln] += RNG.standard_normal(ln) * np.exp(-np.arange(ln) / (ln / 5)) * RNG.uniform(0.3, 1.0)
    return x * gain * 0.6


def crack(f=90, dur=0.5, gain=1.0):
    """a rock splitting: a sharp broadband snap into a low thud"""
    t = t_axis(dur)
    snap = RNG.standard_normal(len(t)) * np.exp(-t / 0.008)
    thud = np.sin(2 * np.pi * f * t * (1 - 0.3 * t / dur)) * np.exp(-t / 0.12)
    return (0.7 * snap + thud) * gain


def sounds():
    s = {}
    # default: one warm chime
    s["default"] = finish(place(S(1.5), obsidian(hz("E5"), 0.7), 0, 0.9), -8, **CAVE)
    # information: two chimes rising
    tr = place(S(1.5), obsidian(hz("A4")), 0, 0.8, -0.2)
    tr = place(tr, obsidian(hz("E5")), 0.13, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **CAVE)
    # system notification: one lava bubble and a low chime
    tr = place(S(1.5), bubble(), 0, 0.7)
    tr = place(tr, obsidian(hz("C5"), 0.8), 0.08, 0.6)
    s["notify_system"] = finish(tr, -8, **CAVE)
    # warning: a rumble with a hiss of steam on top
    tr = place(S(1.6), rumble(1.1, 60), 0, 0.9)
    tr = place(tr, hiss(0.6), 0.25, 0.35, 0.3)
    s["exclamation"] = finish(tr, -5, **CAVE)
    # critical stop: a deep rumble, a rock crack and crackling
    tr = place(S(2), rumble(1.4, 45), 0, 1.0)
    tr = place(tr, crack(80, 0.6), 0.1, 0.9)
    tr = place(tr, crackle(0.8), 0.2, 0.5, -0.3)
    s["critical"] = finish(tr, -4, **CAVE)
    # notification: three chimes up a minor pentatonic
    tr = S(1.8)
    for i, nt in enumerate(("A4", "C5", "E5")):
        tr = place(tr, obsidian(hz(nt), 0.8), i * 0.09, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **CAVE)
    # instant message: two quick bubbles
    tr = place(S(), bubble(220, 600, 0.09), 0, 0.85, -0.3)
    tr = place(tr, bubble(260, 720, 0.09), 0.1, 0.85, 0.3)
    s["message"] = finish(tr, -6, **CAVE)
    # new mail: a burble of bubbles landing on two chimes
    tr = S(2)
    for k in range(4):
        tr = place(tr, bubble(150 + k * 40, 420 + k * 80, 0.08), k * 0.07, 0.5, RNG.uniform(-0.4, 0.4))
    tr = place(tr, obsidian(hz("G4"), 0.8), 0.3, 0.6, -0.15)
    tr = place(tr, obsidian(hz("D5"), 0.8), 0.38, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **CAVE)
    # calendar reminder: a chime pair, twice, over a soft rumble
    tr = place(S(2.6), rumble(2.2, 70, a=0.4, r=0.8), 0, 0.3)
    for k in range(2):
        tr = place(tr, obsidian(hz("E5"), 0.6), k * 0.9 + 0.1, 0.7, -0.2)
        tr = place(tr, obsidian(hz("A5"), 0.6), k * 0.9 + 0.24, 0.65, 0.2)
    s["reminder"] = finish(tr, -5, **CAVE)
    # device connect: steam hisses up, a bubble, two rising chimes
    tr = place(S(1.6), hiss(0.3, 2000, 6000), 0, 0.3)
    tr = place(tr, bubble(160, 480), 0.12, 0.6)
    tr = place(tr, obsidian(hz("A4"), 0.6), 0.22, 0.6)
    tr = place(tr, obsidian(hz("E5"), 0.6), 0.3, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **CAVE)
    # device disconnect: the mirror: falling chimes, the steam dies away
    tr = place(S(1.6), obsidian(hz("E5"), 0.6), 0, 0.55, 0.2)
    tr = place(tr, obsidian(hz("A4"), 0.6), 0.08, 0.6)
    tr = place(tr, hiss(0.35, 6000, 1800), 0.18, 0.25)
    s["disconnect"] = finish(tr, -5, **CAVE)
    # device failed: three dull rock knocks
    tr = S(1.2)
    for k in range(3):
        tr = place(tr, crack(110 - k * 12, 0.2), k * 0.14, 0.7)
    s["device_fail"] = finish(tr, -5, **CAVE)
    # low battery: two slow chimes stepping down, the lava cooling
    tr = place(S(2), obsidian(hz("C5"), 0.9), 0, 0.8)
    tr = place(tr, obsidian(hz("A4"), 1.0), 0.32, 0.8)
    tr = place(tr, crackle(0.6, 18), 0.4, 0.3)
    s["battery_low"] = finish(tr, -5, **CAVE)
    # critical battery: urgent rumbles with steam bursts
    tr = S(1.8)
    for k in range(2):
        tr = place(tr, rumble(0.35, 70, a=0.02, r=0.1), k * 0.45, 0.8)
        tr = place(tr, hiss(0.25), k * 0.45 + 0.05, 0.35)
    s["battery_critical"] = finish(tr, -4, **CAVE)
    # user account control: the ground rumbles, then two chimes ask for attention
    tr = place(S(2.2), rumble(1.0, 55), 0, 0.45)
    tr = place(tr, obsidian(hz("A4"), 0.7), 0.45, 0.6, -0.2)
    tr = place(tr, obsidian(hz("E5"), 0.7), 0.62, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **CAVE)
    # sign in: the volcano wakes: a long rumble, steam, bubbling, then a rising run of chimes
    tr = S(4)
    tr = place(tr, rumble(3.0, 48, a=0.8, r=1.2), 0, 0.6)
    tr = place(tr, hiss(1.2, 2500, 6500), 0.5, 0.2, 0.3)
    for k in range(6):
        tr = place(tr, bubble(140 + 30 * k, 400 + 60 * k, 0.1), 0.6 + k * 0.12, 0.35, RNG.uniform(-0.5, 0.5))
    for i, nt in enumerate(("A3", "C4", "E4", "A4", "C5", "E5")):
        tr = place(tr, obsidian(hz(nt), 1.2), 1.4 + i * 0.1, 0.5, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **CAVE)
    # unlock: a bubble and two rising chimes
    tr = place(S(1.5), bubble(170, 500), 0, 0.6)
    tr = place(tr, obsidian(hz("C5"), 0.6), 0.1, 0.7)
    tr = place(tr, obsidian(hz("G5"), 0.6), 0.2, 0.65)
    s["unlock"] = finish(tr, -5, **CAVE)
    # sign out: falling chimes, the rumble settles, a last crackle as the rock cools
    tr = S(3.5)
    for i, nt in enumerate(("E5", "C5", "A4", "E4")):
        tr = place(tr, obsidian(hz(nt), 1.0), i * 0.11, 0.5, (1 - i) * 0.2)
    tr = place(tr, rumble(2.2, 50, a=0.3, r=1.5) * np.linspace(1, 0, int(SR * 2.2)), 0.3, 0.5)
    tr = place(tr, crackle(1.2, 14), 1.4, 0.35)
    s["logoff"] = finish(tr, -4, **CAVE)
    # empty recycle bin: a rockfall: crack, rumble and tumbling stones
    tr = place(S(1.8), crack(70, 0.5), 0, 0.8)
    tr = place(tr, rumble(0.9, 65, a=0.02), 0.03, 0.6)
    for k in range(5):
        tr = place(tr, crack(140 + 30 * k, 0.12), 0.12 + k * 0.08, 0.3, RNG.uniform(-0.6, 0.6))
    s["empty_bin"] = finish(tr, -5, **CAVE)
    # nudge: a quick string of bubbles
    tr = S()
    for k in range(5):
        tr = place(tr, bubble(200 + 25 * k, 560 + 40 * k, 0.06), k * 0.065, 0.7, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **CAVE)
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
