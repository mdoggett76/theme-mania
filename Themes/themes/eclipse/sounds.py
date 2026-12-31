"""Eclipse's sound scheme: singing-bowl tones, slow glowing pads, a deep drone and a hush of wind, all synthesised.

Language: everything is soft-edged and low, the hush that falls at totality. Pleasant events are warm bowl tones
that bloom and beat slowly, sometimes with a faint high glint (the diamond ring) on top (info, connect, unlock);
warnings are two bowls a semitone apart, beating uneasily; errors are a deep drone that sinks in pitch as the light
goes out. Notes come from D with open fifths and a raised fourth (D, E, F#, G#, A, B) in a low-to-middle register,
and a long, dark reverb (a wide, still evening) lets each sound fade into quiet.

  python themes/eclipse/sounds.py  -> build/eclipse/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(43)
HUSH = dict(mix=0.36, size=1.9)          # a wide, still evening: a long, dark tail


def bowl(f, dur=1.1, gain=1.0, beat=1.6):
    """a singing bowl: a soft-struck tone and a close partner that beat slowly, with two quiet upper partials"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) + 0.8 * np.sin(2 * np.pi * (f + beat) * t)) * np.exp(-t / (dur * 0.42))
    x += 0.28 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / (dur * 0.16))
    x += 0.12 * np.sin(2 * np.pi * f * 5.3 * t) * np.exp(-t / (dur * 0.07))
    return x * np.minimum(1, t / 0.012) * gain * 0.6


def pad(f, dur=1.6, gain=1.0):
    """a glowing pad: three slightly detuned voices and a quiet octave below, swelling in and out"""
    t = t_axis(dur)
    x = sum(np.sin(2 * np.pi * f * d * t + ph) for d, ph in ((1.0, 0.0), (1.004, 1.1), (0.996, 2.3)))
    x = x / 3 + 0.4 * np.sin(2 * np.pi * f / 2 * t) + 0.12 * np.sin(2 * np.pi * f * 2 * t)
    return x * env(len(t), a=dur * 0.35, d=dur, s=0.8, r=dur * 0.5) * gain * 0.7


def glint(f=2637, dur=0.5, gain=1.0):
    """the diamond ring: a faint, pure high tone with a shimmer"""
    t = t_axis(dur)
    x = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 1.5 * t) + 0.3 * np.sin(2 * np.pi * f * 2.01 * t)
    return x * (0.75 + 0.25 * np.sin(2 * np.pi * 9 * t)) * np.exp(-t / (dur * 0.3)) * np.minimum(1, t / 0.004) * gain * 0.4


def drone(dur=1.2, f0=82, f1=55, gain=1.0):
    """the light going out: a deep tone with a hollow fifth that sinks in pitch"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.35 * np.sin(3 * ph) + 0.3 * np.sin(1.5 * ph) + 0.15 * np.sin(4 * ph)
    return x * env(len(t), a=dur * 0.1, d=dur, s=0.8, r=dur * 0.5) * gain * 0.45


def knock(f=92, dur=0.3, gain=1.0):
    """a soft, deep knock: a low thud that drops (short alerts)"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (1 - 0.35 * t / dur)) / SR
    body = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.35 * np.sin(3 * ph) + 0.25 * np.sin(4.5 * ph)   # upper partials: heard
    return body * np.exp(-t / (dur * 0.3)) * np.minimum(1, t / 0.004) * gain * 0.6                # on small speakers too


def hush(dur=2.0, f0=420, f1=260, gain=1.0):
    """the breath of wind as the air cools: low, soft noise swelling and easing"""
    return noise_sweep(dur, f0, f1, q=1.6, a=dur * 0.4, d=dur, s=0.85, r=dur * 0.5) * gain


