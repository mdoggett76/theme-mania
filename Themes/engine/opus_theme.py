"""Directory Opus 13 Lister Theme (.dlt) in the active theme's colours.

  python engine/opus_theme.py  ->  build/<theme>/opus/<Name>.dlt

A .dlt is a zip: theme.xml (the colour settings) plus preview.jpg (the thumbnail in Preferences > Themes) and an
empty Images/ folder. Opus only stores colours that differ from its defaults, so the theme lists every colour it sets.

Which colours to set comes from engine/opus_template.json: the setting names of a complete Opus 13 dark theme, each
with a reference colour that says what *role* it plays. The reference colours are remapped:
  greys          -> the theme's surfaces (BG_0..BG_4, LINE) and text shades (TEXT_INACTIVE, TEXT_2, TEXT), by level
  the blue family -> the theme's accent (GREEN), keeping each shade's lightness relative to the main accent
  everything else (reds for errors, purple = compressed, green = encrypted, yellow = search, pie charts) is kept,
  because those colours carry meaning.
Fonts and layout are not touched: the theme says fonts="no" and images="no".
Apply:  dopusrt /cmd Prefs THEMEIMPORT="<file>"  then  dopusrt /cmd Prefs THEMENAME="<Name>" THEMELOAD
"""
import colorsys
import io
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import quoteattr

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import palette as P  # noqa: E402
import theme  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = json.load(open(os.path.join(HERE, "opus_template.json"), encoding="utf-8"))
OUT = theme.build("opus")


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def parse(v):
    v = v.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4)), v[6:]          # rgb, alpha suffix ("" or 2 hex digits)


def hexc(rgb, alpha=""):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb) + alpha


# grey level in the reference -> the theme's own shade (straight lines between these anchors)
GREY_RAMP = [
    (0x00, (0, 0, 0)),
    (0x10, mix(P.BG_0, (0, 0, 0), 0.4)),
    (0x18, P.BG_0),
    (0x20, P.BG_1),
    (0x30, P.BG_2),
    (0x40, P.BG_3),
    (0x50, P.BG_4),
    (0x5c, P.LINE),
    (0x80, P.TEXT_INACTIVE),
    (0xa0, P.TEXT_2),
    (0xc0, mix(P.TEXT_2, P.TEXT, 0.55)),
    (0xe1, P.TEXT),
    (0xff, (255, 255, 255)),
]


def grey(level):
    for (l0, c0), (l1, c1) in zip(GREY_RAMP, GREY_RAMP[1:]):
        if level <= l1:
            return mix(c0, c1, (level - l0) / (l1 - l0))
    return GREY_RAMP[-1][1]


ACC_H, ACC_L, ACC_S = colorsys.rgb_to_hls(*(c / 255 for c in P.GREEN))
REF_L = 0.5                                                             # lightness of the reference accent (#0080ff)


def accent(rgb):
    """same shade of the theme's accent: lightness scaled so the reference accent lands exactly on GREEN"""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    if l <= REF_L:
        l2 = l / REF_L * ACC_L
    else:
        l2 = ACC_L + (l - REF_L) / (1 - REF_L) * (1 - ACC_L)
    s2 = min(1.0, ACC_S * (s if s > 0 else 1))
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(ACC_H, l2, s2))


def remap(v):
    if not v.startswith("#"):
        return v                                                        # "none"
    rgb, alpha = parse(v)
    r, g, b = rgb
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if max(rgb) - min(rgb) < 12:
        return hexc(grey(round(sum(rgb) / 3)), alpha)
    if 190 <= h * 360 <= 225:
        return hexc(accent(rgb), alpha)
    return v


def theme_xml():
    attrs = lambda d: " ".join(f"{k}={quoteattr(str(v))}" for k, v in d.items())  # noqa: E731
    head = {
        "author": theme.T.AUTHOR, "blending": "yes", "color_set_bank": "dark", "colors": "yes",
        "desc": f"{theme.NAME} colours, matching the {theme.NAME} WindowBlinds skin", "fonts": "no", "images": "no",
        "min_version_beta": "0", "min_version_major": "13", "min_version_minor": "0", "name": theme.NAME,
        "opus_version_beta": "0", "opus_version_major": "13", "opus_version_minor": "26", "syscols": "yes",
    }
    sysc = {k: remap(v) for k, v in TEMPLATE["system_colors"].items()}
    named = {k: remap(v) for k, v in TEMPLATE["named_colors"].items()}
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        f"<opus_theme_nc {attrs(head)}>",
        "\t<images>\n\t\t<lister_images />\n\t</images>",
        "\t<fonts />",
        "\t<font_flags />",
        '\t<colors version="13">',
        "\n".join("\t\t" + ln.strip() for ln in TEMPLATE["gridlines"].splitlines() if ln.strip()),
        "\t\t<system_colors_enabled />",
        f"\t\t<system_colors {attrs(sysc)} />",
        f"\t\t<named_color_bools {attrs(TEMPLATE['named_color_bools'])} />",
        f"\t\t<named_dwords {attrs(TEMPLATE['named_dwords'])} />",
        f"\t\t<named_colors {attrs(named)} />",
        "\t</colors>",
        "</opus_theme_nc>",
        "",
    ])


def preview():
    img = Image.open(theme.still()).convert("RGB").resize((960, 540), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):                                           # one .dlt per theme; drop older names
        if f.lower().endswith(".dlt"):
            os.remove(os.path.join(OUT, f))
    path = os.path.join(OUT, f"{theme.NAME}.dlt")
    xml = theme_xml()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo("Images/"), b"")
        z.writestr("preview.jpg", preview())
        z.writestr("theme.xml", b"\xef\xbb\xbf" + xml.encode("utf-8"))
    named = dict(re.findall(r'(\w+)="([^"]*)"', xml.split("<named_colors", 1)[1]))
    json.dump({"name": theme.NAME, "file": os.path.basename(path), "check": {"fd_background_source": named["fd_background_source"]}},
              open(os.path.join(OUT, "opus.json"), "w"), indent=1)      # Setup-Theme: is it applied already?
    print(f"{len(TEMPLATE['named_colors'])} colours; accent {P.hexs(P.GREEN)}")
    print("Opus theme at", path)


if __name__ == "__main__":
    main()
