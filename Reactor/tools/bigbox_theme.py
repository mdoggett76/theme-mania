"""Build the Reactor Big Box theme: a recoloured copy of Big Box's own "Default" theme (v14).

  python -I tools/bigbox_theme.py      ->  D:\\LaunchBox\\Themes\\Reactor

Default itself is untouched (Big Box re-extracts it on updates anyway). In the copy:
blue accent -> Reactor green, status green/red -> Reactor green/red, neutral greys -> Reactor's cool near-blacks,
light grey text -> mint. Re-run after a LaunchBox update to pick up changes to Default.
"""
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import GREEN, GREEN_HI, RED, UI_TEXT  # noqa: E402

SRC = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "Themes", "Default")
OUT = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "Themes", "Reactor")


def hx(c):
    return "%02X%02X%02X" % c


MAP = {                       # original RGB -> Reactor RGB (alpha prefix kept)
    "34B8ED": hx(GREEN),      # accent blue
    "3E88EC": hx(GREEN),      # options on/off switch (on state)
    "AEB4BE": "B4CCC0",       # blue-grey secondary text
    "4CD964": hx(GREEN),      # status green
    "F1342F": hx(RED),        # status red
    "090909": "0B0D10",
    "1D1D1D": "181B1F",
    "212121": "1C2024",
    "2F2F2F": "2A2F35",
    "393939": "33393F",
    "3B3B3C": "353B41",
    "EFEFEF": "D4FFE6",       # main text -> light mint
    "DEDEDE": hx(UI_TEXT),    # secondary text -> mint
}


def recolour(m):
    tok = m.group()[1:]
    a, rgb = (tok[:2], tok[2:]) if len(tok) == 8 else ("", tok)
    new = MAP.get(rgb.upper())
    return "#" + a + new if new else m.group()


def green_selection(s):
    """Selection outlines pulse grey->white in Default; make them pulse Reactor green instead."""
    def anim(m):
        tag = m.group()
        tag = tag.replace('From="#909090"', 'From="#00994F"')
        return tag.replace('To="#FFFFFF"', 'To="#%s"' % hx(GREEN_HI))
    s = re.sub(r'<ColorAnimation[^>]*\(Border\.BorderBrush\)[^>]*>', anim, s)
    return re.sub(r'(Property="BorderBrush" Value=")(?:White|#FFFFFF|#FFFFFFFF)"', r'\g<1>#%s"' % hx(GREEN_HI), s)


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns("bin", "obj", "*.csproj", "*.sln", "bb-bundled-assets-stamp"))
    files = changed = 0
    for root, _, names in os.walk(OUT):
        for f in names:
            if not f.endswith(".xaml"):
                continue
            p = os.path.join(root, f)
            s = open(p, encoding="utf-8-sig").read()
            new = green_selection(re.sub(r"#(?:[0-9A-Fa-f]{8}|[0-9A-Fa-f]{6})\b", recolour, s))
            files += 1
            if new != s:
                changed += 1
                open(p, "w", encoding="utf-8").write(new)
    print(f"{changed}/{files} views recoloured -> {OUT}")


if __name__ == "__main__":
    main()
