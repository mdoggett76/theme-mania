"""Lightning's sound scheme: electric arcs and crackle, charged chimes, rain and rolling thunder, all synthesised.

Language: pleasant events are bright "charged" chimes, a clear tone with a fast electric flutter, often led in by a
tiny spark (info, connect, unlock); warnings are a buzzing arc that wavers; errors are a sharp crack of lightning
followed by thunder. Notes come from D minor pentatonic in a middle-to-high register, and a medium, dark reverb
(a storm heard across a valley) lets the thunder roll without blurring the short sounds.

  python themes/lightning/sounds.py  -> build/lightning/sounds/*.wav + preview.html
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import SR, S, build, env, finish, hz, noise_sweep, place, t_axis  # noqa: E402

RNG = np.random.default_rng(31)
STORM = dict(mix=0.26, size=1.5)         # a storm across a valley: a medium, dark tail


def charge(f, dur=0.8, gain=1.0):
    """a charged chime: a clear tone and its fifth with a fast electric flutter that calms as it rings"""
    t = t_axis(dur)
    flutter = 1 - 0.45 * np.exp(-t / 0.12) * (0.5 + 0.5 * np.sin(2 * np.pi * 47 * t))
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.3) + 0.35 * np.sin(2 * np.pi * f * 1.5 * t) * np.exp(-t / 0.18)
         + 0.25 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / 0.1) + 0.1 * np.sin(2 * np.pi * f * 4.02 * t) * np.exp(-t / 0.04))
    return x * flutter * np.minimum(1, t / 0.002) * gain


def spark(dur=0.05, gain=1.0):
    """a tiny static spark: a few sharp clicks close together"""
    t = t_axis(dur)
    x = np.zeros(len(t))
    for at in sorted(RNG.uniform(0, dur * 0.6, 4)):
        i = int(at * SR)
        n = min(len(t) - i, int(0.004 * SR))
        x[i:i + n] += RNG.standard_normal(n) * np.exp(-np.arange(n) / (0.0007 * SR)) * RNG.uniform(0.5, 1)
    return x * gain


def zap(dur=0.3, f0=1800, f1=240, gain=1.0):
    """an electric arc: a buzzing tone that drops in pitch, broken up by crackle"""
    t = t_axis(dur)
    f = f0 * (f1 / f0) ** (t / dur)
    ph = 2 * np.pi * np.cumsum(f) / SR
    buzz = np.tanh(3 * np.sin(ph)) * 0.6 + 0.5 * np.sin(ph * 2.01)          # a rounded square: buzzy, not harsh
    gate = (RNG.uniform(0, 1, len(t) // 96 + 1).repeat(96)[:len(t)] > 0.25) * 0.75 + 0.25       # stutter every 2 ms
    crackle = RNG.standard_normal(len(t)) * (RNG.uniform(0, 1, len(t)) > 0.99) * 0.8
    return (buzz * gate + crackle) * env(len(t), a=0.002, d=dur * 0.5, s=0.2, r=dur * 0.4) * gain * 0.6


def hum(dur=0.7, f=110, gain=1.0):
    """a live wire: a rough mains-like hum that wavers (the warning voice)"""
    t = t_axis(dur)
    fr = f * (1 + 0.04 * np.sin(2 * np.pi * 5.5 * t))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    x = np.sin(ph) + 0.6 * np.sin(2 * ph) + 0.45 * np.sin(3 * ph) + 0.3 * np.sin(5 * ph) + 0.2 * np.sin(7 * ph)
    rasp = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 2 * f * t))
    return x * rasp * env(len(t), a=dur * 0.12, d=dur, s=0.8, r=dur * 0.4) * gain * 0.35


def crack(dur=0.35, gain=1.0):
    """the crack of a near strike: a burst of bright noise that tears downward"""
    t = t_axis(dur)
    snap = RNG.standard_normal(len(t)) * np.exp(-t / 0.012)
    tear = noise_sweep(dur, 5200, 700, q=1.2, a=0.001, d=dur * 0.35, s=0.0, r=dur * 0.5)
    return (0.8 * snap + 0.9 * tear) * gain


def thunder(dur=1.8, gain=1.0, seed=3):
    """rolling thunder: deep filtered noise that swells in a few irregular rolls and dies away"""
    n = int(SR * dur)
    r = np.random.default_rng(seed)
    x = r.standard_normal(n)
    for k in (96, 64):                                        # soften the top twice: nothing much above 400 Hz
        x = np.convolve(x, np.ones(k) / k, mode="same")
    x -= np.convolve(x, np.ones(900) / 900, mode="same")      # and take out what is too deep for small speakers
    t = np.arange(n) / SR
    rolls = np.zeros(n)
    for at, w, a in ((0.0, 0.16, 1.0), (dur * 0.2, 0.22, 0.75), (dur * 0.42, 0.3, 0.55), (dur * 0.66, 0.34, 0.3)):
        rolls += a * np.exp(-((t - at - w) / w) ** 2)
    x = x / (np.abs(x).max() + 1e-9) * rolls
    x[-int(0.08 * SR):] *= np.linspace(1, 0, int(0.08 * SR))
    return x * gain


def rain(dur=2.0, gain=1.0):
    """steady rain: a soft, bright hiss that comes and goes"""
    return noise_sweep(dur, 3800, 4600, q=0.8, a=dur * 0.3, d=dur, s=0.85, r=dur * 0.45) * gain


def sounds():
    s = {}
    # default: one charged chime
    s["default"] = finish(place(S(1.5), charge(hz("D5"), 0.55), 0, 0.85), -8, **STORM)
    # information: a spark, then two chimes rising
    tr = place(S(1.5), spark(), 0, 0.35)
    tr = place(tr, charge(hz("A5")), 0.03, 0.75, -0.2)
    tr = place(tr, charge(hz("D6")), 0.15, 0.7, 0.2)
    s["asterisk"] = finish(tr, -6, **STORM)
    # system notification: a single soft spark and a short chime
    tr = place(S(1.2), spark(0.04), 0, 0.4)
    tr = place(tr, charge(hz("F5"), 0.45), 0.03, 0.75)
    s["notify_system"] = finish(tr, -8, **STORM)
    # warning: a live wire hums and wavers, then a low chime
    tr = place(S(1.6), hum(0.75, 98), 0, 0.85)
    tr = place(tr, charge(hz("G4"), 0.6), 0.55, 0.5)
    s["exclamation"] = finish(tr, -5, **STORM)
    # critical stop: a near strike - the crack, then thunder
    tr = place(S(2.6), crack(0.4), 0, 0.95)
    tr = place(tr, zap(0.22, 2400, 300), 0.02, 0.4, 0.3)
    tr = place(tr, thunder(1.9, seed=5), 0.12, 0.95, -0.1)
    s["critical"] = finish(tr, -4, **STORM)
    # notification: three chimes up the scale
    tr = S(1.6)
    for i, nt in enumerate(("D5", "F5", "A5")):
        tr = place(tr, charge(hz(nt), 0.7), i * 0.085, 0.7, (i - 1) * 0.3)
    s["notify"] = finish(tr, -6, **STORM)
    # instant message: two quick sparks of sound, left then right
    tr = place(S(), charge(hz("A5"), 0.3), 0, 0.8, -0.35)
    tr = place(tr, spark(0.03), 0, 0.3, -0.35)
    tr = place(tr, charge(hz("C6"), 0.35), 0.1, 0.8, 0.35)
    tr = place(tr, spark(0.03), 0.1, 0.3, 0.35)
    s["message"] = finish(tr, -6, **STORM)
    # new mail: a little crackle running up into two chimes
    tr = S(2)
    for k in range(4):
        tr = place(tr, spark(0.035), k * 0.065, 0.3 + 0.05 * k, RNG.uniform(-0.4, 0.4))
    tr = place(tr, charge(hz("F5"), 0.7), 0.28, 0.65, -0.15)
    tr = place(tr, charge(hz("C6"), 0.7), 0.37, 0.6, 0.15)
    s["mail"] = finish(tr, -6, **STORM)
    # calendar reminder: a chime pair, twice, over far-off thunder
    tr = place(S(2.8), thunder(2.3, seed=9), 0, 0.3)
    for k in range(2):
        tr = place(tr, charge(hz("A5"), 0.6), k * 0.9 + 0.1, 0.7, -0.2)
        tr = place(tr, charge(hz("D6"), 0.6), k * 0.9 + 0.24, 0.65, 0.2)
    s["reminder"] = finish(tr, -5, **STORM)
    # device connect: an arc jumps the gap (rising), then two rising chimes
    tr = place(S(1.5), zap(0.12, 500, 2200), 0, 0.35)
    tr = place(tr, charge(hz("D5"), 0.6), 0.1, 0.65)
    tr = place(tr, charge(hz("A5"), 0.6), 0.19, 0.6, 0.2)
    s["connect"] = finish(tr, -5, **STORM)
    # device disconnect: the mirror, two falling chimes and the arc dying away
    tr = place(S(1.5), charge(hz("A5"), 0.6), 0, 0.6, 0.2)
    tr = place(tr, charge(hz("D5"), 0.6), 0.09, 0.65)
    tr = place(tr, zap(0.16, 1600, 260), 0.2, 0.3)
    s["disconnect"] = finish(tr, -5, **STORM)
    # device failed: three short arcs that do not catch
    tr = S(1.2)
    for k in range(3):
        tr = place(tr, zap(0.11, 1500 - k * 250, 320), k * 0.14, 0.7)
    s["device_fail"] = finish(tr, -5, **STORM)
    # low battery: two slow chimes stepping down as the charge runs out, a last faint spark
    tr = place(S(2), charge(hz("F5"), 0.9), 0, 0.8)
    tr = place(tr, charge(hz("D5"), 1.0), 0.32, 0.8)
    tr = place(tr, spark(0.04), 0.9, 0.25)
    s["battery_low"] = finish(tr, -5, **STORM)
    # critical battery: urgent hum-and-arc pairs
    tr = S(1.8)
    for k in range(2):
        tr = place(tr, hum(0.3, 123), k * 0.45, 0.75)
        tr = place(tr, zap(0.14, 2000, 400), k * 0.45 + 0.22, 0.6)
    s["battery_critical"] = finish(tr, -4, **STORM)
    # user account control: a low roll of thunder, then two chimes ask for attention
    tr = place(S(2.4), thunder(1.3, seed=12), 0, 0.5)
    tr = place(tr, charge(hz("D5"), 0.7), 0.45, 0.65, -0.2)
    tr = place(tr, charge(hz("A5"), 0.7), 0.62, 0.6, 0.2)
    s["uac"] = finish(tr, -5, **STORM)
    # sign in: rain, a distant strike and its thunder, then a rising run of chimes as the storm lights up
    tr = S(4.2)
    tr = place(tr, rain(3.4), 0, 0.22)
    tr = place(tr, crack(0.3), 0.35, 0.3, -0.5)
    tr = place(tr, thunder(2.2, seed=21), 0.5, 0.6, -0.3)
    for k in range(3):
        tr = place(tr, spark(0.04), 1.2 + k * 0.1, 0.25, RNG.uniform(-0.5, 0.5))
    for i, nt in enumerate(("D4", "F4", "A4", "D5", "F5", "A5")):
        tr = place(tr, charge(hz(nt), 1.1), 1.5 + i * 0.09, 0.5, (i - 2.5) * 0.15)
    s["logon"] = finish(tr, -4, **STORM)
    # unlock: a spark and two rising chimes
    tr = place(S(1.5), spark(), 0, 0.4)
    tr = place(tr, charge(hz("F5"), 0.5), 0.08, 0.7)
    tr = place(tr, charge(hz("C6"), 0.5), 0.17, 0.65)
    s["unlock"] = finish(tr, -5, **STORM)
    # sign out: falling chimes, the storm moving off - thunder fading under easing rain
    tr = S(3.8)
    for i, nt in enumerate(("A5", "F5", "D5", "A4")):
        tr = place(tr, charge(hz(nt), 1.0), i * 0.1, 0.55, (1 - i) * 0.2)
    tr = place(tr, thunder(2.4, seed=27) * np.linspace(1, 0.2, int(SR * 2.4)), 0.4, 0.45, 0.3)
    tr = place(tr, rain(2.4) * np.linspace(1, 0, int(SR * 2.4)), 0.3, 0.2)
    s["logoff"] = finish(tr, -4, **STORM)
    # empty recycle bin: a strike takes it - crack, arc, a short roll of thunder
    tr = place(S(2.2), crack(0.3), 0, 0.8)
    tr = place(tr, zap(0.3, 2600, 180), 0.03, 0.55, 0.2)
    tr = place(tr, thunder(1.3, seed=33), 0.15, 0.85)
    s["empty_bin"] = finish(tr, -5, **STORM)
    # nudge: a quick flicker of chimes with static
    tr = S()
    for k in range(5):
        tr = place(tr, charge(hz("A5") * (1.06 if k % 2 else 1), 0.22), k * 0.06, 0.6, (-1) ** k * 0.4)
        tr = place(tr, spark(0.02), k * 0.06, 0.2, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6, **STORM)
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
