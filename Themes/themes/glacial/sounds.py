"""Glacial's sound scheme: ice clinks, cracks and creaks, water drips, splashes and polar wind, all synthesised.

Language: pleasant events are bright, glassy ice-clink chimes and falling water drops (info, connect, unlock);
warnings are a slow ice creak; errors are a sharp ice crack and a splash. Notes come from a major pentatonic in a high
register, and a long, bright reverb (open ice and still water) keeps it cold and spacious.

  python themes/glacial/sounds.py  -> build/glacial/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(23)
ICE = dict(mix=0.32, size=1.7)           # wide open ice and still water: a long, bright tail


def clink(f, dur=0.8, gain=1.0):
    """struck ice / glass: a bright sine with stretched (inharmonic) partials and a glassy tick"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.35) + 0.4 * np.sin(2 * np.pi * f * 2.71 * t) * np.exp(-t / 0.16)
         + 0.22 * np.sin(2 * np.pi * f * 5.18 * t) * np.exp(-t / 0.06) + 0.1 * np.sin(2 * np.pi * f * 8.9 * t) * np.exp(-t / 0.025))
    tick = RNG.standard_normal(len(t)) * np.exp(-t / 0.0015) * 0.2
    return (x + tick) * np.minimum(1, t / 0.001) * gain


