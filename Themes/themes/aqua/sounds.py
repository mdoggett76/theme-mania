"""Aqua's sound scheme: water drops, bubbles, sonar pings and ocean swells, all synthesised.

Language: pleasant events are drops and bubbles that rise (info, connect, unlock), warnings are repeated sonar pings,
errors are low pings that fall with a muffled 'glub'. Pentatonic notes keep everything consonant, and a darker,
roomier reverb puts the sounds under water.

  python themes/aqua/sounds.py  -> build/aqua/sounds/*.wav + preview.html
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis, tone  # noqa: E402

RNG = np.random.default_rng(42)
WET = dict(mix=0.34, size=1.45)          # under water: more, longer, darker reverb


def drop(f0=700, f1=2000, dur=0.16, decay=0.05):
    """a water drop: a sine that glides quickly upwards as the cavity closes, then rings out"""
    t = t_axis(dur)
    f = f1 - (f1 - f0) * np.exp(-t / 0.012)                     # fast upward glide
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.minimum(1, t / 0.002) * np.exp(-t / decay)
    return np.sin(ph) * e


def bubble(f0=500, dur=0.09, rise=1.8):
    """a bubble: a short sine whose pitch rises as it shrinks"""
    t = t_axis(dur)
    f = f0 * (1 + (rise - 1) * t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.minimum(1, t / 0.003) * np.exp(-t / (dur * 0.35))
    return np.sin(ph) * e


def bubbles(track, at, n, f_lo, f_hi, span, gain=0.5, rising=True):
    """a little stream of bubbles, pitch drifting up (or down) through the stream"""
    for k in range(n):
        u = k / max(1, n - 1)
        f = f_lo + (f_hi - f_lo) * (u if rising else 1 - u) + RNG.uniform(-40, 40)
        track = place(track, bubble(f, 0.06 + RNG.uniform(0, 0.05)), at + span * u + RNG.uniform(0, 0.02),
                      gain * (0.6 + 0.4 * RNG.random()), RNG.uniform(-0.6, 0.6))
    return track


def ping(f, dur=1.4, decay=0.45, gain=1.0):
    """sonar ping: a pure tone, soft attack, long decay, faint upper partial"""
    t = t_axis(dur)
    ph = 2 * np.pi * f * t
    e = np.minimum(1, t / 0.008) * np.exp(-t / decay)
    return (np.sin(ph) + 0.12 * np.sin(2.01 * ph) * np.exp(-t / (decay * 0.4))) * e * gain


def echo(track, sig, at, gain, delay=0.32, repeats=3, fall=0.45, pan=0.0):
    """the ping and its fading echoes, alternating sides"""
    for r in range(repeats + 1):
        track = place(track, sig, at + r * delay, gain * fall ** r, pan + (0.35 if r % 2 else -0.35) * (r > 0))
    return track


def swell(dur, f_lo=200, f_hi=900, gain=1.0):
    """an ocean swell: low noise that breathes in and out"""
    n = int(SR * dur)
    x = noise_sweep(dur, f_lo, f_hi, q=1.6, a=dur * 0.45, d=dur, s=0.8, r=dur * 0.45)
    t = np.arange(n) / SR
    return x * (0.6 + 0.4 * np.sin(np.pi * t / dur)) * gain


def glub(f0=180, f1=90, dur=0.3):
    """a muffled low 'glub': falling low tone with a wobble"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur) * (1 + 0.06 * np.sin(2 * np.pi * 14 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * env(len(t), a=0.01, d=0.12, r=0.08)


