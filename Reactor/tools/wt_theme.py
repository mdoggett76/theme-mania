"""Add the Reactor colour scheme + window theme to Windows Terminal settings.

  python -I tools/wt_theme.py <settings.json in> <settings.json out>

Adds/replaces the "Reactor" scheme and theme, makes them the default for all profiles, keeps everything else.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import BG_0, BG_1, BG_2, GREEN, GREEN_HI, RED, RED_HI, TEXT, UI_TEXT  # noqa: E402


def hx(c, a=None):
    return "#%02X%02X%02X" % c[:3] + ("" if a is None else "%02X" % a)


SCHEME = {
    "name": "Reactor",
    "background": hx(BG_0), "foreground": hx(UI_TEXT),
    "cursorColor": hx(GREEN_HI), "selectionBackground": "#00703C",
    "black": hx(BG_0), "brightBlack": "#545C68",
    "red": hx(RED), "brightRed": hx(RED_HI),
    "green": hx(GREEN), "brightGreen": hx(GREEN_HI),
    "yellow": "#FFB800", "brightYellow": "#FFD45C",
    "blue": "#3A8DFF", "brightBlue": "#6AAEFF",
    "purple": "#B45CFF", "brightPurple": "#D08CFF",
    "cyan": "#2EE6C8", "brightCyan": "#7DFFE6",
    "white": "#C4CCD6", "brightWhite": hx(TEXT),
}

THEME = {
    "name": "Reactor",
    "window": {"applicationTheme": "dark", "useMica": False},
    "tabRow": {"background": hx(BG_0, 255), "unfocusedBackground": hx(BG_0, 255)},
    "tab": {"background": hx(BG_2, 255), "unfocusedBackground": hx(BG_1, 255),
            "showCloseButton": "hover"},
}

DEFAULTS = {
    "colorScheme": "Reactor",
    "cursorShape": "filledBox",
    "font": {"face": "Cascadia Mono", "size": 11},
    "padding": "10",
    "opacity": 96,
    "useAcrylic": False,
}


def main(src, dst):
    s = json.load(open(src, encoding="utf-8-sig"))
    s["schemes"] = [x for x in s.get("schemes", []) if x.get("name") != "Reactor"] + [SCHEME]
    s["themes"] = [x for x in s.get("themes", []) if x.get("name") != "Reactor"] + [THEME]
    s["theme"] = "Reactor"
    d = s.setdefault("profiles", {}).setdefault("defaults", {})
    d.update(DEFAULTS)
    json.dump(s, open(dst, "w", encoding="utf-8"), indent=4)
    print("written", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
