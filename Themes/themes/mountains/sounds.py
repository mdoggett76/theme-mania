"""Mountains' sound scheme: small clear bells, an alphorn, thin high wind, ice-axe taps and falling rock, all synthesised.

Language: pleasant events are small, clear alpine bells in bright leaps, the yodel's sixths and octaves (info,
connect, unlock); the long sounds add an alphorn call across the valley and thin summit wind; warnings are a low
horn note with a rattle of loose stones; errors are rock breaking away and falling. Notes come from G major
pentatonic in a high register, and a clean reverb with a clear echo off the far wall keeps it crisp and airy.

  python themes/mountains/sounds.py  -> build/mountains/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(59)
ALP = dict(mix=0.24, size=1.4)           # thin clear air: a clean tail (the valley's echo is added per sound)


def bell(f, dur=0.8, gain=1.0):
    """a small clear bell: a crisp strike with bell partials (hum, prime, tierce, quint, nominal) that ring off fast"""
    t = t_axis(dur)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.3) + 0.5 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t / 0.2)
         + 0.3 * np.sin(2 * np.pi * f * 2.4 * t) * np.exp(-t / 0.11) + 0.22 * np.sin(2 * np.pi * f * 3.0 * t) * np.exp(-t / 0.08)
         + 0.16 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t / 0.05) + 0.25 * np.sin(2 * np.pi * f * 0.5 * t) * np.exp(-t / 0.4))
    strike = RNG.standard_normal(len(t)) * np.exp(-t / 0.002) * 0.25
    return (x + strike) * np.minimum(1, t / 0.001) * gain * 0.7


def horn(f, dur=1.0, gain=1.0):
    """an alphorn: a mellow, breathy tone that swells in, its harmonics opening as it gets louder"""
    t = t_axis(dur)
    e = env(len(t), a=dur * 0.22, d=dur * 1.5, s=0.75, r=dur * 0.4)
    vib = 1 + 0.004 * np.sin(2 * np.pi * 4.6 * t) * np.minimum(1, t / (dur * 0.5))
    ph = 2 * np.pi * np.cumsum(f * vib) / SR
    x = sum(np.sin(n * ph) * e ** (0.6 * (n - 1)) / n ** 1.3 for n in range(1, 8))
    breath = RNG.standard_normal(len(t)) * 0.03
    return (x + breath) * e * gain * 0.6


def tap(f=2400, dur=0.06, gain=1.0):
    """an ice axe or a karabiner on rock: a short, hard, bright tick"""
    t = t_axis(dur)
    x = np.sin(2 * np.pi * f * t) * np.exp(-t / 0.006) + 0.6 * np.sin(2 * np.pi * f * 1.83 * t) * np.exp(-t / 0.004)
    return (x + RNG.standard_normal(len(t)) * np.exp(-t / 0.0015) * 0.5) * gain * 0.7


def stone(f=160, dur=0.16, gain=1.0):
    """one falling stone landing: a dull knock with a short clatter"""
    t = t_axis(dur)
    ph = 2 * np.pi * np.cumsum(f * (1 - 0.3 * t / dur)) / SR
    knock = np.sin(ph) * np.exp(-t / (dur * 0.22))
    clatter = RNG.standard_normal(len(t)) * np.exp(-t / (dur * 0.12)) * 0.5
    k = int(SR * 0.0006)
    clatter = np.convolve(clatter, np.ones(k) / k, mode="same")
    return (knock + clatter) * gain


def rockfall(dur=1.2, n=12, gain=1.0, f0=260, f1=90):
    """rock breaking away and tumbling down a face: stones landing faster, then slower, lower and quieter"""
    x = np.zeros(int(SR * (dur + 0.3)))
    at = np.sort(RNG.uniform(0, 1, n) ** 1.4) * dur
    for k, a in enumerate(at):
        st = stone(f0 * (f1 / f0) ** (a / dur) * RNG.uniform(0.85, 1.15), RNG.uniform(0.1, 0.2), (1 - 0.6 * a / dur))
        i = int(a * SR)
        x[i:i + len(st)] += st
    return x * gain * 0.7


def gust(dur=1.5, f0=1500, f1=2600, gain=1.0):
    """summit wind: thin, high band-passed noise that rises and eases"""
    return noise_sweep(dur, f0, f1, q=3.0, a=dur * 0.35, d=dur, s=0.85, r=dur * 0.45) * gain


def echo(tr, sig, at, gain, pan=0.0, delay=0.33, back=0.3):
    """place a sound and its echo off the far wall of the valley (quieter, on the other side)"""
    tr = place(tr, sig, at, gain, pan)
    return place(tr, sig, at + delay, gain * back, -pan if pan else 0.45)


def sounds():
    s = {}
    # default: one small bell
    s["default"] = finish(place(S(1.5), bell(hz("G5"), 0.6), 0, 0.85), -8, **ALP)
    # information: two bells, a sixth up (the yodel's leap)
    tr = place(S(1.5), bell(hz("G5")), 0, 0.8, -0.2)
    tr = place(tr, bell(hz("E6")), 0.12, 0.75, 0.2)
    s["asterisk"] = finish(tr, -6, **ALP)
    # system notification: an axe tap and a single high bell
    tr = place(S(1.2), tap(), 0, 0.5)
    tr = place(tr, bell(hz("D6"), 0.5), 0.05, 0.75)
    s["notify_system"] = finish(tr, -8, **ALP)
    # warning: a low horn note, and loose stones start to go
    tr = place(S(1.8), horn(hz("G3"), 0.8), 0, 0.85)
    tr = place(tr, rockfall(0.5, 5, f0=420, f1=240), 0.45, 0.45, 0.3)
    s["exclamation"] = finish(tr, -8, **ALP)      # a held horn note: lower peak, same loudness as the rest
    # critical stop: rock breaks away - a sharp crack, then it tumbles down the face
    tr = place(S(2.4), tap(1500, 0.09), 0, 0.9)
    tr = place(tr, stone(120, 0.3), 0.02, 0.95)
    tr = place(tr, rockfall(1.3, 14), 0.12, 0.9, -0.1)
    s["critical"] = finish(tr, -4, **ALP)
    # notification: three bells up the scale
    tr = S(1.6)
    for i, nt in enumerate(("G5", "B5", "D6")):
        tr = place(tr, bell(hz(nt), 0.7), i * 0.08, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **ALP)
    # instant message: two quick high bells, left then right
    tr = place(S(), bell(hz("D6"), 0.35), 0, 0.8, -0.3)
    tr = place(tr, bell(hz("G6"), 0.35), 0.09, 0.8, 0.3)
    s["message"] = finish(tr, -6, **ALP)
    # new mail: a short yodel on the bells - up a sixth, back, and up an octave - with its echo
    tr = S(2)
    for k, (nt, at) in enumerate((("G5", 0.0), ("E6", 0.1), ("D6", 0.2), ("G6", 0.32))):
        tr = echo(tr, bell(hz(nt), 0.6), at, 0.6, (k - 1.5) * 0.2, delay=0.36, back=0.22)
    s["mail"] = finish(tr, -6, **ALP)
    # calendar reminder: a bell pair, twice, in thin wind
    tr = place(S(2.6), gust(2.2), 0, 0.16)
    for k in range(2):
        tr = place(tr, bell(hz("D6"), 0.6), k * 0.9 + 0.1, 0.7, -0.2)
        tr = place(tr, bell(hz("G6"), 0.6), k * 0.9 + 0.24, 0.65, 0.2)
    s["reminder"] = finish(tr, -5, **ALP)
    # device connect: a karabiner clips in, then two rising bells
    tr = place(S(1.5), tap(2800, 0.05), 0, 0.5)
    tr = place(tr, tap(2100, 0.05), 0.045, 0.6)
    tr = place(tr, bell(hz("G5"), 0.6), 0.1, 0.6)
    tr = place(tr, bell(hz("D6"), 0.6), 0.18, 0.55, 0.2)
    s["connect"] = finish(tr, -5, **ALP)
    # device disconnect: the mirror - two falling bells, then the karabiner unclips
    tr = place(S(1.5), bell(hz("D6"), 0.6), 0, 0.55, 0.2)
    tr = place(tr, bell(hz("G5"), 0.6), 0.08, 0.6)
    tr = place(tr, tap(2100, 0.05), 0.22, 0.55)
    tr = place(tr, tap(2800, 0.05), 0.265, 0.45)
    s["disconnect"] = finish(tr, -5, **ALP)
    # device failed: three stones knock, each lower
    tr = S(1.2)
    for k in range(3):
        tr = place(tr, stone(300 - k * 60, 0.14), k * 0.13, 0.8)
    s["device_fail"] = finish(tr, -5, **ALP)
    # low battery: two slow bells stepping down, the wind easing
    tr = place(S(2), bell(hz("B5"), 0.9), 0, 0.8)
    tr = place(tr, bell(hz("G5"), 1.0), 0.32, 0.8)
    tr = place(tr, gust(0.9, 2200, 1300), 0.5, 0.14)
    s["battery_low"] = finish(tr, -5, **ALP)
    # critical battery: urgent pairs - a short low horn and a hard tap
    tr = S(1.8)
    for k in range(2):
        tr = place(tr, horn(hz("G3"), 0.3), k * 0.45, 0.8)
        tr = place(tr, tap(1800, 0.07), k * 0.45 + 0.24, 0.7)
    s["battery_critical"] = finish(tr, -4, **ALP)
    # user account control: a horn note calls, then two bells ask for attention
    tr = place(S(2.2), horn(hz("D4"), 0.9), 0, 0.6)
    tr = place(tr, bell(hz("G5"), 0.7), 0.5, 0.6, -0.2)
    tr = place(tr, bell(hz("D6"), 0.7), 0.66, 0.55, 0.2)
    s["uac"] = finish(tr, -5, **ALP)
    # sign in: summit wind, an alphorn call rising across the valley with its echo, then a run of bells up into the light
    tr = S(4.4)
    tr = place(tr, gust(3.4, 1300, 2400), 0, 0.14)
    for nt, at, d in (("G3", 0.2, 0.7), ("D4", 0.75, 0.6), ("G4", 1.25, 1.0)):
        tr = echo(tr, horn(hz(nt), d), at, 0.5, -0.25, delay=0.42, back=0.25)
    for i, nt in enumerate(("G5", "B5", "D6", "E6", "G6", "B6")):
        tr = place(tr, bell(hz(nt), 1.0), 2.0 + i * 0.09, 0.45, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **ALP)
    # unlock: a tap and two rising bells
    tr = place(S(1.5), tap(2600, 0.05), 0, 0.5)
    tr = place(tr, bell(hz("B5"), 0.5), 0.08, 0.7)
    tr = place(tr, bell(hz("E6"), 0.5), 0.17, 0.65)
    s["unlock"] = finish(tr, -5, **ALP)
    # sign out: falling bells, the alphorn answers going down, and the wind dies away
    tr = S(3.8)
    for i, nt in enumerate(("G6", "E6", "D6", "G5")):
        tr = place(tr, bell(hz(nt), 1.0), i * 0.1, 0.5, (1 - i) * 0.2)
    for nt, at, d in (("G4", 0.5, 0.6), ("D4", 1.0, 0.6), ("G3", 1.5, 1.1)):
        tr = echo(tr, horn(hz(nt), d), at, 0.42, 0.25, delay=0.42, back=0.22)
    tr = place(tr, gust(2.6, 2200, 1200) * np.linspace(1, 0, int(SR * 2.6)), 0.4, 0.14)
    s["logoff"] = finish(tr, -4, **ALP)
    # empty recycle bin: a small slide of snow and stones goes down the gully
    tr = place(S(2), noise_sweep(1.1, 2600, 500, q=0.8, a=0.05, d=0.7, s=0.3, r=0.5), 0, 0.5)
    tr = place(tr, rockfall(1.0, 9, f0=340, f1=110), 0.08, 0.75, 0.15)
    s["empty_bin"] = finish(tr, -5, **ALP)
    # nudge: a quick shake of a small bell
    tr = S()
    for k in range(5):
        tr = place(tr, bell(hz("D6") * (1.06 if k % 2 else 1), 0.25), k * 0.06, 0.6, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **ALP)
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
