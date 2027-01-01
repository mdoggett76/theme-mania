"""Which theme the engine is building, and where its files go.

Every engine tool builds the theme named by the THEME environment variable (a folder under themes\\):

    $env:THEME = 'reactor'; python engine\\generate.py

Each theme folder holds theme.py (name, palette and every theme-specific colour) and may hold its own design
modules (rules.py, sounds.py, backdrop.py) that replace the engine's for things that are designed, not recoloured.

    python engine\\theme.py export     writes build\\<theme>\\theme.json for the PowerShell scripts, and palette.json for
                                     the build steps that are C# (app\\ThemeMania.Builder)
    python engine\\theme.py palette    writes palette.json only
    python engine\\theme.py list       lists the themes
"""
import importlib.util
import json
import os
import sys

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)
THEMES = os.path.join(LIB, "themes")
SHARED = os.path.join(LIB, "shared")
TEMPLATE = os.path.join(SHARED, "template_backup")      # SkinStudio template every skin is built on
TEMPLATE_NAME = "Reactor"                               # the name SkinStudio gave the template's files
ICON_SRC = os.environ.get("THEME_ICON_SRC") or os.path.join(SHARED, "icons")   # extracted app icons (src\) + shortcuts.json
PUBLIC_DOCS = r"C:\Users\Public\Documents"


def available():
    return sorted(d for d in os.listdir(THEMES) if os.path.isfile(os.path.join(THEMES, d, "theme.py")))


def _load(path, modname):
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SLUG = os.environ.get("THEME", "").strip().lower()
if __name__ == "__main__" and sys.argv[1:2] == ["list"]:
    print("\n".join(available()))
    sys.exit(0)
if not SLUG or not os.path.isfile(os.path.join(THEMES, SLUG, "theme.py")):
    sys.exit(f"Set THEME to one of: {', '.join(available())}   e.g.  $env:THEME = 'reactor'"
             + (f"   (no theme called '{SLUG}')" if SLUG else ""))

DIR = os.path.join(THEMES, SLUG)
T = _load(os.path.join(DIR, "theme.py"), f"theme_{SLUG}")
NAME = T.NAME                                   # display name, also the installed folder / scheme name
AUTHOR = T.AUTHOR
BUILD = os.path.join(LIB, "build", SLUG)
LAUNCHBOX = os.environ.get("THEME_LAUNCHBOX", r"D:\LaunchBox")
STEAM = os.environ.get("THEME_STEAM", r"D:\Steam")
# One icon folder for every theme: shortcuts, desktop.ini files and registry entries point here, so switching
# theme only swaps the .ico files inside it (Setup-Theme.ps1 does that).
ICONS_INSTALL = os.path.join(PUBLIC_DOCS, "Theme Icons")
SOUNDS_INSTALL = os.path.join(PUBLIC_DOCS, f"{NAME} Sounds")
BACKDROP_FILE = f"{NAME} Backdrop.mp4"


def build(*parts):
    """Path inside this theme's build folder."""
    return os.path.join(BUILD, *parts)


def still():
    """The backdrop still the app themes use for backgrounds and splash images."""
    return build("backdrop", getattr(T, "BACKDROP_STILL", "still_0225.png"))


def module(name):
    """The theme's own design module (e.g. 'rules'), or None if the theme has none."""
    p = os.path.join(DIR, name + ".py")
    return _load(p, f"theme_{SLUG}_{name}") if os.path.isfile(p) else None


def _lum(c):
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def fences_style():
    """Rule (16 Dec 2026, all themes): the Fences colours follow the taskbar's gradient (GREEN at the left end ->
    GRAD_END at the right end, the same in every theme). Left third of the screen = the taskbar's left colour, right
    third = its right colour, middle third = the colour halfway along the gradient. Each fence's background is a dark
    tint of its colour. A title too dark to read on its background (under 4:1) is lifted towards white just enough.
    The theme's FENCES gives only the style (outline, darken_titlebars, corner_radius)."""
    F = dict(getattr(T, "FENCES", None) or {})
    if not F:
        return None
    for k in ("background", "title", "middle", "right"):
        F.pop(k, None)
    left, right = tuple(T.GREEN), tuple(getattr(T, "GRAD_END", T.RED))     # as palette.py: no GRAD_END -> RED
    out = dict(F)
    for pos, c in (("left", left), ("middle", _mix(left, right, 0.5)), ("right", right)):
        bg = _mix(T.BG_0, c, 0.16)
        title, t = c, 0.0
        while contrast(title, bg) < 4.0 and t < 1.0:
            t += 0.02
            title = _mix(c, (255, 255, 255), t)
        if t:
            print(f"Fences {pos}: {c} lifted to {title} to read on its background ({contrast(title, bg):.1f}:1)")
        d = dict(background=list(bg), title=list(title))
        if pos == "left":
            out.update(d)
        else:
            out[pos] = d
    return out


def export():
    """Facts the PowerShell scripts need, as build\\<theme>\\theme.json."""
    info = {
        "slug": SLUG, "name": NAME, "author": AUTHOR,
        "build": BUILD, "iconsInstall": ICONS_INSTALL, "soundsInstall": SOUNDS_INSTALL,
        "backdropFile": BACKDROP_FILE,
        "accentShades": [list(c) for c in T.ACCENT_SHADES],
        "accentPaletteTail": list(T.ACCENT_PALETTE_TAIL),
        "fences": getattr(T, "FENCES_NOTES", ""),
        "fencesStyle": fences_style(),
        "skinFile": NAME + ".uis",
        # Start11's Start menu: highlight = the skin's selection colour, edge line = the primary accent, chamfered
        # corners, 50% solid, wallpaper behind it (set by the WindowBlinds part of Setup-Theme.ps1; a theme can
        # override any of these with START11 = dict(...))
        "start11": dict(dict(highlight=list(T.SKIN_SELECTION), edge=list(T.GREEN), shape="chamfered", solid=50,
                             wallpaper=True), **getattr(T, "START11", {})),
        "credits": {"note": getattr(T, "CREDITS_NOTE", ""), "licenceUrl": getattr(T, "CREDITS_LICENCE_URL", ""),
                    "items": getattr(T, "CREDITS", [])},
        "ui": {k: list(getattr(T, v)) for k, v in (("bg", "BG_0"), ("panel", "BG_1"), ("raised", "BG_3"), ("line", "LINE"),
                                                   ("accent", "GREEN"), ("accentHi", "GREEN_HI"), ("text", "TEXT"),
                                                   ("dim", "TEXT_2"), ("warn", "WARN"), ("alert", "RED_HI"))},
    }
    os.makedirs(BUILD, exist_ok=True)
    p = build("theme.json")
    json.dump(info, open(p, "w", encoding="utf-8"), indent=2)
    print("wrote", p)
    export_palette()


PALETTE_FORMAT = 1                              # Palette.Format in app\\ThemeMania.Builder


def export_palette():
    """Every name and colour of the theme, as the engine's tools see them (palette.py), as build\\<theme>\\palette.json."""
    sys.path.insert(0, ENGINE)
    import palette
    values = {k: v for k, v in vars(palette).items() if k.isupper() and isinstance(v, (str, int, float, bool, list, tuple, dict))}
    os.makedirs(BUILD, exist_ok=True)
    p = build("palette.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"format": PALETTE_FORMAT, "slug": SLUG, "values": values}, f, indent=1)
    print("wrote", p)


if __name__ == "__main__":
    export_palette() if sys.argv[1:2] == ["palette"] else export()
