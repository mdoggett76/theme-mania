"""Shipwrecked's sound scheme: waves on the sand, a ship's bell, creaking timbers, gulls, dolphin clicks and
whistles and a warm marimba, all synthesised.

Language: pleasant events are warm marimba notes and dolphin whistles (info, connect, unlock); warnings are a ship's
bell; errors are a wave crashing on the wreck with creaking timber. Notes come from a major pentatonic, and a short,
bright, open-air reverb (a beach) keeps it sunny.

  python themes/shipwrecked/sounds.py  -> build/shipwrecked/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(41)
BEACH = dict(mix=0.16, size=0.8)         # open air on a beach: little reverb


def marimba(f, dur=0.7, gain=1.0):
    """a marimba bar: a warm sine with the bar's 4x overtone and a soft mallet thump"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.28) + 0.25 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t / 0.05)
         + 0.1 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t / 0.015))
    thump = np.sin(2 * np.pi * f * 0.5 * t) * np.exp(-t / 0.02) * 0.3
    return (x + thump) * np.minimum(1, t / 0.002) * gain


def shipbell(f=880, dur=1.6, gain=1.0):
    """a ship's bell: a bright, brassy strike with inharmonic partials and a long ring"""
    t = t_axis(dur)
    x = np.zeros(len(t))
    for ratio, amp, tau in ((1.0, 1.0, 0.9), (2.0, 0.45, 0.5), (2.76, 0.35, 0.35), (5.4, 0.18, 0.12), (8.9, 0.08, 0.05)):
        x += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / tau)
    x *= 1 + 0.03 * np.sin(2 * np.pi * 4.5 * t)
    return x * np.minimum(1, t / 0.001) * gain * 0.5


def wave(dur=1.6, gain=1.0, crash=False):
    """a wave washing up the sand (or crashing on the wreck): broadband noise that swells, breaks and fizzes away"""
    x = noise_sweep(dur, 500 if crash else 900, 4000, q=0.6, a=dur * (0.15 if crash else 0.35), d=dur, s=0.7,
                    r=dur * 0.55)
    if crash:
        t = np.arange(len(x)) / SR
        x = x + np.sin(2 * np.pi * 60 * t) * np.exp(-np.maximum(0, t - dur * 0.15) / 0.15) * (t > dur * 0.15) * 0.6
    return x * gain


def gull(dur=0.35, f=1300, gain=1.0):
    """a seagull's cry: a nasal, harmonic-rich tone gliding up then down"""
    t = t_axis(dur)
    fr = f * (1 + 0.35 * np.sin(np.pi * t / dur) ** 0.6 - 0.25 * t / dur)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    x = np.sin(ph) + 0.6 * np.sin(2 * ph) + 0.4 * np.sin(3 * ph) + 0.2 * np.sin(5 * ph)
    return x * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.7 * gain * 0.4


def dolphin(dur=0.3, f0=6000, f1=11000, gain=1.0):
    """a dolphin whistle: a pure, fast upward sweep with a little wobble"""
    t = t_axis(dur)
    fr = f0 * (f1 / f0) ** (t / dur) * (1 + 0.03 * np.sin(2 * np.pi * 30 * t))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    return np.sin(ph) * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.5 * gain * 0.6


def clicks(n=8, rate=40, gain=1.0):
    """a dolphin's echolocation clicks: a fast train of tiny sharp ticks"""
    dur = n / rate + 0.02
    x = np.zeros(int(SR * dur))
    for k in range(n):
        i = int(SR * k / rate)
        ln = 120
        x[i:i + ln] += RNG.standard_normal(ln) * np.exp(-np.arange(ln) / 18)
    return x * gain * 0.6


def timber(dur=0.6, f=95, gain=1.0):
    """old ship's timbers creaking: a slow, rough, groaning stick-slip tone"""
    t = t_axis(dur)
    fr = f * (1 + 0.2 * np.sin(2 * np.pi * 0.8 * t) + 0.05 * RNG.standard_normal(len(t)).cumsum() / np.sqrt(len(t)))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    saw = 2 * ((ph / (2 * np.pi)) % 1) - 1
    grit = (0.5 + 0.5 * np.sin(2 * np.pi * 20 * t)) ** 4
    return saw * (0.4 + 0.6 * grit) * env(len(t), a=dur * 0.25, d=dur, s=0.8, r=dur * 0.3) * gain * 0.5


