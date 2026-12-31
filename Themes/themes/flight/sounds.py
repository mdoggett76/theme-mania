"""Flight's sound scheme: a cabin chime, rushing wind, a jet passing overhead, a swish through cloud and soft airy
bells, all synthesised.

Language: pleasant events are light, airy bell tones and the two-note cabin chime (info, connect, unlock); warnings
are the cabin chime's attention tone; errors are a deep jet rumble with a gust of wind. Notes come from a major scale
in a high, open register, and a wide, bright reverb (open sky) keeps it spacious.

  python themes/flight/sounds.py  -> build/flight/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(51)
SKY = dict(mix=0.28, size=1.5)           # open sky: wide and bright


def airbell(f, dur=0.9, gain=1.0):
    """a light, airy bell: a sine with a soft fifth and octave shimmer and a gentle attack"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.42) + 0.25 * np.sin(2 * np.pi * f * 1.5 * t) * np.exp(-t / 0.3)
         + 0.2 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t / 0.2))
    return x * np.minimum(1, t / 0.006) * gain


def cabin(f1, f2, gap=0.45, gain=1.0):
    """the cabin chime: two soft vibraphone-like tones (bing - bong)"""
    def tine(f, dur=1.1):
        t = t_axis(dur)
        return (np.sin(2 * np.pi * f * t) + 0.12 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.08)) * np.exp(-t / 0.55) \
            * (1 + 0.08 * np.sin(2 * np.pi * 5.5 * t)) * np.minimum(1, t / 0.003)
    a, b = tine(f1), tine(f2)
    x = np.zeros(int(SR * gap) + len(b))
    x[:len(a)] += a
    x[int(SR * gap):int(SR * gap) + len(b)] += b
    return x * gain * 0.7


def rush(dur=1.2, f0=600, f1=2400, gain=1.0):
    """wind rushing past: broadband noise sweeping up and easing away"""
    return noise_sweep(dur, f0, f1, q=0.9, a=dur * 0.3, d=dur, s=0.85, r=dur * 0.5) * gain


def swish(dur=0.35, up=True, gain=1.0):
    """a quick swish through a cloud"""
    return noise_sweep(dur, 1200 if up else 5000, 5000 if up else 1200, q=1.5, a=dur * 0.3, d=dur, s=0.6, r=dur * 0.5) * gain


def jet(dur=2.0, gain=1.0):
    """a jet passing far overhead: a low roar swelling and fading, with a falling whine"""
    t = t_axis(dur)
    roar = noise_sweep(dur, 180, 120, q=0.8, a=dur * 0.4, d=dur, s=0.9, r=dur * 0.5)
    fr = 2200 * (1 - 0.35 * t / dur)
    whine = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2 * 0.12
    return (roar + whine) * gain


