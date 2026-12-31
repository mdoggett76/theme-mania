"""Frontier's sound scheme: a space station's voice: clean computer chirps, comm-radio squelch, servo whirrs and
airlock hisses, all synthesised.

Language: pleasant events are short clean two-tone chirps that rise (info, connect, unlock), warnings are a
klaxon-like pair, errors are a low buzz with a radio squelch. Notes come from a bright major-pentatonic set; a short,
metallic reverb puts it inside a pressurised module.

  python themes/frontier/sounds.py  -> build/frontier/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(11)
HULL = dict(mix=0.2, size=0.45)          # inside a module: short, bright, metallic


def chirp(f, dur=0.07, gain=1.0, glide=1.0):
    """a clean computer chirp: a sine with a touch of 3rd harmonic, crisp edges"""
    t = t_axis(dur)
    fr = f * glide ** (t / dur)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    return (np.sin(ph) + 0.18 * np.sin(3 * ph)) * env(len(t), a=0.002, d=dur, s=0.85, r=0.012) * gain


def blips(track, at, notes, step=0.06, gain=0.8, dur=0.05):
    for i, nt in enumerate(notes):
        track = place(track, chirp(hz(nt), dur), at + i * step, gain, (i - (len(notes) - 1) / 2) * 0.25)
    return track


def squelch(dur=0.12, gain=1.0):
    """comm-radio squelch: a burst of band-passed static with a click at each end"""
    x = noise_sweep(dur, 1200, 2600, q=1.4, a=0.002, d=dur, s=0.9, r=0.01)
    n = len(x)
    x[:60] += np.hanning(120)[:60] * 0.8
    x[-60:] += np.hanning(120)[60:] * 0.8
    return x * gain


def servo(dur=0.4, f0=180, f1=320, gain=1.0):
    """a motor whirr: buzzy tone sliding with a fast flutter"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.5 * np.sign(np.sin(ph)) * 0.4 + 0.3 * np.sin(2 * ph)
    return x * (0.75 + 0.25 * np.sin(2 * np.pi * 55 * t)) * env(len(t), a=0.03, d=dur, s=0.9, r=0.08) * gain * 0.5


def hiss(dur=0.8, gain=1.0, falling=False):
    """an airlock / pressure hiss"""
    a, b = (9000, 2500) if falling else (2500, 9000)
    return noise_sweep(dur, a, b, q=0.7, a=dur * 0.15, d=dur, s=0.8, r=dur * 0.45) * gain


def buzz(f=110, dur=0.3, gain=1.0):
    """an error buzz: a low square-ish tone"""
    t = t_axis(dur)
    ph = 2 * np.pi * f * t
    return np.tanh(3 * np.sin(ph)) * env(len(t), a=0.004, d=dur, s=0.9, r=0.03) * gain * 0.5


def klaxon(f_lo, f_hi, dur=0.32, gain=1.0):
    """a soft two-tone alert sweep"""
    t = t_axis(dur)
    f = f_lo + (f_hi - f_lo) * np.sin(np.pi * t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) + 0.25 * np.sin(2 * ph)) * env(len(t), a=0.02, d=dur, s=0.9, r=0.06) * gain


