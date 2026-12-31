"""Reactor's sound scheme: synthesised, short, clean sci-fi tones.

Colour language from the theme: green events rise (info, connect, unlock), amber warnings pulse,
red errors fall. Everything shares one timbre (sine + soft FM shimmer + small stereo reverb).

  python themes/reactor/sounds.py  -> build/reactor/sounds/*.wav + preview.html
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "engine"))
from soundkit import S, build, chime, finish, hz, noise_sweep, place, tone  # noqa: E402


def sounds():
    s = {}
    # neutral / default: one soft glassy tick-chime
    s["default"] = finish(chime(["E6"], 0, d=0.18, shimmer=0.5), -8)
    # info (green, rising fifth)
    s["asterisk"] = finish(chime(["A5", "E6"], 0.07, d=0.28), -6)
    # system notification: gentle single, lower
    s["notify_system"] = finish(chime(["C#6"], 0, d=0.3, shimmer=0.25), -8)
    # warning (amber): two equal pulses, slightly detuned
    tr = S()
    for k in range(2):
        tr = place(tr, tone(hz("F#5"), 0.25, d=0.09, shimmer=0.6, fm_ratio=1.5), k * 0.14, 0.8)
        tr = place(tr, tone(hz("F#5") * 1.006, 0.25, d=0.09, shimmer=0.6, fm_ratio=1.5), k * 0.14, 0.4, 0.3)
    s["exclamation"] = finish(tr, -5)
    # critical stop (red): falling minor third with a low thump
    tr = S()
    tr = place(tr, tone(hz("C5"), 0.5, hz("A4"), d=0.22, shimmer=0.8, fm_ratio=1.41), 0, 0.8)
    tr = place(tr, tone(hz("A4"), 0.7, hz("F#4"), d=0.3, shimmer=0.8, fm_ratio=1.41), 0.11, 0.7)
    tr = place(tr, tone(70, 0.35, 45, d=0.08, shimmer=0, bright=0), 0, 0.9)
    s["critical"] = finish(tr, -4)
    # toast notification: light rising triad
    s["notify"] = finish(chime(["A5", "C#6", "E6"], 0.06, d=0.25), -6)
    # IM / SMS: quick double blip
    s["message"] = finish(chime(["E6", "A6"], 0.085, d=0.08, shimmer=0.2, spread=0.3), -7)
    # mail: shimmer sweep up into a chime
    tr = S()
    tr = place(tr, noise_sweep(0.35, 900, 6000, q=8, a=0.12, d=0.2, r=0.1) * 0.25, 0, 1)
    tr = place(tr, tone(hz("B5"), 0.8, d=0.3), 0.18, 0.7, -0.2)
    tr = place(tr, tone(hz("E6"), 0.8, d=0.3), 0.25, 0.6, 0.2)
    s["mail"] = finish(tr, -6)
    # reminder: bell-like, three gentle repeats of a fourth
    tr = S()
    for k in range(3):
        tr = place(tr, tone(hz("D6"), 0.6, d=0.22, shimmer=0.9, fm_ratio=3.5), k * 0.32, 0.6)
        tr = place(tr, tone(hz("A5"), 0.6, d=0.22, shimmer=0.9, fm_ratio=3.5), k * 0.32 + 0.08, 0.5)
    s["reminder"] = finish(tr, -5)
    # device connect: rising sweep "power up" + landing chime
    tr = S()
    tr = place(tr, tone(220, 0.28, 880, d=1, s=0.6, r=0.05, shimmer=0.4), 0, 0.5)
    tr = place(tr, chime(["A5", "E6"], 0.05, d=0.25)[0], 0.24, 0.6)
    s["connect"] = finish(tr, -5)
    # device disconnect: mirror
    tr = S()
    tr = place(tr, tone(hz("E6"), 0.3, d=0.15), 0, 0.6)
    tr = place(tr, tone(880, 0.3, 220, d=1, s=0.6, r=0.08, shimmer=0.4), 0.08, 0.5)
    s["disconnect"] = finish(tr, -5)
    # device fail: glitchy red buzz
    tr = S()
    for k in range(3):
        tr = place(tr, tone(hz("G4"), 0.09, hz("F4"), d=0.05, shimmer=2.5, fm_ratio=0.5, bright=0.6), k * 0.1, 0.7)
    s["device_fail"] = finish(tr, -5)
    # low battery (amber): slow descending pair
    tr = place(S(), tone(hz("E5"), 0.5, d=0.25, shimmer=0.6, fm_ratio=1.5), 0, 0.8)
    tr = place(tr, tone(hz("C#5"), 0.6, d=0.3, shimmer=0.6, fm_ratio=1.5), 0.22, 0.8)
    s["battery_low"] = finish(tr, -5)
    # critical battery (red): urgent repeated falling pair
    tr = S()
    for k in range(2):
        tr = place(tr, tone(hz("C5"), 0.3, hz("A4"), d=0.14, shimmer=0.9, fm_ratio=1.41), k * 0.38, 0.8)
        tr = place(tr, tone(hz("A4"), 0.3, hz("F#4"), d=0.14, shimmer=0.9, fm_ratio=1.41), k * 0.38 + 0.12, 0.8)
    s["battery_critical"] = finish(tr, -4)
    # UAC: reactor hum swells, then an attention chime
    tr = S()
    hum = tone(110, 0.7, d=1, s=0.8, a=0.35, r=0.2, shimmer=0.15, bright=0.5)
    tr = place(tr, hum, 0, 0.35)
    tr = place(tr, chime(["E5", "B5", "E6"], 0.05, d=0.3)[0], 0.38, 0.7)
    s["uac"] = finish(tr, -5)
    # logon: reactor power-up (low hum rising, harmonics bloom, chord lands)
    tr = S(3)
    tr = place(tr, tone(55, 2.2, 110, a=0.6, d=2, s=0.8, r=0.6, shimmer=0.25, bright=0.6), 0, 0.45)
    tr = place(tr, noise_sweep(1.4, 300, 4000, q=5, a=0.9, d=1, r=0.3) * 0.18, 0.1, 1)
    tr = place(tr, tone(220, 1.2, 440, a=0.4, d=1, s=0.5, r=0.4, shimmer=0.3), 0.5, 0.3)
    for i, nt in enumerate(["A4", "E5", "A5", "C#6", "E6"]):
        tr = place(tr, tone(hz(nt), 1.6, d=0.7, shimmer=0.3), 1.25 + i * 0.07, 0.42, (i - 2) * 0.2)
    s["logon"] = finish(tr, -4)
    # unlock: short power-up
    tr = S()
    tr = place(tr, tone(110, 0.35, 220, a=0.12, d=1, s=0.6, r=0.1, shimmer=0.2, bright=0.5), 0, 0.4)
    tr = place(tr, chime(["A5", "E6", "A6"], 0.045, d=0.25)[0], 0.25, 0.6)
    s["unlock"] = finish(tr, -5)
    # exit / log off: power-down
    tr = S(2)
    tr = place(tr, chime(["E6", "A5", "E5"], 0.08, d=0.3)[0], 0, 0.5)
    tr = place(tr, tone(220, 1.2, 55, a=0.02, d=1, s=0.7, r=0.4, shimmer=0.25, bright=0.5), 0.15, 0.45)
    s["logoff"] = finish(tr, -4)
    # empty recycle bin: dissolve (noise sweeping down with a fading red note)
    tr = S()
    tr = place(tr, noise_sweep(0.7, 5000, 400, q=4, a=0.01, d=0.4, r=0.2) * 0.5, 0, 1)
    tr = place(tr, tone(hz("A4"), 0.6, hz("D4"), d=0.25, shimmer=0.7, fm_ratio=1.41), 0.03, 0.35)
    s["empty_bin"] = finish(tr, -6)
    # nudge
    tr = S()
    for k in range(4):
        tr = place(tr, tone(140, 0.07, d=0.04, shimmer=1.5, fm_ratio=0.5, bright=0.6), k * 0.075, 0.8, (-1) ** k * 0.4)
    s["nudge"] = finish(tr, -6)
    return s


# event -> sound   (AppEvents\Schemes\Apps\<app>\<event>)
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
