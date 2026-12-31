"""Set LaunchBox's window and dialog colours to Reactor. Run only while LaunchBox is fully closed (it rewrites
Settings.xml on exit).  python -I tools/launchbox_colours.py
Original values: backups/2026-12-11_before_launchbox/Settings.xml"""
import os
import re

PATH = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "Data", "Settings.xml")


def argb(r, g, b, a=255):
    v = (a << 24) | (r << 16) | (g << 8) | b
    return v - (1 << 32) if v >= 1 << 31 else v


COLOURS = {
    "DarkBackgroundColor": (14, 16, 18),
    "LightBackgroundColor": (24, 27, 31),
    "HighlightedBackgroundColor": (30, 52, 41),
    "HighlightedBorderColor": (30, 52, 41),
    "SelectedBackgroundColor": (0, 110, 58),
    "MenuBorderColor": (46, 52, 58),
    "WindowBorderColor": (24, 102, 61),
    "ForegroundColor": (196, 255, 222),
    "DialogAccentColor": (0, 150, 76),
    "DialogHighlightColor": (0, 92, 50),
    "DialogBackgroundColor": (24, 27, 31),
    "DialogBorderColor": (24, 27, 31),
    "DialogForegroundColor": (196, 255, 222),
}

s = open(PATH, encoding="utf-8-sig").read()
for k, rgb in COLOURS.items():
    s, n = re.subn(rf"<{k}>-?\d+</{k}>", f"<{k}>{argb(*rgb)}</{k}>", s)
    print(f"{k:28s} {rgb} {'ok' if n == 1 else 'NOT FOUND'}")
open(PATH, "w", encoding="utf-8").write(s)
