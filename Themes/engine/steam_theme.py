"""Generate the active theme for Steam (Millennium).

  python -I engine/steam_theme.py     ->  D:\\Steam\\millennium\\themes\\<Name>

Steam's class names are hashed and change between Steam updates, and it exposes no colour variables, so this
reads the installed Steam stylesheets (steamui/css) and re-emits every rule that uses a Steam palette colour with
the theme's colours (same selectors, prefixed with `html` so they win over Steam's own rule). Re-run after a Steam
update if parts of the theme stop applying.

Default mapping (a theme can replace remap() with its own in themes/<theme>/rules.py): blue-grey surfaces ->
near-black greys, Steam blue accents -> GREEN, blue-tinted text greys -> UI_TEXT. White, pure greys and the coloured collection tags are left alone.
"""
import colorsys
import json
import os
import re
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (BG_0, BG_1, BG_2, BG_3, GREEN, GREEN_HI, GREEN_LO, RED, TITLE_TEXT, UI_TEXT,  # noqa: E402
                     STEAM_BELL, STEAM_EXTRA_CSS, STEAM_SELECTION)
import palette as _P  # noqa: E402
SURFACE_TINT = getattr(_P, "STEAM_SURFACE_TINT", (0.86, 0.96, 1.10))   # how Steam's blue-grey surfaces are tinted
import theme  # noqa: E402

STEAM = theme.STEAM
CSS_DIR = os.path.join(STEAM, "steamui", "css")
OUT = os.path.join(STEAM, "millennium", "themes", theme.NAME)

COLOUR_PROPS = re.compile(r"^(color|background(-color|-image)?|border(-top|-bottom|-left|-right)?(-color)?|"
                          r"outline(-color)?|box-shadow|text-shadow|fill|stroke|caret-color|"
                          r"text-decoration-color|column-rule-color)$")
TOKEN = re.compile(r"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*(?:,\s*[\d.]+\s*)?\)")