def drip(f0=1400, f1=2600, dur=0.09, gain=1.0):
    """a water drop: a short sine sweeping upward (the classic 'plip')"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur) ** 1.6
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t / (dur * 0.45)) * np.minimum(1, t / 0.002) * gain


def crack(dur=0.45, f=2200, gain=1.0):
    """ice cracking: a sharp snap followed by a ringing 'ping' that drops in pitch (sound running through ice)"""
    t = t_axis(dur)
    snap = RNG.standard_normal(len(t)) * np.exp(-t / 0.006)
    fr = f * (1 - 0.55 * np.minimum(1, t / dur)) ** 1.5
    ping = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / 0.12)
    return (0.7 * snap + 0.6 * ping) * gain


def creak(dur=0.7, f=140, gain=1.0):
    """ice creaking under strain: a low, rough stick-slip tone wavering in pitch"""
    t = t_axis(dur)
    fr = f * (1 + 0.25 * np.sin(2 * np.pi * 1.3 * t) + 0.06 * RNG.standard_normal(len(t)).cumsum() / np.sqrt(len(t)))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    saw = 2 * ((ph / (2 * np.pi)) % 1) - 1
    grit = (0.5 + 0.5 * np.sin(2 * np.pi * 34 * t)) ** 4
    return saw * (0.4 + 0.6 * grit) * env(len(t), a=dur * 0.2, d=dur, s=0.8, r=dur * 0.35) * gain * 0.6


def splash(dur=0.7, gain=1.0):
    """ice falling into water: a low thump and a broad burst of spray noise"""
    t = t_axis(dur)
    thump = np.sin(2 * np.pi * 70 * t * (1 - 0.4 * t / dur)) * np.exp(-t / 0.08)
    spray = noise_sweep(dur, 900, 3500, q=0.7, a=0.005, d=dur * 0.6, s=0.3, r=dur * 0.4)
    return (0.8 * thump + 0.7 * spray) * gain


def wind(dur=1.5, f0=500, f1=900, gain=1.0):
    """polar wind: soft band-passed noise swelling and easing"""
    return noise_sweep(dur, f0, f1, q=2.5, a=dur * 0.35, d=dur, s=0.85, r=dur * 0.45) * gain


def sounds():
    s = {}
    # default: one ice clink
    s["default"] = finish(place(S(1.5), clink(hz("E6"), 0.6), 0, 0.85), -8, **ICE)
    # information: two clinks rising
    tr = place(S(1.5), clink(hz("B5")), 0, 0.8, -0.2)
    tr = place(tr, clink(hz("E6")), 0.12, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **ICE)
    # system notification: a single water drop
    s["notify_system"] = finish(place(S(1.2), drip(), 0, 0.85), -8, **ICE)
    # warning: the ice creaks, then a small ping
    tr = place(S(1.6), creak(0.8, 130), 0, 0.85)
    tr = place(tr, clink(hz("F#5"), 0.5), 0.6, 0.4)
    s["exclamation"] = finish(tr, -5, **ICE)
    # critical stop: a crack runs through the ice and a chunk falls into the water
    tr = place(S(2), crack(0.5, 2400), 0, 0.9)
    tr = place(tr, crack(0.4, 1500), 0.12, 0.6, 0.3)
    tr = place(tr, splash(0.8), 0.32, 0.85, -0.2)
    s["critical"] = finish(tr, -4, **ICE)
    # notification: three clinks up the scale
    tr = S(1.6)
    for i, nt in enumerate(("E6", "G#6", "B6")):
        tr = place(tr, clink(hz(nt), 0.7), i * 0.08, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **ICE)
    # instant message: two quick drops
    tr = place(S(), drip(1500, 2800, 0.07), 0, 0.85, -0.3)
    tr = place(tr, drip(1900, 3300, 0.07), 0.09, 0.85, 0.3)
    s["message"] = finish(tr, -6, **ICE)
    # new mail: a little run of drops landing on two clinks
    tr = S(2)
    for k in range(4):
        tr = place(tr, drip(1300 + 180 * k, 2400 + 250 * k, 0.07), k * 0.07, 0.5, RNG.uniform(-0.4, 0.4))
    tr = place(tr, clink(hz("C#6"), 0.7), 0.3, 0.6, -0.15)
    tr = place(tr, clink(hz("G#6"), 0.7), 0.38, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **ICE)
    # calendar reminder: a clink pair, twice, over a breath of wind
    tr = place(S(2.6), wind(2.2), 0, 0.2)
    for k in range(2):
        tr = place(tr, clink(hz("B5"), 0.6), k * 0.9 + 0.1, 0.7, -0.2)
        tr = place(tr, clink(hz("E6"), 0.6), k * 0.9 + 0.24, 0.65, 0.2)
    s["reminder"] = finish(tr, -5, **ICE)
    # device connect: a drop, then two rising clinks
    tr = place(S(1.5), drip(1200, 2400), 0, 0.6)
    tr = place(tr, clink(hz("E6"), 0.6), 0.1, 0.6)
    tr = place(tr, clink(hz("B6"), 0.6), 0.18, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **ICE)
    # device disconnect: the mirror, two falling clinks and a drop
    tr = place(S(1.5), clink(hz("B6"), 0.6), 0, 0.55, 0.2)
    tr = place(tr, clink(hz("E6"), 0.6), 0.08, 0.6)
    tr = place(tr, drip(2400, 1300, 0.1), 0.2, 0.5)
    s["disconnect"] = finish(tr, -5, **ICE)
    # device failed: three short cracks
    tr = S(1.2)
    for k in range(3):
        tr = place(tr, crack(0.16, 2000 - k * 300), k * 0.13, 0.7)
    s["device_fail"] = finish(tr, -5, **ICE)
    # low battery: two slow clinks stepping down, a last drip
    tr = place(S(2), clink(hz("G#5"), 0.9), 0, 0.8)
    tr = place(tr, clink(hz("E5"), 1.0), 0.32, 0.8)
    tr = place(tr, drip(1600, 1100, 0.12), 0.9, 0.4)
    s["battery_low"] = finish(tr, -5, **ICE)
    # critical battery: urgent creak-and-crack pairs
    tr = S(1.8)
    for k in range(2):
        tr = place(tr, creak(0.3, 160), k * 0.45, 0.7)
        tr = place(tr, crack(0.15, 2200), k * 0.45 + 0.22, 0.6)
    s["battery_critical"] = finish(tr, -4, **ICE)
    # user account control: wind rises, then two clinks ask for attention
    tr = place(S(2.2), wind(1.2, 400, 900), 0, 0.35)
    tr = place(tr, clink(hz("E6"), 0.7), 0.45, 0.6, -0.2)
    tr = place(tr, clink(hz("B6"), 0.7), 0.62, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **ICE)
    # sign in: wind over the ice, a distant crack, drops, then a rising run of clinks
    tr = S(4)
    tr = place(tr, wind(3.2, 350, 800), 0, 0.35)
    tr = place(tr, crack(0.6, 1600), 0.4, 0.25, -0.5)
    for k in range(4):
        tr = place(tr, drip(1300 + 200 * k, 2500 + 300 * k, 0.08), 0.8 + k * 0.14, 0.35, RNG.uniform(-0.5, 0.5))
    for i, nt in enumerate(("E5", "G#5", "B5", "E6", "G#6", "B6")):
        tr = place(tr, clink(hz(nt), 1.1), 1.5 + i * 0.09, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **ICE)
    # unlock: a drop and two rising clinks
    tr = place(S(1.5), drip(), 0, 0.55)
    tr = place(tr, clink(hz("G#6"), 0.5), 0.1, 0.7)
    tr = place(tr, clink(hz("C#7"), 0.5), 0.19, 0.65)
    s["unlock"] = finish(tr, -5, **ICE)
    # sign out: falling clinks, the wind fades, a final drop
    tr = S(3.5)
    for i, nt in enumerate(("B6", "G#6", "E6", "B5")):
        tr = place(tr, clink(hz(nt), 1.0), i * 0.1, 0.5, (1 - i) * 0.2)
    tr = place(tr, wind(2.2, 700, 350) * np.linspace(1, 0, int(SR * 2.2)), 0.3, 0.35)
    tr = place(tr, drip(1500, 900, 0.14), 1.6, 0.35)
    s["logoff"] = finish(tr, -4, **ICE)
    # empty recycle bin: a chunk of ice calves into the water
    tr = place(S(2), crack(0.4, 2000), 0, 0.7)
    tr = place(tr, splash(0.9), 0.18, 0.9)
    for k in range(4):
        tr = place(tr, drip(1100 + 300 * k, 2000 + 400 * k, 0.06), 0.45 + k * 0.09, 0.3, RNG.uniform(-0.6, 0.6))
    s["empty_bin"] = finish(tr, -5, **ICE)
    # nudge: a quick tinkle of ice
    tr = S()
    for k in range(5):
        tr = place(tr, clink(hz("B6") * (1.06 if k % 2 else 1), 0.25), k * 0.06, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **ICE)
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
