"""Nightmare's sound scheme: an owl's hoot, bat flutters, creaking branches, wind in bare trees, a distant tolling
bell and a music box, all synthesised.

Language: pleasant events are a slightly out-of-tune music box in a minor key (info, connect, unlock); warnings are an
owl's hoot; errors are a deep tolling bell with a creak of wood. A long, dark reverb (a misty forest at night) keeps it
eerie.

  python themes/nightmare/sounds.py  -> build/nightmare/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(31)
MIST = dict(mix=0.34, size=1.8)          # a misty forest: a long, soft, dark tail


def musicbox(f, dur=1.0, gain=1.0, detune=0.006):
    """a music-box tine: a bright sine with a high partial, a hard attack and a long ring, slightly out of tune"""
    t = t_axis(dur)
    f = f * (1 + detune * RNG.uniform(-1, 1))
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.5) + 0.3 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t / 0.12)
         + 0.12 * np.sin(2 * np.pi * f * 6.9 * t) * np.exp(-t / 0.04))
    return x * (1 + 0.04 * np.sin(2 * np.pi * 5 * t)) * np.minimum(1, t / 0.0015) * gain


def hoot(f=380, dur=0.5, gain=1.0):
    """an owl's hoot: a soft, breathy tone that swells and falls a little in pitch"""
    t = t_axis(dur)
    fr = f * (1 + 0.06 * np.sin(np.pi * t / dur) - 0.05 * t / dur)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    breath = noise_sweep(dur, f * 2, f * 1.8, q=3, a=dur * 0.3, d=dur, s=0.8, r=dur * 0.3) * 0.18
    return (np.sin(ph) + 0.15 * np.sin(2 * ph) + breath) * e * gain


def flutter(dur=0.4, rate=18, gain=1.0):
    """bat wings: quick soft noise beats, with a few tiny high chirps"""
    t = t_axis(dur)
    x = noise_sweep(dur, 1200, 1800, q=1.2, a=0.02, d=dur, s=0.8, r=dur * 0.4)
    x = x * (0.5 + 0.5 * np.sin(2 * np.pi * rate * t)) ** 4
    for _ in range(3):
        i = int(RNG.integers(0, max(1, len(t) - 1200)))
        tt = np.arange(1200) / SR
        x[i:i + 1200] += 0.25 * np.sin(2 * np.pi * (9000 - 30000 * tt) * tt) * np.exp(-tt / 0.006)
    return x * gain


def creak(dur=0.7, f=110, gain=1.0):
    """an old branch creaking: a rough, wavering stick-slip tone"""
    t = t_axis(dur)
    fr = f * (1 + 0.3 * np.sin(2 * np.pi * 0.9 * t) + 0.05 * RNG.standard_normal(len(t)).cumsum() / np.sqrt(len(t)))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    saw = 2 * ((ph / (2 * np.pi)) % 1) - 1
    grit = (0.5 + 0.5 * np.sin(2 * np.pi * 26 * t)) ** 4
    return saw * (0.4 + 0.6 * grit) * env(len(t), a=dur * 0.2, d=dur, s=0.8, r=dur * 0.35) * gain * 0.5


def bell(f=110, dur=2.5, gain=1.0):
    """a distant tolling church bell: inharmonic partials (hum, prime, minor third, fifth, nominal), slow decay"""
    t = t_axis(dur)
    x = np.zeros(len(t))
    for ratio, amp, tau in ((0.5, 0.5, 1.6), (1.0, 1.0, 1.1), (1.19, 0.5, 0.8), (1.5, 0.35, 0.6), (2.0, 0.4, 0.5),
                            (2.66, 0.2, 0.3)):
        x += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / tau)
    return x * np.minimum(1, t / 0.003) * gain * 0.5


def wind(dur=1.5, f0=300, f1=600, gain=1.0):
    """wind moaning through bare trees: narrow band-passed noise that rises and falls"""
    return noise_sweep(dur, f0, f1, q=5, a=dur * 0.35, d=dur, s=0.85, r=dur * 0.45) * gain


def drone(f=55, dur=2.0, gain=1.0):
    """a low, eerie drone: two slightly detuned sines beating slowly"""
    t = t_axis(dur)
    return (np.sin(2 * np.pi * f * t) + np.sin(2 * np.pi * f * 1.012 * t)) * env(len(t), a=dur * 0.3, d=dur, s=0.9,
                                                                                  r=dur * 0.4) * gain * 0.5