def parse(tok):
    t = tok.lower()
    if t.startswith("#"):
        h = t[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return r, g, b, a
    nums = [float(x) for x in re.findall(r"[\d.]+", t)]
    return int(nums[0]), int(nums[1]), int(nums[2]), (nums[3] if len(nums) > 3 else 1.0)


def fmt(r, g, b, a):
    r, g, b = (max(0, min(255, round(v))) for v in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b) if a >= 0.999 else "rgba(%d,%d,%d,%.3f)" % (r, g, b, a)


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def remap(tok):
    """Return the theme's replacement for one colour token, or None to leave it."""
    r, g, b, a = parse(tok)
    if (r, g, b) == (0x5c, 0x7e, 0x10):                         # Steam notification green -> bell colour
        return fmt(*STEAM_BELL, a)
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    hue = h * 360
    blueish = 185 <= hue <= 235
    if blueish and s > 0.55 and v > 0.35:                       # Steam blue accents -> green
        if v > 0.9:
            out = lerp(GREEN, GREEN_HI, min(1, (v - 0.9) * 10 + (1 - s)))
        elif v > 0.6:
            out = lerp(GREEN_LO, GREEN, (v - 0.6) / 0.3)
        else:
            out = tuple(c * v / 0.6 for c in GREEN_LO)
        return fmt(*out, a)
    if blueish and s > 0.20 and v > 0.75:                       # light blues (gradient ends, glows) -> light green
        return fmt(*lerp(UI_TEXT, GREEN_HI, min(1, (s - 0.2) / 0.35)), a)
    if blueish and s > 0.60 and v <= 0.35:                      # dark saturated blues -> dark green
        return fmt(*(c * v / 0.35 * 0.55 for c in GREEN_LO), a)
    if blueish and 0.30 <= s <= 0.60 and 0.30 <= v <= 0.60:     # mid blue-greys: selected rows, highlights
        k = v / 0.45
        return fmt(*(c * k for c in STEAM_SELECTION), a)       # dark accent selection
    if 180 <= hue <= 245 and v < 0.42 and s < 0.60 and max(r, g, b) - min(r, g, b) >= 3:   # blue-grey surfaces
        lum = v * 0.72                                          # darker and more neutral than Steam
        out = tuple(lum * 255 * k for k in SURFACE_TINT)
        return fmt(*out, a)
    if v >= 0.38 and s < 0.20 and b >= r and max(r, g, b) - min(r, g, b) >= 2:   # bluish text greys -> mint
        k = min(1.0, v / 0.87)
        return fmt(*(c * k for c in UI_TEXT), a)
    return None


def recolour_value(val):
    changed = [False]

    def sub(m):
        rep = remap(m.group())
        if rep is None:
            return m.group()
        changed[0] = True
        return rep
    new = TOKEN.sub(sub, val)
    return new if changed[0] else None


def prefixed(selector):
    parts = []
    for sel in selector.split(","):
        sel = sel.strip()
        if not sel:
            continue
        if re.match(r"^(html|:root)\b", sel):
            parts.append(sel)
        else:
            parts.append("html " + sel)
    return ",".join(parts)


def walk(css, out, depth=0):
    """Minimal CSS walker: handles nested @media/@supports, skips @keyframes/@font-face."""
    i, n = 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        head = css[i:j].strip()
        # find matching close brace
        lvl, k = 1, j + 1
        while k < n and lvl:
            c = css[k]
            if c == "{":
                lvl += 1
            elif c == "}":
                lvl -= 1
            k += 1
        body = css[j + 1:k - 1]
        i = k
        if head.startswith("@"):
            if head.startswith(("@keyframes", "@-webkit-keyframes")):
                frames, hit = [], False
                for fm in re.finditer(r"([^{}]+)\{([^{}]*)\}", body):
                    decls = []
                    for d in fm.group(2).split(";"):
                        if ":" not in d:
                            continue
                        prop, _, val = d.partition(":")
                        new = recolour_value(val) if COLOUR_PROPS.match(prop.strip().lower()) else None
                        hit |= bool(new)
                        decls.append(prop.strip() + ":" + (new or val).strip())
                    frames.append(fm.group(1).strip() + "{" + ";".join(decls) + "}")
                if hit:                                         # same name, defined later -> replaces Steam's
                    out.append(head + "{" + "".join(frames) + "}")
                continue
            if head.startswith(("@media", "@supports", "@container")):
                inner = []
                walk(body, inner, depth + 1)
                if inner:
                    out.append(head + "{" + "".join(inner) + "}")
            continue
        decls = []
        for d in body.split(";"):
            if ":" not in d:
                continue
            prop, _, val = d.partition(":")
            prop = prop.strip().lower()
            if not COLOUR_PROPS.match(prop):
                continue
            new = recolour_value(val.replace("!important", ""))
            if new:
                decls.append(f"{prop}:{new.strip()} !important" if "!important" in val else f"{prop}:{new.strip()}")
        if decls and head:
            out.append(prefixed(head) + "{" + ";".join(decls) + "}")


EXTRA = f"\n/* ---- {theme.NAME} extras ---- */" + STEAM_EXTRA_CSS.format(thumb_hover=fmt(*GREEN_LO, 1), page_bg=fmt(*BG_0, 1))
_rules = theme.module("rules")
if _rules is not None and hasattr(_rules, "steam_remap"):        # the theme's own mapping replaces the default
    remap = _rules.steam_remap


def main():
    files = sorted(f for f in os.listdir(CSS_DIR) if f.endswith(".css") and f != "virtualkeyboard.css")
    rules = []
    for f in files:
        before = len(rules)
        walk(open(os.path.join(CSS_DIR, f), encoding="utf-8", errors="ignore").read(), rules)
        print(f"{f:28s} {len(rules) - before:6d} rules")
    css = f"/* {theme.NAME} theme for Steam - generated by tools/steam_theme.py from Steam's own stylesheets */\n" + \
          "\n".join(rules) + EXTRA
    os.makedirs(OUT, exist_ok=True)
    for name in ("libraryroot.custom.css", "friends.custom.css"):
        open(os.path.join(OUT, name), "w", encoding="utf-8").write(css)
    # images required by skin.json
    still = Image.open(theme.still()).convert("RGB")
    still.resize((960, 540), Image.LANCZOS).save(os.path.join(OUT, "splash.jpg"), quality=88)
    still.resize((480, 270), Image.LANCZOS).save(os.path.join(OUT, "header.jpg"), quality=88)
    skin = {
        "name": theme.NAME,
        "author": theme.AUTHOR,
        "description": theme.T.DESCRIPTION,
        "version": "1.0.0",
        "header_image": "header.jpg",
        "splash_image": "splash.jpg",
        "tags": theme.T.TAGS,
        "github": {"owner": "local", "repo_name": theme.SLUG},
        "UseDefaultPatches": True,
    }
    json.dump(skin, open(os.path.join(OUT, "skin.json"), "w", encoding="utf-8"), indent=2)
    print(f"{len(rules)} rules, {len(css) // 1024} KB -> {OUT}")


if __name__ == "__main__":
    main()