def sounds():
    s = {}
    # default: one soft bowl
    s["default"] = finish(place(S(1.6), bowl(hz("D4"), 0.8), 0, 0.85), -8, **HUSH)
    # information: two bowls rising a fifth
    tr = place(S(1.8), bowl(hz("D4")), 0, 0.8, -0.2)
    tr = place(tr, bowl(hz("A4")), 0.16, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **HUSH)
    # system notification: a single glint over a quiet bowl
    tr = place(S(1.4), bowl(hz("A4"), 0.7), 0, 0.6)
    tr = place(tr, glint(hz("E7"), 0.4), 0.02, 0.5)
    s["notify_system"] = finish(tr, -8, **HUSH)
    # warning: two bowls a semitone apart, beating uneasily
    tr = place(S(2), bowl(hz("G#3"), 1.2, beat=2.4), 0, 0.8, -0.2)
    tr = place(tr, bowl(hz("A3"), 1.2, beat=3.1), 0.18, 0.8, 0.2)
    s["exclamation"] = finish(tr, -5, **HUSH)
    # critical stop: the light goes out - a deep knock and a drone that sinks into the dark
    tr = place(S(2.4), knock(98, 0.35), 0, 0.9)
    tr = place(tr, drone(1.5, 92, 49), 0.06, 0.95)
    tr = place(tr, bowl(hz("G#3"), 1.0, beat=4.0), 0.1, 0.4, 0.3)
    s["critical"] = finish(tr, -6, **HUSH)       # a held drone: lower peak, same loudness as the rest
    # notification: three bowls up the scale
    tr = S(1.9)
    for i, nt in enumerate(("D4", "F#4", "A4")):
        tr = place(tr, bowl(hz(nt), 0.9), i * 0.11, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **HUSH)
    # instant message: two soft bowls close together, left then right
    tr = place(S(1.2), bowl(hz("A4"), 0.5), 0, 0.8, -0.3)
    tr = place(tr, bowl(hz("B4"), 0.55), 0.12, 0.8, 0.3)
    s["message"] = finish(tr, -6, **HUSH)
    # new mail: a pad breathes in and two bowls and a glint land on it
    tr = place(S(2.2), pad(hz("D3"), 1.5), 0, 0.4)
    tr = place(tr, bowl(hz("F#4"), 0.9), 0.3, 0.65, -0.15)
    tr = place(tr, bowl(hz("B4"), 0.9), 0.42, 0.6, 0.15)
    tr = place(tr, glint(hz("F#7"), 0.4), 0.44, 0.3, 0.3)
    s["mail"] = finish(tr, -6, **HUSH)
    # calendar reminder: a bowl pair, twice, over a breath of wind
    tr = place(S(3), hush(2.5), 0, 0.22)
    for k in range(2):
        tr = place(tr, bowl(hz("D4"), 0.8), k * 1.0 + 0.1, 0.7, -0.2)
        tr = place(tr, bowl(hz("A4"), 0.8), k * 1.0 + 0.27, 0.65, 0.2)
    s["reminder"] = finish(tr, -5, **HUSH)
    # device connect: the light returns - a low bowl, a higher one, and the glint
    tr = place(S(1.8), bowl(hz("D4"), 0.7), 0, 0.65)
    tr = place(tr, bowl(hz("A4"), 0.8), 0.13, 0.65, 0.15)
    tr = place(tr, glint(hz("E7"), 0.45), 0.26, 0.45, 0.3)
    s["connect"] = finish(tr, -5, **HUSH)
    # device disconnect: the mirror - the glint first, then two bowls falling
    tr = place(S(1.8), glint(hz("E7"), 0.35), 0, 0.4, 0.3)
    tr = place(tr, bowl(hz("A4"), 0.7), 0.06, 0.65, 0.15)
    tr = place(tr, bowl(hz("D4"), 0.9), 0.2, 0.65)
    s["disconnect"] = finish(tr, -5, **HUSH)
    # device failed: three soft, deep knocks stepping down
    tr = S(1.4)
    for k in range(3):
        tr = place(tr, knock(110 - k * 14, 0.26), k * 0.17, 0.8)
    s["device_fail"] = finish(tr, -5, **HUSH)
    # low battery: two slow bowls stepping down as the light fails
    tr = place(S(2.3), bowl(hz("F#4"), 1.1), 0, 0.8)
    tr = place(tr, bowl(hz("D4"), 1.3), 0.4, 0.8)
    tr = place(tr, drone(0.8, 73, 62), 0.7, 0.3)
    s["battery_low"] = finish(tr, -5, **HUSH)
    # critical battery: urgent pairs - a knock and an uneasy bowl
    tr = S(2)
    for k in range(2):
        tr = place(tr, knock(98, 0.28), k * 0.5, 0.85)
        tr = place(tr, bowl(hz("G#4"), 0.4, beat=5.0), k * 0.5 + 0.2, 0.6)
    s["battery_critical"] = finish(tr, -4, **HUSH)
    # user account control: a pad rises, then two bowls ask for attention
    tr = place(S(2.5), pad(hz("D3"), 1.4), 0, 0.5)
    tr = place(tr, bowl(hz("A4"), 0.8), 0.5, 0.65, -0.2)
    tr = place(tr, bowl(hz("E5"), 0.8), 0.7, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **HUSH)
    # sign in: third contact - out of the hush and the deep pad a glint breaks through, then bowls climb as daylight returns
    tr = S(4.5)
    tr = place(tr, hush(3.2, 260, 480), 0, 0.2)
    tr = place(tr, pad(hz("D3"), 3.2), 0, 0.55)
    tr = place(tr, pad(hz("A3"), 2.6), 0.5, 0.3, 0.2)
    tr = place(tr, glint(hz("E7"), 0.9), 1.3, 0.5, 0.35)
    for i, nt in enumerate(("D4", "F#4", "A4", "B4", "D5", "F#5")):
        tr = place(tr, bowl(hz(nt), 1.3), 1.55 + i * 0.12, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **HUSH)
    # unlock: a bowl and its fifth, with a glint
    tr = place(S(1.6), bowl(hz("F#4"), 0.6), 0, 0.7)
    tr = place(tr, bowl(hz("B4"), 0.6), 0.12, 0.65)
    tr = place(tr, glint(hz("F#7"), 0.35), 0.14, 0.35, 0.2)
    s["unlock"] = finish(tr, -5, **HUSH)
    # sign out: second contact - bowls fall, one last glint, and the pad sinks into the hush
    tr = S(4)
    for i, nt in enumerate(("D5", "B4", "A4", "D4")):
        tr = place(tr, bowl(hz(nt), 1.1), i * 0.13, 0.5, (1 - i) * 0.2)
    tr = place(tr, glint(hz("E7"), 0.5), 0.6, 0.3, -0.3)
    tr = place(tr, pad(hz("D3"), 2.6) * np.linspace(1, 0, int(SR * 2.6)), 0.5, 0.5)
    tr = place(tr, hush(2.4, 420, 220) * np.linspace(1, 0, int(SR * 2.4)), 0.6, 0.22)
    s["logoff"] = finish(tr, -4, **HUSH)
    # empty recycle bin: swallowed by the shadow - a breath of wind falling away over a sinking drone
    tr = place(S(2.2), hush(1.3, 900, 180), 0, 0.5)
    tr = place(tr, drone(1.2, 110, 52), 0.05, 0.8)
    tr = place(tr, knock(70, 0.4), 0.75, 0.5)
    s["empty_bin"] = finish(tr, -5, **HUSH)
    # nudge: a quick flutter between two bowls
    tr = S(1.2)
    for k in range(5):
        tr = place(tr, bowl(hz("A4") * (1.122 if k % 2 else 1), 0.28), k * 0.075, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **HUSH)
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