def sounds():
    s = {}
    # default: one marimba note
    s["default"] = finish(place(S(1.2), marimba(hz("E5"), 0.6), 0, 0.9), -8, **BEACH)
    # information: two marimba notes rising
    tr = place(S(1.2), marimba(hz("C5")), 0, 0.8, -0.2)
    tr = place(tr, marimba(hz("G5")), 0.12, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **BEACH)
    # system notification: a single light strike of the ship's bell
    s["notify_system"] = finish(place(S(1.8), shipbell(1180, 1.5), 0, 0.6), -9, **BEACH)
    # warning: the ship's bell rung twice (ding-ding)
    tr = place(S(2.2), shipbell(880, 1.6), 0, 0.8)
    tr = place(tr, shipbell(880, 1.6), 0.28, 0.75)
    s["exclamation"] = finish(tr, -5, **BEACH)
    # critical stop: a wave crashes on the wreck and the timbers groan
    tr = place(S(2.4), wave(1.8, crash=True), 0, 0.95)
    tr = place(tr, timber(0.8, 85), 0.35, 0.6, -0.3)
    s["critical"] = finish(tr, -4, **BEACH)
    # notification: three marimba notes up the scale
    tr = S(1.5)
    for i, nt in enumerate(("C5", "E5", "G5")):
        tr = place(tr, marimba(hz(nt), 0.6), i * 0.08, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **BEACH)
    # instant message: a quick dolphin chirp pair
    tr = place(S(1.0), dolphin(0.12, 6500, 10000), 0, 0.7, -0.3)
    tr = place(tr, dolphin(0.12, 7500, 11500), 0.14, 0.7, 0.3)
    s["message"] = finish(tr, -6, **BEACH)
    # new mail: dolphin clicks landing on two marimba notes
    tr = place(S(1.8), clicks(8), 0, 0.5)
    tr = place(tr, marimba(hz("D5"), 0.6), 0.25, 0.65, -0.15)
    tr = place(tr, marimba(hz("A5"), 0.6), 0.34, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **BEACH)
    # calendar reminder: a gull calls twice over a wave on the sand
    tr = place(S(2.6), wave(2.2), 0, 0.35)
    tr = place(tr, gull(0.35), 0.2, 0.6, -0.3)
    tr = place(tr, gull(0.3, 1450), 0.75, 0.55, 0.3)
    s["reminder"] = finish(tr, -5, **BEACH)
    # device connect: a dolphin whistle rising into two marimba notes
    tr = place(S(1.5), dolphin(0.25), 0, 0.5)
    tr = place(tr, marimba(hz("C5"), 0.6), 0.2, 0.6)
    tr = place(tr, marimba(hz("G5"), 0.6), 0.28, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **BEACH)
    # device disconnect: the mirror, falling notes and a falling whistle
    tr = place(S(1.5), marimba(hz("G5"), 0.6), 0, 0.55, 0.2)
    tr = place(tr, marimba(hz("C5"), 0.6), 0.08, 0.6)
    tr = place(tr, dolphin(0.25, 10000, 5500), 0.18, 0.4)
    s["disconnect"] = finish(tr, -5, **BEACH)
    # device failed: three dull timber knocks
    tr = S(1.2)
    for k in range(3):
        tr = place(tr, timber(0.15, 110 - k * 12), k * 0.14, 0.8)
    s["device_fail"] = finish(tr, -5, **BEACH)
    # low battery: two slow marimba notes stepping down
    tr = place(S(1.8), marimba(hz("E5"), 0.8), 0, 0.8)
    tr = place(tr, marimba(hz("C5"), 0.9), 0.3, 0.8)
    s["battery_low"] = finish(tr, -5, **BEACH)
    # critical battery: the bell rung urgently
    tr = S(2)
    for k in range(4):
        tr = place(tr, shipbell(880, 0.6), k * 0.16, 0.65)
    s["battery_critical"] = finish(tr, -4, **BEACH)
    # user account control: a wave draws back, then two notes ask for attention
    tr = place(S(2.2), wave(1.2), 0, 0.4)
    tr = place(tr, marimba(hz("C5"), 0.7), 0.5, 0.6, -0.2)
    tr = place(tr, marimba(hz("G5"), 0.7), 0.66, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **BEACH)
    # sign in: morning on the island: waves, gulls, a dolphin whistle, then a rising marimba run
    tr = S(4)
    tr = place(tr, wave(2.2), 0, 0.4, -0.2)
    tr = place(tr, wave(2.0), 1.4, 0.3, 0.2)
    tr = place(tr, gull(0.35), 0.4, 0.4, -0.5)
    tr = place(tr, gull(0.3, 1500), 0.8, 0.3, 0.5)
    tr = place(tr, dolphin(0.3), 1.1, 0.3)
    for i, nt in enumerate(("C4", "E4", "G4", "C5", "E5", "G5")):
        tr = place(tr, marimba(hz(nt), 0.9), 1.5 + i * 0.09, 0.5, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **BEACH)
    # unlock: a few clicks and two rising notes
    tr = place(S(1.3), clicks(5, 50), 0, 0.4)
    tr = place(tr, marimba(hz("E5"), 0.5), 0.1, 0.7)
    tr = place(tr, marimba(hz("B5"), 0.5), 0.19, 0.65)
    s["unlock"] = finish(tr, -5, **BEACH)
    # sign out: a falling marimba run, a last gull, the waves settle
    tr = S(3.5)
    for i, nt in enumerate(("G5", "E5", "C5", "G4")):
        tr = place(tr, marimba(hz(nt), 0.9), i * 0.1, 0.5, (1 - i) * 0.2)
    tr = place(tr, gull(0.4, 1200), 0.6, 0.3, 0.4)
    tr = place(tr, wave(2.6) * np.linspace(1, 0, int(SR * 2.6)), 0.5, 0.4)
    s["logoff"] = finish(tr, -4, **BEACH)
    # empty recycle bin: overboard: a splash and the wave washing it away
    tr = place(S(2.2), wave(0.5, crash=True), 0, 0.7)
    tr = place(tr, wave(1.6), 0.3, 0.5)
    s["empty_bin"] = finish(tr, -5, **BEACH)
    # nudge: a chattering of dolphin clicks and chirps
    tr = place(S(1.0), clicks(10, 60), 0, 0.6)
    tr = place(tr, dolphin(0.1, 8000, 12000), 0.12, 0.5, 0.3)
    s["nudge"] = finish(tr, -6, **BEACH)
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
