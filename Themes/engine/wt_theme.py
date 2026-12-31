"""Add the active theme's colour scheme + window theme to Windows Terminal settings.

  python -I engine/wt_theme.py <settings.json in> <settings.json out>

Adds/replaces the theme's scheme and window theme, makes them the default for all profiles, keeps everything else.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import BG_0, BG_1, BG_2, GREEN, GREEN_HI, RED, RED_HI, TEXT, UI_TEXT, WT_SCHEME as X  # noqa: E402
from theme import NAME  # noqa: E402


def hx(c, a=None):
    return "#%02X%02X%02X" % c[:3] + ("" if a is None else "%02X" % a)


SCHEME = {
    "name": NAME,
    "background": hx(BG_0), "foreground": hx(UI_TEXT),
    "cursorColor": hx(GREEN_HI), "selectionBackground": X["selectionBackground"],
    "black": hx(BG_0), "brightBlack": X["brightBlack"],
    "red": X.get("red", hx(RED)), "brightRed": X.get("brightRed", hx(RED_HI)),         # a theme can override the
    "green": X.get("green", hx(GREEN)), "brightGreen": X.get("brightGreen", hx(GREEN_HI)),  # ANSI green / red
    "yellow": X["yellow"], "brightYellow": X["brightYellow"],
    "blue": X["blue"], "brightBlue": X["brightBlue"],
    "purple": X["purple"], "brightPurple": X["brightPurple"],
    "cyan": X["cyan"], "brightCyan": X["brightCyan"],
    "white": X["white"], "brightWhite": hx(TEXT),
}

THEME = {
    "name": NAME,
    "window": {"applicationTheme": "dark", "useMica": False},
    "tabRow": {"background": hx(BG_0, 255), "unfocusedBackground": hx(BG_0, 255)},
    "tab": {"background": hx(BG_2, 255), "unfocusedBackground": hx(BG_1, 255),
            "showCloseButton": "hover"},
}

DEFAULTS = {
    "colorScheme": NAME,
    "cursorShape": "filledBox",
    "font": {"face": "Cascadia Mono", "size": 11},
    "padding": "10",
    "opacity": 96,
    "useAcrylic": False,
}


def main(src, dst):
    s = json.load(open(src, encoding="utf-8-sig"))
    s["schemes"] = [x for x in s.get("schemes", []) if x.get("name") != NAME] + [SCHEME]
    s["themes"] = [x for x in s.get("themes", []) if x.get("name") != NAME] + [THEME]
    s["theme"] = NAME
    d = s.setdefault("profiles", {}).setdefault("defaults", {})
    d.update(DEFAULTS)
    json.dump(s, open(dst, "w", encoding="utf-8"), indent=4)
    print("written", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