def whale(f0, f1, dur, gain=1.0):
    """soft low singing glide with slow vibrato"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (np.sin(np.pi / 2 * t / dur) ** 2) * (1 + 0.012 * np.sin(2 * np.pi * 4.5 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.5
    return (np.sin(ph) + 0.25 * np.sin(2 * ph)) * e * gain


def sounds():
    s = {}
    # default: a single drop
    s["default"] = finish(place(S(), drop(800, 1900), 0, 0.9), -8, **WET)
    # information: two drops, rising (pentatonic)
    tr = place(S(), drop(hz("A5") * 0.55, hz("A5")), 0, 0.8, -0.2)
    tr = place(tr, drop(hz("E6") * 0.55, hz("E6")), 0.09, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **WET)
    # system notification: a soft short ping
    s["notify_system"] = finish(place(S(1.4), ping(hz("C#6"), 1.0, 0.25), 0, 0.7), -9, **WET)
    # warning: two sonar pings
    tr = S(2)
    for k in range(2):
        tr = place(tr, ping(hz("F#5"), 0.7, 0.12), k * 0.2, 0.85)
    s["exclamation"] = finish(tr, -5, **WET)
    # critical stop: a low ping that falls, a glub and a burst of bubbles going down
    tr = S(2)
    tr = place(tr, tone(hz("C5"), 0.6, hz("G4"), d=0.25, shimmer=0.15, bright=0.1), 0, 0.8)
    tr = place(tr, glub(160, 70, 0.4), 0.05, 0.9)
    tr = bubbles(tr, 0.12, 6, 700, 300, 0.25, 0.35, rising=False)
    s["critical"] = finish(tr, -4, **WET)
    # notification: three drops up the scale
    tr = S()
    for i, nt in enumerate(("A5", "C#6", "E6")):
        tr = place(tr, drop(hz(nt) * 0.55, hz(nt)), i * 0.075, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **WET)
    # instant message: two quick bubble pops
    tr = place(S(), bubble(700, 0.07, 2.0), 0, 0.9, -0.3)
    tr = place(tr, bubble(950, 0.07, 2.0), 0.09, 0.9, 0.3)
    s["message"] = finish(tr, -7, **WET)
    # new mail: a stream of rising bubbles into a ping
    tr = bubbles(S(2), 0, 8, 400, 1100, 0.35, 0.45)
    tr = place(tr, ping(hz("B5"), 1.0, 0.3), 0.36, 0.6, -0.15)
    tr = place(tr, ping(hz("E6"), 1.0, 0.3), 0.44, 0.5, 0.15)
    s["mail"] = finish(tr, -6, **WET)
    # calendar reminder: a ping with echoes, twice
    tr = S(3)
    tr = echo(tr, ping(hz("D6"), 0.9, 0.22), 0, 0.7, delay=0.28, repeats=2)
    tr = echo(tr, ping(hz("A5"), 0.9, 0.22), 0.9, 0.6, delay=0.28, repeats=2)
    s["reminder"] = finish(tr, -5, **WET)
    # device connect: bubbles rising, landing on two drops
    tr = bubbles(S(2), 0, 7, 350, 900, 0.22, 0.4)
    tr = place(tr, drop(hz("A5") * 0.55, hz("A5")), 0.24, 0.7)
    tr = place(tr, drop(hz("E6") * 0.55, hz("E6")), 0.31, 0.6, 0.2)
    s["connect"] = finish(tr, -5, **WET)
    # device disconnect: the mirror, bubbles going down
    tr = place(S(2), drop(hz("E6") * 0.55, hz("E6")), 0, 0.6, 0.2)
    tr = bubbles(tr, 0.08, 7, 350, 900, 0.22, 0.4, rising=False)
    s["disconnect"] = finish(tr, -5, **WET)
    # device failed: three muffled glubs
    tr = S()
    for k in range(3):
        tr = place(tr, glub(200 - k * 25, 110 - k * 15, 0.14), k * 0.12, 0.85)
    s["device_fail"] = finish(tr, -5, **WET)
    # low battery: two slow pings stepping down
    tr = place(S(2), ping(hz("E5"), 0.9, 0.25), 0, 0.8)
    tr = place(tr, ping(hz("C#5"), 1.0, 0.3), 0.3, 0.8)
    s["battery_low"] = finish(tr, -5, **WET)
    # critical battery: urgent repeated falling pair
    tr = S(2)
    for k in range(2):
        tr = place(tr, ping(hz("C5"), 0.5, 0.12), k * 0.4, 0.85)
        tr = place(tr, ping(hz("A4"), 0.5, 0.12), k * 0.4 + 0.14, 0.85)
    s["battery_critical"] = finish(tr, -4, **WET)
    # user account control: a swell rises, then a ping asks for attention
    tr = place(S(2), swell(0.8, 150, 700), 0, 0.35)
    tr = place(tr, ping(hz("E5"), 1.0, 0.3), 0.45, 0.55, -0.2)
    tr = place(tr, ping(hz("B5"), 1.0, 0.3), 0.5, 0.45, 0.2)
    s["uac"] = finish(tr, -5, **WET)
    # sign in: an ocean swell, a soft whale-like glide rising, bubbles, then a pentatonic chord of drops
    tr = S(3.5)
    tr = place(tr, swell(2.6, 120, 800), 0, 0.5)
    tr = place(tr, whale(140, 280, 1.6), 0.2, 0.32)
    tr = bubbles(tr, 0.9, 10, 350, 1200, 0.6, 0.3)
    for i, nt in enumerate(("A4", "E5", "A5", "C#6", "E6")):
        tr = place(tr, ping(hz(nt), 1.6, 0.6), 1.45 + i * 0.08, 0.32, (i - 2) * 0.2)
    s["logon"] = finish(tr, -4, **WET)
    # unlock: a quick rush of bubbles and two drops
    tr = bubbles(S(2), 0, 6, 400, 1000, 0.18, 0.4)
    tr = place(tr, drop(hz("A5") * 0.55, hz("A5")), 0.2, 0.7)
    tr = place(tr, drop(hz("E6") * 0.55, hz("E6")), 0.26, 0.6)
    s["unlock"] = finish(tr, -5, **WET)
    # sign out: the chord falls and the swell carries it away
    tr = S(3)
    for i, nt in enumerate(("E6", "A5", "E5")):
        tr = place(tr, ping(hz(nt), 1.2, 0.4), i * 0.1, 0.45, (1 - i) * 0.25)
    tr = place(tr, swell(1.8, 700, 120), 0.2, 0.45)
    tr = place(tr, whale(260, 130, 1.2), 0.3, 0.25)
    s["logoff"] = finish(tr, -4, **WET)
    # empty recycle bin: a gurgle of bubbles and a falling swoosh
    tr = place(S(2), noise_sweep(0.6, 3000, 300, q=3, a=0.02, d=0.4, r=0.2) * 0.35, 0, 1)
    tr = bubbles(tr, 0.05, 14, 300, 900, 0.45, 0.4, rising=False)
    s["empty_bin"] = finish(tr, -6, **WET)
    # nudge: a bubbly wobble
    tr = S()
    for k in range(4):
        tr = place(tr, bubble(300 + 60 * (k % 2), 0.08, 1.5), k * 0.075, 0.8, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **WET)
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