def sounds():
    s = {}
    s["default"] = finish(place(S(), chirp(hz("E6"), 0.08), 0, 0.9), -8, **HULL)
    s["asterisk"] = finish(blips(S(), 0, ("A5", "E6"), 0.08, 0.8, 0.07), -6, **HULL)
    s["notify_system"] = finish(place(S(), chirp(hz("B5"), 0.12, glide=1.06), 0, 0.8), -9, **HULL)
    tr = S(1.5)
    for k in range(2):
        tr = place(tr, klaxon(hz("F#5"), hz("B5"), 0.26), k * 0.3, 0.75)
    s["exclamation"] = finish(tr, -5, **HULL)
    tr = place(S(1.5), squelch(0.1), 0, 0.6)
    tr = place(tr, buzz(98, 0.35), 0.08, 0.9)
    tr = place(tr, chirp(hz("A4"), 0.25, glide=0.6), 0.1, 0.5)
    s["critical"] = finish(tr, -4, **HULL)
    s["notify"] = finish(blips(S(), 0, ("A5", "C#6", "E6"), 0.07), -6, **HULL)
    tr = place(S(), squelch(0.05), 0, 0.35)
    tr = blips(tr, 0.05, ("E6", "B6"), 0.06, 0.8, 0.04)
    s["message"] = finish(tr, -7, **HULL)
    tr = place(S(1.5), squelch(0.09), 0, 0.45)
    tr = blips(tr, 0.1, ("E5", "A5", "C#6", "E6"), 0.055, 0.7, 0.05)
    s["mail"] = finish(tr, -6, **HULL)
    tr = S(2.2)
    for k in range(2):
        tr = blips(tr, k * 0.8, ("D6", "A5", "D6"), 0.11, 0.75, 0.08)
    s["reminder"] = finish(tr, -5, **HULL)
    tr = place(S(1.5), servo(0.3, 160, 300), 0, 0.5)
    tr = blips(tr, 0.28, ("A5", "E6"), 0.07, 0.7)
    s["connect"] = finish(tr, -5, **HULL)
    tr = blips(S(1.5), 0, ("E6", "A5"), 0.07, 0.7)
    tr = place(tr, servo(0.3, 300, 150), 0.14, 0.5)
    s["disconnect"] = finish(tr, -5, **HULL)
    tr = S()
    for k in range(3):
        tr = place(tr, buzz(120 - k * 10, 0.09), k * 0.12, 0.85)
    s["device_fail"] = finish(tr, -5, **HULL)
    tr = place(S(1.5), chirp(hz("E5"), 0.3, glide=0.97), 0, 0.8)
    tr = place(tr, chirp(hz("C#5"), 0.4, glide=0.95), 0.32, 0.8)
    s["battery_low"] = finish(tr, -5, **HULL)
    tr = S(1.5)
    for k in range(3):
        tr = place(tr, klaxon(hz("C5"), hz("G5"), 0.18), k * 0.25, 0.8)
    s["battery_critical"] = finish(tr, -4, **HULL)
    tr = place(S(2), hiss(0.6, 0.35), 0, 1)
    tr = blips(tr, 0.4, ("E5", "B5"), 0.1, 0.65, 0.1)
    s["uac"] = finish(tr, -5, **HULL)
    # sign in: systems power up: a rising servo, the airlock equalises, the computer comes online with a run of chirps
    tr = S(3.5)
    tr = place(tr, servo(1.2, 90, 260, 1.0), 0, 0.45)
    tr = place(tr, hiss(1.3, 0.5), 0.6, 1)
    tr = place(tr, squelch(0.08), 1.35, 0.4)
    tr = blips(tr, 1.45, ("A4", "C#5", "E5", "A5", "C#6", "E6"), 0.075, 0.55, 0.09)
    tr = place(tr, chirp(hz("A6"), 0.5, glide=1.0) * 0.6, 1.95, 0.4)
    s["logon"] = finish(tr, -4, **HULL)
    tr = place(S(1.5), hiss(0.25, 0.4), 0, 1)
    tr = blips(tr, 0.15, ("A5", "E6"), 0.06, 0.75)
    s["unlock"] = finish(tr, -5, **HULL)
    tr = blips(S(3), 0, ("E6", "C#6", "A5", "E5"), 0.09, 0.55, 0.08)
    tr = place(tr, servo(1.0, 260, 80), 0.35, 0.45)
    tr = place(tr, hiss(1.2, 0.45, falling=True), 0.4, 1)
    s["logoff"] = finish(tr, -4, **HULL)
    tr = place(S(1.5), hiss(0.7, 0.7, falling=True), 0, 1)
    tr = place(tr, squelch(0.06), 0, 0.4)
    s["empty_bin"] = finish(tr, -6, **HULL)
    tr = S()
    for k in range(4):
        tr = place(tr, chirp(hz("A5") * (1.12 if k % 2 else 1), 0.05), k * 0.07, 0.8, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **HULL)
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