def sounds():
    s = {}
    s["default"] = finish(place(S(1.4), airbell(hz("E6"), 0.8), 0, 0.85), -8, **SKY)
    tr = place(S(1.6), airbell(hz("C6")), 0, 0.8, -0.2)
    tr = place(tr, airbell(hz("G6")), 0.13, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **SKY)
    s["notify_system"] = finish(place(S(1.6), cabin(hz("A5"), hz("A5"), 0.01), 0, 0.8), -9, **SKY)   # a single "bing"
    s["exclamation"] = finish(place(S(2.2), cabin(hz("C6"), hz("A5"), 0.45), 0, 0.9), -5, **SKY)    # bing - bong
    tr = place(S(3), jet(2.2), 0, 1.0)
    tr = place(tr, rush(1.0, 400, 1800), 0.2, 0.5, -0.3)
    tr = place(tr, airbell(hz("A4"), 1.2), 0.05, 0.5)
    s["critical"] = finish(tr, -4, **SKY)
    tr = S(1.8)
    for i, nt in enumerate(("C6", "E6", "G6")):
        tr = place(tr, airbell(hz(nt), 0.8), i * 0.09, 0.75, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **SKY)
    tr = place(S(1.2), swish(0.2), 0, 0.5, -0.3)
    tr = place(tr, airbell(hz("B6"), 0.5), 0.12, 0.7, 0.3)
    s["message"] = finish(tr, -6, **SKY)
    tr = place(S(2), swish(0.4), 0, 0.5)
    tr = place(tr, airbell(hz("D6"), 0.8), 0.3, 0.65, -0.15)
    tr = place(tr, airbell(hz("A6"), 0.8), 0.4, 0.55, 0.15)
    s["mail"] = finish(tr, -6, **SKY)
    tr = place(S(3), cabin(hz("E6"), hz("C6"), 0.4), 0, 0.75)
    tr = place(tr, cabin(hz("E6"), hz("C6"), 0.4), 1.2, 0.65)
    s["reminder"] = finish(tr, -5, **SKY)
    tr = place(S(1.6), swish(0.3), 0, 0.45)
    tr = place(tr, airbell(hz("G5"), 0.7), 0.2, 0.6)
    tr = place(tr, airbell(hz("D6"), 0.7), 0.3, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **SKY)
    tr = place(S(1.6), airbell(hz("D6"), 0.7), 0, 0.55, 0.2)
    tr = place(tr, airbell(hz("G5"), 0.7), 0.1, 0.6)
    tr = place(tr, swish(0.3, up=False), 0.2, 0.4)
    s["disconnect"] = finish(tr, -5, **SKY)
    tr = S(1.4)
    for k in range(3):
        tr = place(tr, rush(0.16, 300, 700) * 1.5, k * 0.15, 0.7)
    s["device_fail"] = finish(tr, -5, **SKY)
    tr = place(S(2), airbell(hz("E6"), 0.9), 0, 0.8)
    tr = place(tr, airbell(hz("C6"), 1.0), 0.32, 0.8)
    s["battery_low"] = finish(tr, -5, **SKY)
    tr = S(2)
    for k in range(3):
        tr = place(tr, cabin(hz("C6"), hz("C6"), 0.01), k * 0.3, 0.6)
    s["battery_critical"] = finish(tr, -4, **SKY)
    tr = place(S(2.4), rush(1.2, 300, 900), 0, 0.35)
    tr = place(tr, cabin(hz("A5"), hz("E6"), 0.2), 0.45, 0.65)
    s["uac"] = finish(tr, -5, **SKY)
    tr = S(4.5)
    tr = place(tr, rush(3.0, 300, 2000), 0, 0.4, -0.2)
    tr = place(tr, jet(2.6) * 0.5, 0.3, 0.3, 0.4)
    tr = place(tr, swish(0.5), 1.2, 0.35)
    for i, nt in enumerate(("C5", "E5", "G5", "C6", "E6", "G6")):
        tr = place(tr, airbell(hz(nt), 1.2), 1.6 + i * 0.1, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **SKY)
    tr = place(S(1.5), swish(0.25), 0, 0.45)
    tr = place(tr, airbell(hz("E6"), 0.6), 0.12, 0.7)
    tr = place(tr, airbell(hz("B6"), 0.6), 0.22, 0.65)
    s["unlock"] = finish(tr, -5, **SKY)
    tr = S(4)
    for i, nt in enumerate(("G6", "E6", "C6", "G5")):
        tr = place(tr, airbell(hz(nt), 1.1), i * 0.11, 0.5, (1 - i) * 0.2)
    tr = place(tr, rush(2.6, 1800, 300) * np.linspace(1, 0, int(SR * 2.6)), 0.3, 0.35)
    s["logoff"] = finish(tr, -4, **SKY)
    tr = place(S(1.8), swish(0.6, up=False), 0, 0.7)
    tr = place(tr, rush(0.9, 1500, 400), 0.15, 0.45)
    s["empty_bin"] = finish(tr, -5, **SKY)
    tr = S(1.2)
    for k in range(4):
        tr = place(tr, swish(0.1, up=bool(k % 2)), k * 0.08, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **SKY)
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