def sounds():
    s = {}
    # default: one music-box note
    s["default"] = finish(place(S(1.6), musicbox(hz("E6"), 0.9), 0, 0.85), -8, **MIST)
    # information: two music-box notes, a minor third up
    tr = place(S(1.6), musicbox(hz("A5")), 0, 0.8, -0.2)
    tr = place(tr, musicbox(hz("C6")), 0.16, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **MIST)
    # system notification: a single soft hoot
    s["notify_system"] = finish(place(S(1.5), hoot(400, 0.4), 0, 0.85), -8, **MIST)
    # warning: an owl's two-part hoot (hoo... hoo-hoo)
    tr = place(S(2), hoot(380, 0.45), 0, 0.85)
    tr = place(tr, hoot(360, 0.22), 0.6, 0.75, 0.1)
    tr = place(tr, hoot(340, 0.3), 0.85, 0.75, 0.1)
    s["exclamation"] = finish(tr, -5, **MIST)
    # critical stop: a deep tolling bell, a creak and a flutter of bats
    tr = place(S(3), bell(98, 2.6), 0, 1.0)
    tr = place(tr, creak(0.7, 90), 0.2, 0.5, -0.4)
    tr = place(tr, flutter(0.5), 0.35, 0.35, 0.4)
    s["critical"] = finish(tr, -4, **MIST)
    # notification: three music-box notes up a minor triad
    tr = S(2)
    for i, nt in enumerate(("A5", "C6", "E6")):
        tr = place(tr, musicbox(hz(nt), 0.9), i * 0.11, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **MIST)
    # instant message: a quick bat flutter and a tiny tine
    tr = place(S(1.2), flutter(0.25), 0, 0.6, -0.3)
    tr = place(tr, musicbox(hz("B6"), 0.5), 0.12, 0.7, 0.3)
    s["message"] = finish(tr, -6, **MIST)
    # new mail: a flutter of wings landing on two music-box notes
    tr = place(S(2), flutter(0.4), 0, 0.5)
    tr = place(tr, musicbox(hz("D6"), 0.8), 0.3, 0.65, -0.15)
    tr = place(tr, musicbox(hz("A6"), 0.8), 0.42, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **MIST)
    # calendar reminder: a distant bell twice over moaning wind
    tr = place(S(3.5), wind(3.0), 0, 0.25)
    tr = place(tr, bell(196, 1.6), 0.2, 0.55, -0.2)
    tr = place(tr, bell(196, 1.6), 1.3, 0.5, 0.2)
    s["reminder"] = finish(tr, -5, **MIST)
    # device connect: a branch creaks, then two rising tines
    tr = place(S(1.8), creak(0.35, 140), 0, 0.4)
    tr = place(tr, musicbox(hz("E5"), 0.7), 0.25, 0.6)
    tr = place(tr, musicbox(hz("B5"), 0.7), 0.37, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **MIST)
    # device disconnect: the mirror, two falling tines and the creak
    tr = place(S(1.8), musicbox(hz("B5"), 0.7), 0, 0.55, 0.2)
    tr = place(tr, musicbox(hz("E5"), 0.7), 0.12, 0.6)
    tr = place(tr, creak(0.35, 120), 0.3, 0.35)
    s["disconnect"] = finish(tr, -5, **MIST)
    # device failed: three short creaks
    tr = S(1.4)
    for k in range(3):
        tr = place(tr, creak(0.18, 130 - k * 15), k * 0.16, 0.75)
    s["device_fail"] = finish(tr, -5, **MIST)
    # low battery: two slow music-box notes stepping down, slowing like a box running down
    tr = place(S(2.2), musicbox(hz("C6"), 1.0, detune=0.015), 0, 0.8)
    tr = place(tr, musicbox(hz("A5"), 1.1, detune=0.025), 0.45, 0.8)
    s["battery_low"] = finish(tr, -5, **MIST)
    # critical battery: urgent hoots
    tr = S(1.8)
    for k in range(3):
        tr = place(tr, hoot(420, 0.18), k * 0.3, 0.8)
    s["battery_critical"] = finish(tr, -4, **MIST)
    # user account control: a low drone swells, then two tines ask for attention
    tr = place(S(2.4), drone(55, 1.4), 0, 0.5)
    tr = place(tr, musicbox(hz("A5"), 0.8), 0.5, 0.6, -0.2)
    tr = place(tr, musicbox(hz("E6"), 0.8), 0.68, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **MIST)
    # sign in: night falls on the forest: wind and drone, a distant hoot, bats, then a music-box run
    tr = S(4.5)
    tr = place(tr, wind(3.5, 250, 550), 0, 0.3, -0.2)
    tr = place(tr, drone(55, 3.5), 0, 0.35)
    tr = place(tr, hoot(360, 0.45), 0.5, 0.35, -0.5)
    tr = place(tr, flutter(0.5), 1.1, 0.3, 0.5)
    for i, nt in enumerate(("A4", "C5", "E5", "A5", "C6", "E6")):
        tr = place(tr, musicbox(hz(nt), 1.3), 1.7 + i * 0.12, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **MIST)
    # unlock: a flutter and two rising tines
    tr = place(S(1.6), flutter(0.2), 0, 0.4)
    tr = place(tr, musicbox(hz("C6"), 0.6), 0.1, 0.7)
    tr = place(tr, musicbox(hz("G6"), 0.6), 0.22, 0.65)
    s["unlock"] = finish(tr, -5, **MIST)
    # sign out: the music box runs down, a last hoot, the wind fades
    tr = S(4)
    for i, nt in enumerate(("E6", "C6", "A5", "E5")):
        tr = place(tr, musicbox(hz(nt), 1.2, detune=0.01 + 0.008 * i), i * (0.14 + 0.04 * i), 0.5, (1 - i) * 0.2)
    tr = place(tr, hoot(340, 0.5), 1.1, 0.35)
    tr = place(tr, wind(2.5, 550, 250) * np.linspace(1, 0, int(SR * 2.5)), 0.3, 0.3)
    s["logoff"] = finish(tr, -4, **MIST)
    # empty recycle bin: a gust shakes the branches: wind, creaks and a burst of bats
    tr = place(S(2), wind(1.0, 400, 800), 0, 0.5)
    tr = place(tr, creak(0.4, 100), 0.1, 0.45, -0.3)
    tr = place(tr, flutter(0.6, 22), 0.3, 0.55, 0.4)
    s["empty_bin"] = finish(tr, -5, **MIST)
    # nudge: a quick flutter of tines
    tr = S(1.2)
    for k in range(5):
        tr = place(tr, musicbox(hz("A6") * (1.06 if k % 2 else 1), 0.3), k * 0.06, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **MIST)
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
