"""Theme Mania's theme maker: everything the theme creator does that is not a window.

A user-made theme starts from five "seed" colours and a backdrop:

    seeds     surface (the dark window colour), primary (the main accent), secondary (the other end of the
              gradient), alert (the close button) and text, each as "#RRGGBB"
    backdrop  the user's own video, their own picture, or a picture with gentle motion added

    seeds_from_picture(path)            a tasteful set of seeds taken from a picture
    seeds_from_ai(description, ...)     a set proposed by the AI engine the user chose (installer/ai_engine.py)
    expand(seeds)                       every colour a theme needs, corrected so the theme is always readable
    create_theme(name, seeds, backdrop) writes the theme's definition; returns its slug
    build_theme(slug)                   builds it (every step of Build-Theme.ps1); it then shows in the app's list
    list_user_themes(), delete_theme(slug), export_theme(slug, file), import_theme(file)

Where user themes live: in the library, beside the built-in ones, as themes\\<slug>\\ with a user_theme.json that
marks them as user-made, and build\\<slug>\\ for what the build makes. The whole engine, Setup-Theme.ps1 and the
app's theme list already look there, so nothing else has to learn a second place. An app update keeps them: Setup
only adds and replaces the files it carries and never deletes others. Every user slug starts with "my-", which no
built-in theme uses, so a theme added by a later update can never land on top of a user's.

    themes\\my-<name>\\user_theme.json   the definition: name, description, seeds, backdrop choice (re-editable)
    themes\\my-<name>\\source\\          a copy of the picture or video the backdrop is made from
    themes\\my-<name>\\theme.py          generated from the seeds (never edited by hand, never taken from an import)
    themes\\my-<name>\\backdrop.py, sounds.py   two small fixed files the build calls

For testing:

    python -I installer/theme_maker.py seeds <picture> [--expand]
    python -I installer/theme_maker.py new --name "My Theme" --from-picture <p> [--effects drift,snow] [--build]
    python -I installer/theme_maker.py build <slug> [--only skin,cursor] [--render]
    python -I installer/theme_maker.py list | delete <slug> | export <slug> <file> | import <file>
    python -I installer/theme_maker.py check <slug>          the contrast table of a theme's colours
"""
import colorsys
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)


def _find_library():
    """The folder holding Setup-Theme.ps1, themes\\ and build\\: the one the app names (THEME_MANIA_LIBRARY; the
    installed app's library is not beside the program), beside the packaged engine, or this repository."""
    named = os.environ.get("THEME_MANIA_LIBRARY")
    if named and os.path.exists(os.path.join(named, "Setup-Theme.ps1")):
        return named
    if FROZEN:
        exe = os.path.dirname(sys.executable)
        for base in (exe, os.path.dirname(exe), os.path.join(exe, "library")):
            if os.path.exists(os.path.join(base, "Setup-Theme.ps1")):
                return base
    return os.path.dirname(HERE)


LIB = _find_library()
THEMES = os.path.join(LIB, "themes")
BUILD = os.path.join(LIB, "build")
ENGINE = os.path.join(LIB, "engine")

MARKER = "user_theme.json"           # its presence in themes\<slug>\ is what makes a theme a user theme
PREFIX = "my-"                       # every user slug starts with this; no built-in theme does
FORMAT = 1
SEED_NAMES = ("surface", "primary", "secondary", "alert", "text")
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
VIDEO_TYPES = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv")
EFFECTS = ("twinkle", "drift", "shimmer", "clouds", "fog", "rain", "snow", "embers")    # as engine\motion.py
SIZE = (2560, 1440)                  # what the library's backdrops are: H.264 mp4, 2560x1440, 30 frames a second
FPS = 30
STILL = "still_0000.png"             # the backdrop still the skins and app themes use
DEFAULT_SOUNDS = "reactor"           # the built-in sound design a user theme borrows (clean, neutral tones)
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
W, K = (255, 255, 255), (0, 0, 0)


class ThemeError(Exception):
    """Something the user can put right, said in plain English (a bad name, a missing picture, no ffmpeg ...)."""


class BuildError(ThemeError):
    """A build step failed. `step` is its id and `output` the last lines it printed."""

    def __init__(self, step, output):
        super().__init__(f"The '{step}' step of the build failed.\n{output}".strip())
        self.step, self.output = step, output


# ====================================================================== colours
def rgb(c):
    """'#1A2B3C', '1a2b3c', '#abc' or a 3-number list -> (r, g, b). Raises ValueError for anything else."""
    if isinstance(c, str):
        s = c.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if not re.fullmatch(r"[0-9A-Fa-f]{6}", s):
            raise ValueError(f"'{c}' is not a colour (expected six digits such as #1A2B3C)")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        return tuple(max(0, min(255, int(round(float(v))))) for v in c[:3])
    raise ValueError(f"{c!r} is not a colour")


def hexs(c):
    return "#%02X%02X%02X" % tuple(c[:3])


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def lum(c):
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hsv(c):
    """(hue in degrees, saturation 0-1, value 0-1)"""
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c[:3]))
    return h * 360, s, v


def from_hsv(h, s, v):
    return tuple(round(x * 255) for x in colorsys.hsv_to_rgb((h % 360) / 360, max(0, min(1, s)), max(0, min(1, v))))


def hue_gap(a, b):
    """degrees between two hues, 0-180"""
    d = abs(a - b) % 360
    return min(d, 360 - d)


def lift_to(c, bg, need, towards=W):
    """c made lighter only as far as it takes to reach `need`:1 against bg: first brighter with its hue and
    strength kept, and only then paler (towards white)"""
    if contrast(c, bg) >= need:
        return c
    h, s, v = hsv(c)
    for i in range(1, 26):
        out = from_hsv(h, s, v + (1 - v) * i / 25)
        if contrast(out, bg) >= need:
            return out
    full = from_hsv(h, s, 1)
    for i in range(1, 51):
        out = mix(full, towards, i / 50)
        if contrast(out, bg) >= need:
            return out
    return tuple(towards)


def to_lum(c, target):
    """c made darker or lighter, hue kept, until its luminance is `target` (0 = black, 1 = white)"""
    c = tuple(max(1, v) for v in c[:3]) if max(c[:3]) == 0 else tuple(c[:3])
    lo, hi = 0.0, 255.0 / max(c)
    for _ in range(24):
        k = (lo + hi) / 2
        if lum(tuple(v * k for v in c)) < target:
            lo = k
        else:
            hi = k
    return tuple(min(255, round(v * hi)) for v in c)


def colour_word(c):
    """a plain word for a colour, for tags: 'blue', 'orange', 'white' ..."""
    h, s, v = hsv(c)
    if s < 0.16:
        return "white" if v > 0.75 else "grey" if v > 0.25 else "black"
    for top, word in ((15, "red"), (42, "orange"), (68, "yellow"), (165, "green"), (195, "teal"), (255, "blue"),
                      (290, "purple"), (340, "pink"), (361, "red")):
        if h < top:
            return word
    return "red"


# ====================================================================== seeds
DEFAULT_SEEDS = dict(surface="#0C131D", primary="#56CEF6", secondary="#1C4CC4", alert="#EC4848", text="#F2F8FF")


def clean_seeds(seeds, notes=None):
    """The five seed colours as '#RRGGBB' strings. A missing or unreadable one is worked out from the others
    (and said in notes). Extra keys are dropped."""
    notes = notes if notes is not None else []
    got = {}
    for k in SEED_NAMES:
        v = (seeds or {}).get(k)
        if v in (None, ""):
            continue
        try:
            got[k] = rgb(v)
        except ValueError:
            notes.append(f"The {k} colour ({v}) could not be read, so one was chosen to fit the others.")
    if "primary" not in got:
        got["primary"] = rgb(DEFAULT_SEEDS["primary"])
        if seeds:
            notes.append("No primary colour was given, so a glacier blue was used.")
    p = got["primary"]
    ph, ps, pv = hsv(p)
    if "surface" not in got:
        got["surface"] = to_lum(from_hsv(ph, 0.5 if ps > 0.16 else 0.0, 0.5), SURFACE_PICK)
    if "secondary" not in got:
        got["secondary"] = lift_to(_second_colour(p, hsv(got["surface"])[0] if hsv(got["surface"])[1] > 0.1 else None),
                                   got["surface"], 2.4)
    if "alert" not in got:
        got["alert"] = _alert_colour(p, got["secondary"])
    if "text" not in got:
        got["text"] = from_hsv(hsv(got["surface"])[0], 0.04, 1.0)
    return {k: hexs(got[k]) for k in SEED_NAMES}


def _second_colour(primary, towards_hue=None):
    """A gradient end for a primary with no second hue to hand: a neighbouring hue, deeper and richer (as Glacial's
    cyan runs to deep blue). It leans towards the surface's hue when that is on one side."""
    h, s, v = hsv(primary)
    if s < 0.16:                                        # a white or grey primary: a clear mid blue beside it
        return from_hsv(towards_hue if towards_hue is not None else 218, 0.78, 0.82)
    step = 38
    if towards_hue is not None and hue_gap(h, towards_hue) > 8:
        step = 38 if ((towards_hue - h) % 360) < 180 else -38
    elif 60 <= h < 200:                                 # greens and cyans deepen towards blue, the rest towards red
        step = 38
    else:
        step = -38 if h < 60 or h >= 300 else 38
    return from_hsv(h + step, min(0.9, s + 0.15), 0.78)


def _alert_colour(primary, secondary):
    """The close-button colour: a clear red, unless the theme's own accents are already red or orange, where red
    would vanish among them; then a pale tint of the primary (as Glacial's ice-white close)."""
    reddish = [c for c in (primary, secondary) if hsv(c)[1] > 0.3 and (hsv(c)[0] < 32 or hsv(c)[0] > 328)]
    if not reddish:
        return rgb("#EC4848")
    return from_hsv(hsv(primary)[0], 0.10, 0.98)


def seeds_from_picture(path):
    """A dark-theme set of seeds from a picture (Pillow only).

    surface    the hue of the picture's darker half, taken down to a dark window colour
    primary    its most vivid colour, brightened into an accent
    secondary  a second vivid colour of a clearly different hue (else a deeper neighbour of the primary)
    alert      the picture's own red if it has one to spare, else a clear red (a pale tint when the accents are red)
    text       near white with a trace of the surface's hue

    Returns the five colours as '#RRGGBB' plus 'tags' (colour words) and 'notes' (what was done, in plain English).
    """
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise ThemeError(f"That picture could not be opened ({os.path.basename(str(path))}): {e}") from None
    im.thumbnail((220, 220))
    q = im.quantize(colors=40, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    total = im.width * im.height
    clusters = sorted(((n / total, tuple(pal[i * 3:i * 3 + 3])) for n, i in q.getcolors()), key=lambda x: lum(x[1]))
    notes = []

    # the darker half of the picture, averaged: the hue its shadows have
    mass, acc = 0.0, [0.0, 0.0, 0.0]
    for frac, c in clusters:
        take = min(frac, 0.5 - mass)
        if take <= 0:
            break
        acc = [a + v * take for a, v in zip(acc, c)]
        mass += take
    dark = tuple(a / mass for a in acc) if mass else (20, 24, 30)
    dh, ds, _ = hsv(dark)
    surface = to_lum(from_hsv(dh, min(0.62, ds * 0.9), 0.5), SURFACE_PICK)

    def vivid(c):                                       # how colourful: 0 for greys, 1 for a pure bright colour
        return (max(c) - min(c)) / 255

    def score(frac, c):                                 # colourful first, with a little weight for how much there is
        return vivid(c) * frac ** 0.25

    seen = [(f, c) for f, c in clusters if f >= 0.004]
    best = max(seen, key=lambda x: score(*x))
    top = vivid(best[1])
    bh, bs, bv = hsv(best[1])
    if top < 0.14:                                      # a black-and-white or very muted picture
        base_h = dh if ds > 0.05 else 212
        primary = from_hsv(base_h, 0.30, 0.94)
        notes.append("The picture has very little colour, so a soft tint was chosen for the accents.")
    else:
        primary = from_hsv(bh, max(0.45, min(0.95, bs)), max(0.9, bv))
    ph = hsv(primary)[0]

    others = [(f, c) for f, c in seen if vivid(c) >= max(0.14, 0.4 * top) and hue_gap(hsv(c)[0], ph) >= 35]
    if others and top >= 0.14:
        h2, s2, v2 = hsv(max(others, key=lambda x: score(*x))[1])
        secondary = from_hsv(h2, max(0.5, min(0.9, s2)), max(0.66, min(0.9, v2)))
    else:
        secondary = _second_colour(primary, dh if ds > 0.1 else None)
    secondary = lift_to(secondary, surface, 2.4)          # deep is fine, lost in the surface is not
    sh = hsv(secondary)[0]

    def is_red(h):
        return h < 22 or h > 340

    reds = [(f, c) for f, c in seen if is_red(hsv(c)[0]) and vivid(c) >= 0.3]
    if reds and not is_red(ph) and not is_red(sh) and hsv(primary)[1] > 0.3:
        h3, s3, v3 = hsv(max(reds, key=lambda x: score(*x))[1])
        alert = from_hsv(h3, max(0.68, s3), max(0.92, v3))
    else:
        alert = _alert_colour(primary, secondary)
    text = from_hsv(dh, 0.04, 1.0)
    tags = ["dark"]
    for c in (primary, secondary, alert):
        w = colour_word(c)
        if w not in tags:
            tags.append(w)
    out = {k: hexs(v) for k, v in zip(SEED_NAMES, (surface, primary, secondary, alert, text))}
    out["tags"] = tags + ["custom"]
    out["notes"] = notes
    return out


# ---------------------------------------------------------------------- the AI
AI_SYSTEM = """You are the colour designer inside the theme creator of Theme Mania, a Windows app that builds a whole desktop theme (window frames, taskbar, Start menu, cursor, icons, browser and file-manager colours) from five colours.
The user describes the look they want in plain words, sometimes with a picture; you answer with JSON only, matching the schema.

The five colours, each a six digit code such as "#1A2B3C":
- surface: the colour of window frames, menus and the taskbar. It MUST be dark (themes are dark only): a deep, quiet shade whose brightest channel is between 14 and 34 out of 255, usually tinted with the theme's mood (navy, maroon, forest, charcoal). Lighter and darker surfaces are worked out from it.
- primary: the main accent: highlights, the Start button, title text, the left end of the taskbar's gradient. Bright and clear, so that it stands out on the surface (at least 4.5 to 1). It may be near white for an icy or snowy theme.
- secondary: the other end of the gradient, also used for selections and the Windows accent colour. A clearly different colour from primary, or a much deeper shade of a neighbouring hue; it may be darker than primary but must not be near black.
- alert: the close button and warnings of failure. Usually a clear red; when primary or secondary is already red or orange, choose a colour that stands apart from them instead (a pale near-white tint or a strong violet, for example).
- text: the main text on the surface: near white, at most faintly tinted. Dimmer text shades are worked out from it.

Also answer:
- description: one sentence for the theme list, in plain English, such as "Thunderstorm theme in dark blues and purples with bright lightning-yellow highlights." No colour codes.
- tags: three to six single lower-case words for the theme list: always "dark", then the main colour words (blue, purple, yellow ...) and one or two subject words (nature, space, city, retro ...).
- summary: one or two short sentences telling the user what you chose or changed, without colour codes.

The app checks every colour afterwards and corrects any that would make text hard to read, so keep to the mood rather than playing safe with greys.
If the user asks for something that is not a colour (pictures, fonts, sounds, layout), do what you can with the colours and say so in the summary."""

AI_FIRST = """
This is a new theme: give all five colours, the description and the tags. Never answer null."""

AI_FOLLOW_UP = """
The user is adjusting a theme they already have. Change ONLY what the request asks for or clearly implies ("a bit darker" changes surface; "warmer accents" changes primary and secondary). For every colour you leave alone answer null. Answer null for description unless the request changes what the theme is about, and an empty tags list to keep the tags.

THE THEME NOW:
surface {surface}, primary {primary}, secondary {secondary}, alert {alert}, text {text}
description: {description}
tags: {tags}"""


def ai_schema():
    """the JSON schema of the AI's answer (colours are "#RRGGBB" strings, or null for "leave it as it is")"""
    def colour(what):
        return {"type": ["string", "null"], "description": f'{what}, as "#RRGGBB"; null to leave it unchanged'}
    props = {
        "summary": {"type": "string", "description": "what was chosen or changed, one or two short sentences"},
        "surface": colour("the dark window colour"),
        "primary": colour("the main accent"),
        "secondary": colour("the other end of the gradient"),
        "alert": colour("the close-button colour"),
        "text": colour("the main text colour"),
        "description": {"type": ["string", "null"], "description": "one sentence for the theme list"},
        "tags": {"type": "array", "items": {"type": "string"}, "description": "three to six lower-case words"},
    }
    return {"type": "object", "additionalProperties": False, "properties": props, "required": list(props)}


def _picture_png(path, side=768):
    """the picture as PNG bytes, small enough to send"""
    import io
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _clean_tags(tags, limit=6):
    out = []
    for t in tags if isinstance(tags, (list, tuple)) else []:
        t = re.sub(r"[^a-z0-9-]", "", str(t).lower())[:20]
        if t and t not in out:
            out.append(t)
    return out[:limit]


def _one_line(text, limit=200):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def seeds_from_ai(description, picture=None, previous=None, settings=None, *, ask=None):
    """Asks the AI engine the user chose for the five seed colours, a one-line description and tags.

    description  what the user typed: the look they want, or a follow-up such as "a bit darker"
    picture      a picture for the AI to look at too (a path), if any
    previous     the result of an earlier call (or any dict with the five colours): the AI is then told to change
                 only what was asked, and everything it leaves alone is kept from here
    settings     an ai_engine.Settings, when not the user's saved ones
    ask          stands in for ai_engine.ask_json (for tests)

    Returns the five colours as '#RRGGBB', 'description', 'tags', 'summary' (what the AI says it did), 'notes'
    (anything put right here) and 'history' (the requests so far; pass the whole result back as `previous`).
    Raises ai_engine.AiError, in plain English, when the engine cannot answer.
    """
    request = _one_line(description, 2000)
    if not request and not picture:
        raise ThemeError("Describe the look you want, or choose a picture for the AI to look at.")
    if ask is None:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import ai_engine
        ask = ai_engine.ask_json
    notes = []
    before = clean_seeds(previous) if previous else None
    system = AI_SYSTEM
    if before:
        system += AI_FOLLOW_UP.format(description=_one_line(previous.get("description")) or "(none yet)",
                                      tags=", ".join(_clean_tags(previous.get("tags"))) or "(none yet)", **before)
        turns = [t for t in previous.get("history") or [] if isinstance(t, dict)][-6:]
        if turns:
            system += "\n\nEARLIER IN THIS SESSION (already applied; the theme above is the result):\n" + "\n".join(
                f'- The user asked: "{_one_line(t.get("request"), 300)}". You answered: {_one_line(t.get("summary"), 300)}'
                for t in turns)
    else:
        system += AI_FIRST
    user = request or "Design a theme that suits this picture."
    if picture:
        user += "\n\nThe attached picture will be the theme's wallpaper: choose colours that belong with it."
    kw = dict(temperature=0.4, image_png=_picture_png(picture) if picture else None)
    if settings is not None:
        kw["settings"] = settings
    answer = ask(system, user, ai_schema(), **kw)
    if not isinstance(answer, dict):
        raise ThemeError("The AI's answer wasn't understood. Try again, or word it another way.")

    got = dict(before or {})
    for k in SEED_NAMES:
        v = answer.get(k)
        if v in (None, "", "keep", "null"):
            continue
        try:
            got[k] = hexs(rgb(v))
        except ValueError:
            notes.append(f"The AI's {k} colour ({_one_line(v, 30)}) wasn't a colour, so "
                         + ("the earlier one was kept." if before else "one was chosen to fit the others."))
    if not before and not any(k in got for k in SEED_NAMES):
        raise ThemeError("The AI gave no colours. Try again, or word it another way.")
    out = clean_seeds(got, notes)
    desc = _one_line(answer.get("description"))
    out["description"] = desc or (_one_line(previous.get("description")) if previous else "")
    out["tags"] = _clean_tags(answer.get("tags")) or (_clean_tags(previous.get("tags")) if previous else []) or ["dark", "custom"]
    if "dark" not in out["tags"]:
        out["tags"].insert(0, "dark")
    out["summary"] = _one_line(answer.get("summary"), 400)
    out["notes"] = notes
    out["history"] = ([t for t in (previous or {}).get("history") or [] if isinstance(t, dict)]
                      + [dict(request=user if not request else request, summary=out["summary"])])[-12:]
    return out


# ====================================================================== expand: seeds -> the whole palette
class Palette(dict):
    """Every colour and setting a theme.py needs, by its palette name. `notes` says, in plain English, what had to
    be corrected; `seeds` are the five seeds as they ended up after correction."""
    notes = ()
    seeds = None


TINT_EDGE, TINT_FAR = 34, 10         # strength of the gradient wash on the title bar and taskbar (alpha 0-255)
SURFACE_LUM = (0.0035, 0.0100)       # how dark the window colour must be (luminance; the built-in themes: 0.004-0.010)
SURFACE_PICK = 0.0062                # the luminance given to a window colour taken from a picture
SURFACE_STEPS = (0.5, 1.0, 1.75, 3.7, 6.6)      # BG_0..BG_4: luminance as multiples of the window colour's (as built in)


def _bars(p):
    """The lightest backgrounds text can meet on the bars: the title bar and the taskbar with the gradient wash at
    its strongest (and, for the taskbar, a white window showing through it), as engine\\check_contrast.py measures."""
    wash = max((p["GREEN"], p["GRAD_END"]), key=lum)
    t = p["TINT_EDGE"] / 255
    return (mix(p["BG_2"], wash, t), mix(mix(W, p["BG_0"], 238 / 255), wash, t))


def _text_on(c, need, lo_mix):
    """Text for an accent plate and its pressed (darker) state. Tries dark text and white text, and a gentler
    pressed shade, and lightens the accent itself only when nothing else reaches `need`:1 on both states.
    Returns (accent, pressed shade, text colour, how much the accent was lightened 0-1)."""
    for t in [i / 25 for i in range(26)]:
        a = mix(c, W, t) if t else c
        for m in (lo_mix, lo_mix * 0.75, lo_mix * 0.5):
            lo = mix(a, K, m)
            for ink in (mix(a, K, 0.88), W, K):
                if contrast(ink, a) >= need and contrast(ink, lo) >= need:
                    return a, lo, ink, t
    return W, mix(W, K, lo_mix * 0.5), K, 1.0


def expand(seeds):
    """The five seeds -> every palette name a theme.py needs (a Palette, which is a dict).

    The colours are derived the way the version-2 built-in themes were (build\\_v2\\make_theme_defs.py), then
    corrected so the theme is always usable: surfaces are kept dark (the engine makes dark themes only), text pairs
    are brought to 4.5:1 and interface pairs to 3:1, using the same pairs as engine\\palette.py and
    engine\\check_contrast.py. Whatever was changed is said in `.notes`.
    """
    notes = []
    s = {k: rgb(v) for k, v in clean_seeds(seeds, notes).items()}

    # ---- surfaces: dark, and five even steps
    h, sat, v = hsv(s["surface"])
    L = lum(s["surface"])
    if L > SURFACE_LUM[1] * 2.5:                          # a small trim is not worth a remark
        notes.append("The surface colour was too light: Theme Mania makes dark themes only, so it was darkened "
                     "and its hue kept.")
    elif L < SURFACE_LUM[0] * 0.5:
        notes.append("The surface colour was almost black, so it was lifted a little to leave room for the darker "
                     "and lighter surfaces around it.")
    if sat > 0.85:
        notes.append("The surface colour was very strong, so it was made a little quieter.")
    L = min(max(L, SURFACE_LUM[0]), SURFACE_LUM[1])
    tone = from_hsv(h, min(sat, 0.75), max(v, 0.2))        # the hue to keep, bright enough to measure
    s["surface"] = to_lum(tone, L)
    bg = [to_lum(tone, L * k) for k in SURFACE_STEPS]
    line = to_lum(from_hsv(h, min(sat, 0.75) * 0.8, max(v, 0.2)), 2.6 * (L + 0.05) - 0.05)    # 2.6:1 on the frame

    p = Palette(BG_0=bg[0], BG_1=bg[1], BG_2=bg[2], BG_3=bg[3], BG_4=bg[4], LINE=line, LINE_DIM=mix(line, bg[1], 0.55),
                TINT_EDGE=TINT_EDGE, TINT_FAR=TINT_FAR)

    # ---- primary: must read as an accent and as title text on the surfaces
    g = lift_to(s["primary"], bg[2], 4.5)
    if g != s["primary"]:
        notes.append("The primary colour was too dark to stand out on the surfaces, so it was lightened.")
    g, g_lo, on_g, t = _text_on(g, 4.5, 0.26)
    if t:
        notes.append("The primary colour was lightened slightly so that text on highlighted buttons is readable.")
    s["primary"] = g

    # ---- secondary: the gradient's other end; may be deep, but not lost in the surfaces
    ge = s["secondary"]
    if hue_gap(hsv(ge)[0], hsv(g)[0]) < 12 and abs(hsv(ge)[2] - hsv(g)[2]) < 0.15 and abs(hsv(ge)[1] - hsv(g)[1]) < 0.2:
        ge = _second_colour(g, h if sat > 0.1 else None)
        notes.append("The secondary colour was almost the same as the primary, so a deeper neighbouring colour "
                     "was used to give the gradient somewhere to go.")
    ge2 = lift_to(ge, bg[1], 2.3)
    if ge2 != ge:
        notes.append("The secondary colour was too dark to show on the surfaces, so it was lightened.")
    s["secondary"] = ge = ge2

    # ---- alert: the close button; its glyph is an interface mark (3:1)
    r = lift_to(s["alert"], bg[2], 3.0)
    r, r_lo, on_r, t2 = _text_on(r, 3.0, 0.28)
    if r != s["alert"]:
        notes.append("The alert colour was lightened so that the close button shows clearly.")
    s["alert"] = r

    p.update(GREEN=g, GREEN_HI=mix(g, W, 0.42), GREEN_LO=g_lo, GRAD_END=ge, GRAD_END_HI=mix(ge, W, 0.3),
             GRAD_END_LO=mix(ge, K, 0.32), RED=r, RED_HI=mix(r, W, 0.3), RED_LO=r_lo, CAP_GREEN=mix(g, W, 0.25),
             CAP_RED=mix(r, W, 0.2), TEXT_ON_GREEN=on_g, TEXT_ON_RED=on_r)
    title_bar, taskbar = _bars(p)

    # ---- text: light, and readable on every surface and on both bars at their lightest
    text = s["text"]
    for back in (bg[3], title_bar, taskbar):
        text = lift_to(text, back, 7.0)
    if text != s["text"]:
        notes.append("The text colour was not light enough to read easily on the surfaces, so it was lightened.")
    s["text"] = text
    ui = mix(text, bg[1], 0.09)

    def dimmed(amount, backs, need):                     # text mixed into the raised surface, as far as stays readable
        m = amount
        while m > 0 and any(contrast(mix(text, bg[3], m), b) < need for b in backs):
            m -= 0.01
        return mix(text, bg[3], max(0.0, m))

    text_2 = dimmed(0.38, (bg[1], bg[2], title_bar, taskbar), 4.7)
    text_inactive = dimmed(0.55, (bg[2], title_bar), 4.7)
    title_text = lift_to(mix(g, W, 0.25), title_bar, 4.7)

    # ---- selection: a deep shade of the secondary (or of the primary when the secondary has no colour)
    base = ge if hsv(ge)[1] >= 0.3 else g if hsv(g)[1] >= 0.3 else mix(bg[4], g, 0.4)
    bh, bs, bv = hsv(base)
    sel = from_hsv(bh, max(bs, 0.6) if bs >= 0.3 else bs, min(bv, 0.62))
    while contrast(text, sel) < 4.6 and max(sel) > 8:
        sel = mix(sel, K, 0.04)
    while contrast(sel, bg[2]) < 1.35 and contrast(text, mix(sel, W, 0.04)) >= 4.6:
        sel = mix(sel, W, 0.04)
    accent = from_hsv(bh, bs, min(bv, 0.76))             # the Windows accent colour and its seven shades
    a_lo = mix(accent, K, 0.32)

    p.update(TITLE_TEXT=title_text, TITLE_TEXT_INACTIVE=lift_to(mix(ui, bg[2], 0.45), bg[2], 3.2), UI_TEXT=ui,
             SKIN_SELECTION=sel, ACCENT=accent, WARN=(255, 186, 60), WARN_LO=(200, 130, 20),
             CAPTION_STYLE="plate", TEXT=text, TEXT_2=text_2, TEXT_INACTIVE=text_inactive,
             TEXT_DISABLED=mix(text, bg[2], 0.72), SKIN_DISABLED_TEXT=mix(text, bg[2], 0.58),
             SCROLL_THUMB=mix(line, W, 0.08), PROGRESS_SHEEN=mix(g, W, 0.8), PREVIEW_BG=mix(bg[0], K, 0.3),
             CURSOR_FILL=bg[3],
             ACCENT_SHADES=[mix(accent, W, 0.45), mix(accent, W, 0.2), accent, a_lo, mix(a_lo, bg[0], 0.5),
                            mix(a_lo, bg[0], 0.7), mix(a_lo, bg[0], 0.88)],
             ACCENT_PALETTE_TAIL=(0x88, 0x17, 0x98, 0))

    # ---- icon recolour: icons' warm colours go to the warmer of the two accents, their cool colours to the other
    def warmth(c):                                       # 0 = as warm as it gets (orange), 180 = as cool
        return hue_gap(hsv(c)[0], 35)
    two = [c for c in (g, ge) if hsv(c)[1] >= 0.2] or [g]
    if len(two) == 1:                                    # one coloured accent: the alert colour is the other end
        two.append(r if hsv(r)[1] >= 0.2 and hue_gap(hsv(r)[0], hsv(two[0])[0]) > 20 else two[0])
    warm, cool = sorted(two, key=warmth)
    wh, ch = round(hsv(warm)[0]), round(hsv(cool)[0])
    p.update(RECOLOR_WARM_HUE=wh, RECOLOR_COOL_HUE=ch,
             RECOLOR_COOL_SAT=round(min(0.95, max(0.5, hsv(cool)[1])), 2), RECOLOR_SPLIT_HUE=180,
             RECOLOR_DIRECTION=1 if (ch - wh) % 360 <= 180 else -1)

    # ---- app themes
    mean = sum(bg[1]) / 3 or 1
    tint = tuple(round(min(1.25, max(0.8, 1 + 0.45 * (x / mean - 1))), 2) for x in bg[1])
    p.update(EDGE_INACTIVE_LINE=mix(line, W, 0.15), EDGE_BUTTON_TINT=list(tint),
             WT_SCHEME={"selectionBackground": hexs(sel), "brightBlack": hexs(mix(line, bg[4], 0.3)),
                        "green": "#5CD68A", "brightGreen": "#9AF0BA", "red": "#FF5A68", "brightRed": "#FF96A0",
                        "yellow": "#FFBA3C", "brightYellow": "#FFD888", "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
                        "purple": "#B07BFF", "brightPurple": "#CCA6FF", "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
                        "white": hexs(mix(ui, bg[4], 0.12))},
             STEAM_BELL=(255, 186, 60), STEAM_SURFACE_TINT=tint, STEAM_SELECTION=sel,
             STEAM_EXTRA_CSS=("\n::-webkit-scrollbar-thumb {{ background: %s !important; border-radius: 6px; }}\n"
                              "::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}\n"
                              "::-webkit-scrollbar-track {{ background: transparent !important; }}\n"
                              "::selection {{ background: %s; color: #ffffff; }}\n"
                              "html body {{ background-color: {page_bg}; }}\n") % (hexs(line), hexs(sel)),
             FENCES_NOTES="Fences colours are applied automatically (FENCES below).", BACKDROP_STILL=STILL,
             FENCES=dict(outline=1, darken_titlebars=1, corner_radius=8))
    p.notes = notes
    p.seeds = {k: hexs(s[k]) for k in SEED_NAMES}
    return p


def contrast_report(p):
    """The pairs engine\\palette.py and engine\\check_contrast.py check, for a palette from expand():
    a list of (what, foreground, background, ratio, needed, passes)."""
    title_bar, taskbar = _bars(p)
    pairs = [
        ("Text on frame", "TEXT", p["BG_1"], 4.5), ("Text on title bar", "TEXT", p["BG_2"], 4.5),
        ("Text on button", "TEXT", p["BG_3"], 4.5), ("Text on accent", "TEXT_ON_GREEN", p["GREEN"], 4.5),
        ("Text on pressed accent", "TEXT_ON_GREEN", p["GREEN_LO"], 4.5),
        ("Glyph on close (hover)", "TEXT_ON_RED", p["RED"], 3.0), ("Glyph on close (pressed)", "TEXT_ON_RED", p["RED_LO"], 3.0),
        ("Inactive glyph on title bar", "TEXT_INACTIVE", p["BG_2"], 4.5), ("Secondary text on frame", "TEXT_2", p["BG_1"], 4.5),
        ("Accent on frame", "GREEN", p["BG_1"], 3.0), ("Gradient end on frame", "GRAD_END", p["BG_1"], 2.3),
        ("Close colour on title bar", "RED", p["BG_2"], 3.0), ("Title text on washed title bar", "TITLE_TEXT", title_bar, 4.5),
        ("Text on washed title bar", "TEXT", title_bar, 4.5), ("Secondary text on washed title bar", "TEXT_2", title_bar, 4.5),
        ("Inactive title on washed title bar", "TEXT_INACTIVE", title_bar, 4.5),
        ("Clock text on taskbar over white", "TEXT", taskbar, 4.5), ("Date text on taskbar over white", "TEXT_2", taskbar, 4.5),
        ("Text on selection", "TEXT", p["SKIN_SELECTION"], 4.5),
    ]
    return [(what, p[fg], bgc, round(contrast(p[fg], bgc), 2), need, contrast(p[fg], bgc) >= need)
            for what, fg, bgc, need in pairs]


# ====================================================================== writing a theme's files
NAME_RULE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,38}[A-Za-z0-9]")


def clean_name(name):
    """The display name, tidied. It becomes file, folder and scheme names all over Windows, so it is kept to
    letters, digits, spaces, hyphens and underscores (2 to 40 characters)."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    if not NAME_RULE.fullmatch(name):
        raise ThemeError("A theme name needs 2 to 40 characters: letters, digits, spaces, hyphens and underscores, "
                         "starting and ending with a letter or digit.")
    return name


def slug_for(name):
    """'Creator Test' -> 'my-creator-test'"""
    return PREFIX + re.sub(r"[^a-z0-9]+", "-", clean_name(name).lower()).strip("-")


def _valid_slug(slug):
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", str(slug or "")))


def is_user_theme(slug):
    return _valid_slug(slug) and os.path.isfile(os.path.join(THEMES, slug, MARKER))


def builtin_themes():
    """{slug: display name} of every theme that is not user-made (including planned ones with only a brief)"""
    out = {}
    for slug in sorted(os.listdir(THEMES)) if os.path.isdir(THEMES) else []:
        d = os.path.join(THEMES, slug)
        if not os.path.isdir(d) or os.path.isfile(os.path.join(d, MARKER)):
            continue
        name = slug
        try:
            m = re.search(r'(?m)^NAME\s*=\s*["\']([^"\']+)["\']', _read(os.path.join(d, "theme.py")))
            name = m.group(1) if m else slug
        except OSError:
            pass
        out[slug.lower()] = name
    return out


def _check_free(name, slug, replace):
    built = builtin_themes()
    bare = slug[len(PREFIX):]
    if name.lower() in {n.lower() for n in built.values()} or bare in built or slug in built:
        raise ThemeError(f"'{name}' is the name of one of Theme Mania's own themes. Choose another name.")
    for t in list_user_themes():
        if t["slug"] == slug or t["name"].lower() == name.lower():
            if replace and t["slug"] == slug:
                continue
            raise ThemeError(f"You already have a theme called '{t['name']}'. Choose another name, or change that one.")


def _literal(v):
    if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, int) for x in v):
        return "(%d, %d, %d)    # %s" % (v + (hexs(v),))
    return repr(v)


def theme_source(name, author, description, tags, palette):
    """The text of a theme.py: plain assignments only, every value written with repr() from checked data."""
    lines = [f'"""{name} - a user-made theme.',
             "",
             "Written by Theme Mania's theme creator from the seed colours in user_theme.json beside it. Do not edit:",
             "it is written again whenever the theme is changed, and is never taken from an imported theme.",
             "",
             "Palette names are roles kept from the first theme:",
             "  GREEN    = primary accent and the start of the signature gradient",
             "  GRAD_END = the end of the gradient",
             "  RED      = close / alert",
             '"""',
             f"NAME = {name!r}", f"AUTHOR = {author!r}", f"WORDMARK = {name.upper()!r}",
             f"DESCRIPTION = {description!r}", f"TAGS = {list(tags)!r}",
             "SKIN_NOTES = 'made with the Theme Mania theme creator'", "SKIN_CATEGORY = 'Abstract'",
             "USER_THEME = True", ""]
    for k, v in palette.items():
        lines.append(f"{k} = {_literal(v)}")
    return "\n".join(lines) + "\n"


BACKDROP_PY = '''"""Backdrop step of a user-made theme. Build-Theme.ps1 calls it with stills, check or render; the work is done by
Theme Mania's theme maker from the choice in user_theme.json. Written by the theme creator: do not edit."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "installer"))
import theme_maker  # noqa: E402

sys.exit(theme_maker.backdrop_command(os.path.basename(HERE), sys.argv[1:]))
'''

SOUNDS_PY = '''"""Sound scheme of a user-made theme: it borrows the sound design of one of Theme Mania's own themes (named by
"sounds" in user_theme.json) and builds it under this theme's name. Written by the theme creator: do not edit."""
import json
import os
import re
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
THEMES = os.path.dirname(HERE)
try:
    with open(os.path.join(HERE, "user_theme.json"), encoding="utf-8") as f:
        want = str(json.load(f).get("sounds") or "")
except (OSError, ValueError):
    want = ""
for slug in [want, "reactor"] + sorted(os.listdir(THEMES)):
    design = os.path.join(THEMES, slug, "sounds.py")
    if (re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) and os.path.isfile(design)
            and not os.path.exists(os.path.join(THEMES, slug, "user_theme.json"))):
        print("sound design:", slug)
        runpy.run_path(design, run_name="__main__")
        break
else:
    sys.exit("No sound design was found in the library's own themes.")
'''


def _now():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _clean_backdrop(backdrop):
    """{'video': path} / {'picture': path, 'effects': [...], 'seconds': 20, 'strength': 0.5} -> (kind, path, options)"""
    if not isinstance(backdrop, dict):
        raise ThemeError("Choose a picture or a video for the backdrop.")
    if backdrop.get("video"):
        kind, path, types = "video", backdrop["video"], VIDEO_TYPES
    elif backdrop.get("picture"):
        kind, path, types = "picture", backdrop["picture"], PICTURE_TYPES
    else:
        raise ThemeError("Choose a picture or a video for the backdrop.")
    path = os.path.abspath(str(path))
    if not os.path.isfile(path):
        raise ThemeError(f"The backdrop {kind} was not found: {path}")
    if os.path.splitext(path)[1].lower() not in types:
        raise ThemeError(f"That is not a {kind} file Theme Mania can use ({', '.join(types)}).")
    return kind, path, _backdrop_options(kind, backdrop)


def _backdrop_options(kind, b):
    """the motion settings of a picture backdrop, checked: effects from the known list, sensible numbers"""
    if kind != "picture":
        return {}
    eff = b.get("effects") or []
    if isinstance(eff, str):
        eff = [e for e in re.split(r"[,+\s]+", eff) if e]
    out = []
    for e in eff:
        name, _, own = str(e).strip().lower().partition(":")
        if name not in EFFECTS:
            raise ThemeError(f"'{name}' is not an effect. Choose from: {', '.join(EFFECTS)}.")
        try:
            own = f":{max(0.0, min(1.5, float(own))):g}" if own else ""
        except ValueError:
            own = ""
        if name not in [x.partition(":")[0] for x in out]:
            out.append(name + own)

    def num(key, default, lo, hi):
        try:
            return max(lo, min(hi, float(b.get(key, default))))
        except (TypeError, ValueError):
            return default
    return dict(effects=out, seconds=num("seconds", 20, 4, 120), strength=num("strength", 0.5, 0.0, 1.5))


def create_theme(name, seeds, backdrop, description="", author="", *, tags=None, sounds=None, replace=False):
    """Writes a user theme's definition into themes\\<slug>\\ and returns the slug. Build it with build_theme().

    name         the display name ("Creator Test" -> slug "my-creator-test"); names of built-in themes are refused
    seeds        the five colours (see expand); kept as given in user_theme.json, so the theme can be re-edited
    backdrop     {"video": path}, {"picture": path} or {"picture": path, "effects": [...], "seconds": 20,
                 "strength": 0.5}; the file is copied into the theme. None, with replace=True, keeps the stored one
    tags         words for the theme list (default: "dark", colour words, "custom")
    sounds       which built-in theme's sound design to borrow (default: reactor)
    replace      write over the user's own theme of the same name (for editing); never over a built-in one
    """
    name = clean_name(name)
    slug = slug_for(name)
    _check_free(name, slug, replace)
    tdir = os.path.join(THEMES, slug)
    old = load_theme(slug) if is_user_theme(slug) else None
    palette = expand(seeds)
    given = clean_seeds(seeds)
    description = _one_line(description) or f"{name}: a theme made with the Theme Mania theme creator."
    author = _one_line(author, 60) or (old or {}).get("author") or "Theme Mania user"
    if not tags:
        tags = ["dark"] + [w for w in dict.fromkeys(colour_word(rgb(palette.seeds[k])) for k in ("primary", "secondary"))
                           if w != "dark"] + ["custom"]
    tags = _clean_tags(tags, 8)
    sounds = str(sounds or (old or {}).get("sounds") or DEFAULT_SOUNDS).lower()
    if not _valid_slug(sounds) or is_user_theme(sounds) or not os.path.isfile(os.path.join(THEMES, sounds, "sounds.py")):
        sounds = DEFAULT_SOUNDS

    if backdrop is None:
        if not old:
            raise ThemeError("Choose a picture or a video for the backdrop.")
        b = old["backdrop"]
    else:
        kind, path, opts = _clean_backdrop(backdrop)
        if kind == "picture":                              # make sure it really is a picture before keeping it
            from PIL import Image
            try:
                with Image.open(path) as im:
                    im.verify()
            except Exception as e:  # noqa: BLE001
                raise ThemeError(f"That picture could not be opened: {e}") from None
        os.makedirs(os.path.join(tdir, "source"), exist_ok=True)
        dest = os.path.join(tdir, "source", kind + os.path.splitext(path)[1].lower())
        if os.path.normcase(os.path.abspath(dest)) != os.path.normcase(path):
            tmp = dest + ".new"
            shutil.copyfile(path, tmp)
            for f in os.listdir(os.path.join(tdir, "source")):         # one source file only: drop the old one
                if f != os.path.basename(tmp):
                    os.remove(os.path.join(tdir, "source", f))
            os.replace(tmp, dest)
        b = dict(kind=kind, file="source/" + os.path.basename(dest), **opts)

    os.makedirs(tdir, exist_ok=True)
    info = dict(format=FORMAT, maker="Theme Mania theme creator", slug=slug, name=name, description=description,
                author=author, tags=tags, seeds=given, backdrop=b, sounds=sounds,
                created=(old or {}).get("created") or _now(), modified=_now(), notes=list(palette.notes))
    _write(os.path.join(tdir, "theme.py"), theme_source(name, author, description, tags, palette))
    _write(os.path.join(tdir, "backdrop.py"), BACKDROP_PY)
    _write(os.path.join(tdir, "sounds.py"), SOUNDS_PY)
    _write(os.path.join(tdir, MARKER), json.dumps(info, indent=2))        # last: the marker makes it a theme
    return slug


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _write(path, text):
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def load_theme(slug):
    """a user theme's definition (the contents of its user_theme.json)"""
    if not is_user_theme(slug):
        raise ThemeError(f"There is no user-made theme '{slug}'.")
    try:
        info = json.loads(_read(os.path.join(THEMES, slug, MARKER)))
    except (OSError, ValueError) as e:
        raise ThemeError(f"The theme '{slug}' is damaged (its user_theme.json cannot be read: {e}).") from None
    info["slug"] = slug
    return info


def list_user_themes():
    """Every user-made theme, by name: its definition plus 'built' (ready to apply), 'folder', 'build' and 'still'
    (a picture of its backdrop once built, else None)."""
    out = []
    for slug in sorted(os.listdir(THEMES)) if os.path.isdir(THEMES) else []:
        if not is_user_theme(slug):
            continue
        try:
            t = load_theme(slug)
        except ThemeError:
            continue
        bdir = os.path.join(BUILD, slug)
        still = os.path.join(bdir, "backdrop", STILL)
        t.update(folder=os.path.join(THEMES, slug), build=bdir,
                 built=os.path.isfile(os.path.join(bdir, "theme.json")) and os.path.isfile(os.path.join(bdir, f"{t.get('name')}.wba")),
                 still=still if os.path.isfile(still) else None)
        out.append(t)
    return sorted(out, key=lambda t: str(t.get("name", "")).lower())


def delete_theme(slug):
    """Removes a user theme's definition and its build. Built-in themes are refused. What the theme already
    installed on the PC (skin, cursor, sounds ...) is not touched: switch to another theme first."""
    if not is_user_theme(slug):
        raise ThemeError(f"'{slug}' is not a user-made theme, so it cannot be deleted here.")
    for base in (BUILD, THEMES):                           # the definition last: a half-done delete can be repeated
        d = os.path.join(base, slug)
        if os.path.isdir(d) and os.path.dirname(os.path.abspath(d)) == os.path.abspath(base):
            shutil.rmtree(d)


# ---------------------------------------------------------------------- export / import
EXPORT_TYPE = ".tmtheme"             # a zip: user_theme.json + source/<the picture or video>. Never any Python.
MAX_JSON, MAX_SOURCE = 1 << 20, 4 << 30


def export_theme(slug, out_file):
    """Writes the theme's definition and its source picture or video (not the build) into one zip file."""
    t = load_theme(slug)
    src = os.path.join(THEMES, slug, *str(t["backdrop"]["file"]).split("/"))
    if not os.path.isfile(src):
        raise ThemeError(f"The theme's source {t['backdrop']['kind']} is missing, so it cannot be exported.")
    keep = {k: t[k] for k in ("format", "maker", "name", "description", "author", "tags", "seeds", "backdrop",
                              "sounds", "created", "modified") if k in t}
    os.makedirs(os.path.dirname(os.path.abspath(out_file)) or ".", exist_ok=True)
    with zipfile.ZipFile(out_file, "w") as z:
        z.writestr(MARKER, json.dumps(keep, indent=2), zipfile.ZIP_DEFLATED)
        z.write(src, "source/" + os.path.basename(src), zipfile.ZIP_STORED)     # pictures and videos don't shrink
    return out_file


def import_theme(file, replace=False):
    """Adds a theme from a file made by export_theme() and returns its slug (build it with build_theme()).

    The file is treated as untrusted. Only two entries are accepted: user_theme.json and one picture or video under
    source/; anything else (other file types, paths that leave the folder, oversized entries) refuses the whole
    file. Nothing in it is ever run: theme.py and the two build files are written afresh from the checked name,
    colours and backdrop choice, exactly as for a theme made here.
    """
    import tempfile
    try:
        z = zipfile.ZipFile(file)
    except (OSError, zipfile.BadZipFile):
        raise ThemeError("That file is not a Theme Mania theme.") from None
    with z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        names = [i.filename for i in entries]
        source = None
        for i in entries:
            n = i.filename
            if "\\" in n or n.startswith("/") or ":" in n or ".." in n.split("/") or n != n.strip():
                raise ThemeError("That theme file is not safe to open (it names a path outside the theme).")
            if n == MARKER:
                if i.file_size > MAX_JSON:
                    raise ThemeError("That theme file is damaged (its description is far too large).")
            elif re.fullmatch(r"source/[^/]+", n) and os.path.splitext(n)[1].lower() in PICTURE_TYPES + VIDEO_TYPES:
                if source or i.file_size > MAX_SOURCE:
                    raise ThemeError("That theme file is not one Theme Mania made (more than one backdrop, or one too large).")
                source = i
            else:
                raise ThemeError(f"That theme file holds something that does not belong in a theme ({n[:60]}).")
        if names.count(MARKER) != 1 or source is None:
            raise ThemeError("That file is not a Theme Mania theme.")
        try:
            info = json.loads(z.read(MARKER).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ThemeError("That theme file is damaged (its description cannot be read).") from None
        if not isinstance(info, dict) or not isinstance(info.get("seeds"), dict):
            raise ThemeError("That theme file is damaged (it has no colours).")
        if int(info.get("format") or 0) > FORMAT:
            raise ThemeError("That theme was made by a newer Theme Mania. Update Theme Mania, then import it again.")
        seeds = {}
        for k in SEED_NAMES:
            try:
                seeds[k] = hexs(rgb(info["seeds"].get(k)))
            except ValueError:
                raise ThemeError(f"That theme file is damaged (its {k} colour cannot be read).") from None
        name = clean_name(info.get("name"))
        kind = "picture" if os.path.splitext(source.filename)[1].lower() in PICTURE_TYPES else "video"
        b = info.get("backdrop") if isinstance(info.get("backdrop"), dict) else {}
        _check_free(name, slug_for(name), replace)          # before unpacking anything
        with tempfile.TemporaryDirectory(prefix="tm_import_") as tmp:
            dest = os.path.join(tmp, kind + os.path.splitext(source.filename)[1].lower())      # our own file name
            with z.open(source) as src, open(dest, "wb") as out:
                left = MAX_SOURCE
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    left -= len(chunk)
                    if left < 0:
                        raise ThemeError("That theme file is damaged (its backdrop is larger than it says).")
                    out.write(chunk)
            backdrop = {kind: dest}
            if kind == "picture":
                backdrop.update({k: b[k] for k in ("effects", "seconds", "strength") if k in b})
            return create_theme(name, seeds, backdrop, info.get("description", ""), info.get("author", ""),
                                tags=info.get("tags"), sounds=info.get("sounds"), replace=replace)


# ====================================================================== the backdrop (called by the theme's backdrop.py)
def find_ffmpeg():
    """ffmpeg: the THEME_FFMPEG environment variable, one kept beside the library (ffmpeg\\ffmpeg.exe), else PATH"""
    for cand in (os.environ.get("THEME_FFMPEG"), os.path.join(LIB, "ffmpeg", "ffmpeg.exe"), shutil.which("ffmpeg")):
        if cand and (os.path.isfile(cand) or shutil.which(cand)):
            return cand
    return None


def _need_ffmpeg():
    exe = find_ffmpeg()
    if not exe:
        raise ThemeError("ffmpeg is needed to make the backdrop video and was not found "
                         "(set THEME_FFMPEG to ffmpeg.exe, or put it on PATH).")
    return exe


def _threads():
    return max(1, min(6, (os.cpu_count() or 4) // 4))      # modest: the PC stays usable while a backdrop is made


def probe_video(path):
    """what ffmpeg says about a video: dict(codec, pix_fmt, width, height, fps, seconds, container), or None"""
    res = subprocess.run([_need_ffmpeg(), "-hide_banner", "-i", path], capture_output=True, creationflags=NO_WINDOW)
    text = res.stderr.decode("utf-8", "replace")
    m = re.search(r"Stream #\d+:\d+[^\n]*: Video: (\w+)[^\n]*?, (\w+)[^\n]*?, (\d{2,5})x(\d{2,5})[^\n]*", text)
    if not m:
        return None
    fps = re.search(r"([\d.]+) fps", m.group(0))
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    return dict(codec=m.group(1), pix_fmt=m.group(2), width=int(m.group(3)), height=int(m.group(4)),
                fps=float(fps.group(1)) if fps else 0.0,
                seconds=int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else 0.0,
                container=os.path.splitext(path)[1].lower())


FIT = (f"scale={SIZE[0]}:{SIZE[1]}:force_original_aspect_ratio=increase:flags=lanczos,"
       f"crop={SIZE[0]}:{SIZE[1]},setsar=1")


def _ffmpeg(args, what):
    res = subprocess.run([_need_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args],
                         capture_output=True, creationflags=NO_WINDOW)
    if res.returncode:
        raise ThemeError(f"ffmpeg could not {what}: " + res.stderr.decode("utf-8", "replace").strip()[-400:])


def _signature(t, src):
    st = os.stat(src)
    with open(src, "rb") as f:
        head = hashlib.sha256(f.read(1 << 20)).hexdigest()
    return dict(file=t["backdrop"]["file"], size=st.st_size, head=head, name=t["name"],
                **{k: t["backdrop"].get(k) for k in ("kind", "effects", "seconds", "strength")})


def _fit_picture(src, dest):
    """the picture filling 2560x1440 (centre crop), as a PNG"""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    if im.width < SIZE[0] // 2 or im.height < SIZE[1] // 2:
        print(f"WARNING: the picture is small ({im.width}x{im.height}); it is enlarged to {SIZE[0]}x{SIZE[1]} and will look soft")
    ImageOps.fit(im, SIZE, Image.LANCZOS).save(dest)


def backdrop_command(slug, argv):
    """What a user theme's backdrop.py runs. The same three commands the build gives every theme:

      stills   build\\<slug>\\backdrop\\still_0000.png, the still the skins and app themes use. If the backdrop choice
               changed since the last build, the old video is removed so that it is made again
      check    the source is there and can be read, and ffmpeg is to hand
      render   the video, "<Name> Backdrop.mp4": a video is fitted to 2560x1440 at 30 frames a second in H.264 (or
               copied if it already is); a picture becomes a still video, or with effects a looping one made by
               engine\\motion.py

    Returns the exit code (0 = fine); problems are printed in plain English.
    """
    mode = argv[0] if argv else ""
    try:
        t = load_theme(slug)
        b = t["backdrop"]
        src = os.path.join(THEMES, slug, *str(b["file"]).split("/"))
        if os.path.dirname(os.path.dirname(os.path.abspath(src))) != os.path.join(THEMES, slug):
            raise ThemeError("The theme's backdrop file name is not valid.")
        if not os.path.isfile(src):
            raise ThemeError(f"The theme's source {b['kind']} is missing: {src}")
        out_dir = os.path.join(BUILD, slug, "backdrop")
        video = os.path.join(out_dir, f"{t['name']} Backdrop.mp4")
        still = os.path.join(out_dir, STILL)
        sig_file = os.path.join(out_dir, "source.json")
        if mode == "stills":
            os.makedirs(out_dir, exist_ok=True)
            sig = _signature(t, src)
            try:
                same = json.loads(_read(sig_file)) == sig
            except (OSError, ValueError):
                same = False
            if not same:
                for f in os.listdir(out_dir):               # a different backdrop: nothing made from the old one stays
                    os.remove(os.path.join(out_dir, f))
            if not os.path.isfile(still):
                if b["kind"] == "picture":
                    _fit_picture(src, still)
                else:
                    info = probe_video(src)
                    if not info:
                        raise ThemeError("That video could not be read.")
                    _ffmpeg(["-ss", f"{info['seconds'] * 0.25:.2f}", "-i", src, "-frames:v", "1", "-vf", FIT, still],
                            "take a still from the video")
            _write(sig_file, json.dumps(sig))
            print("still", still)
        elif mode == "check":
            _need_ffmpeg()
            if b["kind"] == "video":
                info = probe_video(src)
                if not info:
                    raise ThemeError("That video could not be read.")
                print(f"video {info['width']}x{info['height']} {info['codec']} {info['fps']:g} fps {info['seconds']:.1f}s")
            else:
                if b.get("effects") and not os.path.isfile(os.path.join(ENGINE, "motion.py")):
                    raise ThemeError("The motion effects are not in this version of Theme Mania (engine\\motion.py is missing).")
                print("picture", os.path.basename(src), "effects:", ", ".join(b.get("effects") or []) or "none")
        elif mode == "render":
            os.makedirs(out_dir, exist_ok=True)
            tmp = os.path.join(out_dir, "making.mp4")
            x264 = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-threads", str(_threads()),
                    "-movflags", "+faststart", "-an"]
            if b["kind"] == "video":
                info = probe_video(src)
                fits = (info and info["codec"] == "h264" and info["pix_fmt"] == "yuv420p" and info["container"] == ".mp4"
                        and (info["width"], info["height"]) == SIZE and abs(info["fps"] - FPS) < 0.01)
                if fits:
                    shutil.copyfile(src, tmp)
                    print("the video already fits: copied")
                else:
                    _ffmpeg(["-i", src, "-vf", FIT + f",fps={FPS}", *x264, "-preset", "medium", "-crf", "18",
                             "-maxrate", "24M", "-bufsize", "48M", tmp], "fit the video")
            elif not b.get("effects"):
                if not os.path.isfile(still):
                    _fit_picture(src, still)
                _ffmpeg(["-loop", "1", "-framerate", str(FPS), "-i", still, "-t", "10", *x264, "-tune", "stillimage",
                         "-preset", "medium", "-crf", "18", "-g", str(FPS * 10), tmp], "make the still video")
            else:
                if ENGINE not in sys.path:
                    sys.path.insert(0, ENGINE)
                import motion
                last = [-1]

                def progress(f):
                    pc = int(f * 10) * 10
                    if pc != last[0]:
                        last[0] = pc
                        print(f"   motion {pc}%", flush=True)
                motion.render(src, tmp, list(b["effects"]), seconds=float(b.get("seconds") or 20), fps=FPS, size=SIZE,
                              strength=float(b.get("strength", 0.5)), seed=1, progress=progress, ffmpeg=_need_ffmpeg(),
                              threads=_threads(), workers=max(1, _threads() // 2))
            os.replace(tmp, video)
            print(f"backdrop {video} ({os.path.getsize(video) / 1e6:.1f} MB)")
        else:
            print("backdrop.py: stills | check | render")
            return 2
        return 0
    except ThemeError as e:
        print(f"WARNING: {e}")
        print(f"backdrop {mode} failed")
        return 1


# ====================================================================== building
STEPS = [("info", "Reading the theme"), ("backdrop", "Making the backdrop"), ("artwork", "Drawing the window artwork"),
         ("skin", "Building the window skin"), ("cursor", "Making the cursor"), ("icons", "Making the icons"),
         ("sounds", "Making the sounds"), ("edge", "Making the Edge theme"), ("opus", "Making the Directory Opus theme"),
         ("chrome", "Making the Chrome theme"), ("firefox", "Making the Firefox theme"),
         ("vscode", "Making the VS Code theme"), ("notepadpp", "Making the Notepad++ theme"),
         ("lockscreen", "Making the lock screen picture"), ("screensaver", "Making the screensaver")]


def build_env():
    """The environment the build runs in. In the packaged app the app's own exe is the engine's Python
    (THEME_PYTHON, as for Setup-Theme.ps1) and the steps that are C# have their program beside the app
    (THEME_BUILDER); ffmpeg is passed on if it is known."""
    env = dict(os.environ)
    if FROZEN:
        env["THEME_PYTHON"] = sys.executable                      # <the app's folder>\python\ThemeManiaEngine.exe
        env["THEME_BUILDER"] = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "ThemeManiaBuilder.exe")
    exe = find_ffmpeg()
    if exe:
        env["THEME_FFMPEG"] = exe
    # this PC's own shortcut icons, where Setup-Theme.ps1 collects them on a PC that did not build the library
    mine = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "ThemeMania", "icons")
    made_on = ""
    try:
        made_on = _read(os.path.join(LIB, "shared", "icons", "machine.txt")).strip()
    except OSError:
        pass
    if made_on != os.environ.get("COMPUTERNAME", "") and os.path.isfile(os.path.join(mine, "shortcuts.json")):
        env["THEME_ICON_SRC"] = mine
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def build_theme(slug, progress=None, log=None, *, only=None, render=False, cancel=None):
    """Builds a user theme completely: every step of Build-Theme.ps1, one at a time, into build\\<slug>\\.

    progress  called as progress(done, total, text) before each step and once at the end
    log       called with each line the build prints
    only      a list of step ids to run instead of all (info, backdrop, artwork, skin, cursor, icons, sounds, edge, opus,
              chrome, firefox, vscode, notepadpp, lockscreen, screensaver)
    render    make the backdrop video again even if there is one
    cancel    a threading.Event; when set, the running step is stopped and ThemeError is raised

    Returns a dict: 'build' (the folder), 'files' (what installing needs, and whether each is there), 'missing',
    'contrast' (the lines of engine\\check_contrast.py) and 'contrast_ok'. Raises BuildError when a step fails.
    Only user themes are built here: the built-in ones have backdrops that take hours to render.
    """
    t = load_theme(slug)
    script = os.path.join(LIB, "Build-Theme.ps1")
    if not os.path.isfile(script):
        raise ThemeError("Build-Theme.ps1 is missing from the library, so themes cannot be built.")
    steps = [s for s in STEPS if not only or s[0] in only]
    env = build_env()
    say = log or (lambda line: None)
    for i, (step, text) in enumerate(steps):
        if cancel is not None and cancel.is_set():
            raise ThemeError("The build was stopped.")
        if progress:
            progress(i, len(steps), text)
        say(f"== {text}")
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Theme", slug, "-Only", step]
        if render and step == "backdrop":
            cmd.append("-Render")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=env, cwd=LIB, creationflags=NO_WINDOW, text=True, encoding="utf-8", errors="replace")
        tail = []
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                tail = (tail + [line])[-25:]
                say(line)
            if cancel is not None and cancel.is_set():
                proc.kill()
        code = proc.wait()
        if cancel is not None and cancel.is_set():
            raise ThemeError("The build was stopped.")
        if code:
            raise BuildError(step, "\n".join(tail))
    if progress:
        progress(len(steps), len(steps), "Finished")

    bdir = os.path.join(BUILD, slug)
    name = t["name"]
    want = ["theme.json", f"{name}.wba", f"{name}.CursorFX", os.path.join("backdrop", STILL),
            os.path.join("backdrop", f"{name} Backdrop.mp4"), os.path.join("icons", "out", "system"),
            os.path.join("sounds", "scheme.json"), os.path.join("edge_theme", "manifest.json"),
            os.path.join("opus", "opus.json"), os.path.join("chrome_theme", "manifest.json"),
            os.path.join("firefox", "firefox.json"), os.path.join("vscode", "vscode.json"),
            os.path.join("notepadpp", "npp.json"), os.path.join("lockscreen", "lockscreen.json"),
            os.path.join("screensaver", "screensaver.json")]
    files = {f: os.path.exists(os.path.join(bdir, f)) for f in want}
    result = dict(slug=slug, build=bdir, files=files, missing=[f for f, ok in files.items() if not ok],
                  contrast=[], contrast_ok=None)
    if not only and os.path.isdir(os.path.join(bdir, "artwork", "100")):
        run = [env["THEME_PYTHON"], "--run-script"] if env.get("THEME_PYTHON") else [sys.executable]
        res = subprocess.run(run + [os.path.join(ENGINE, "check_contrast.py")], capture_output=True, text=True,
                             env=dict(env, THEME=slug), creationflags=NO_WINDOW)
        result["contrast"] = [ln for ln in res.stdout.splitlines() if ln.strip()]
        result["contrast_ok"] = res.returncode == 0
        for ln in result["contrast"]:
            say(ln)
    return result


# ====================================================================== command line (for testing)
def _print_palette(p):
    for k in ("BG_0", "BG_1", "BG_2", "BG_3", "BG_4", "LINE", "GREEN", "GREEN_LO", "GRAD_END", "RED", "RED_LO",
              "TEXT", "TEXT_2", "TEXT_INACTIVE", "TITLE_TEXT", "SKIN_SELECTION", "ACCENT", "TEXT_ON_GREEN", "TEXT_ON_RED"):
        print(f"  {k:16s} {hexs(p[k])}")
    print(f"  icons: warm hue {p['RECOLOR_WARM_HUE']}, cool hue {p['RECOLOR_COOL_HUE']}, direction {p['RECOLOR_DIRECTION']}")
    bad = 0
    for what, fg, bgc, ratio, need, ok in contrast_report(p):
        bad += not ok
        print(f"  {what:36s} {hexs(fg)} on {hexs(bgc)}  {ratio:5.2f}:1 (needs {need})  {'PASS' if ok else 'FAIL'}")
    for n in p.notes:
        print("  note:", n)
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Theme Mania's theme maker (for testing).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("seeds", help="seed colours from a picture")
    a.add_argument("picture")
    a.add_argument("--expand", action="store_true", help="also show the whole palette and its contrast table")
    a = sub.add_parser("new", help="write a user theme")
    a.add_argument("--name", required=True)
    a.add_argument("--from-picture", help="take the colours from this picture (and use it as the backdrop)")
    a.add_argument("--seeds", help='the five colours as JSON, e.g. {"surface":"#101820","primary":"#FFB030"}')
    a.add_argument("--picture", help="the backdrop picture, when not the --from-picture one")
    a.add_argument("--video", help="the backdrop video")
    a.add_argument("--effects", default="", help="motion for a picture backdrop: " + ",".join(EFFECTS))
    a.add_argument("--seconds", type=float, default=20)
    a.add_argument("--strength", type=float, default=0.5)
    a.add_argument("--description", default="")
    a.add_argument("--author", default="")
    a.add_argument("--replace", action="store_true")
    a.add_argument("--build", action="store_true", help="build it straight away")
    a = sub.add_parser("build", help="build a user theme")
    a.add_argument("slug")
    a.add_argument("--only", default="")
    a.add_argument("--render", action="store_true")
    sub.add_parser("list", help="list the user themes")
    a = sub.add_parser("delete", help="delete a user theme and its build")
    a.add_argument("slug")
    a = sub.add_parser("export", help="export a user theme to one file")
    a.add_argument("slug")
    a.add_argument("file")
    a = sub.add_parser("import", help="import a theme file")
    a.add_argument("file")
    a.add_argument("--replace", action="store_true")
    a = sub.add_parser("check", help="the contrast table of a user theme's colours")
    a.add_argument("slug")
    o = ap.parse_args(argv)

    def do_build(slug, only=None, render=False):
        r = build_theme(slug, progress=lambda i, n, text: print(f"[{i}/{n}] {text}", flush=True),
                        log=lambda line: print("   ", line, flush=True), only=only, render=render)
        print("built into", r["build"])
        if r["missing"] and not only:
            print("MISSING:", ", ".join(r["missing"]))
        return 1 if r["missing"] and not only else 0

    try:
        if o.cmd == "seeds":
            s = seeds_from_picture(o.picture)
            print(json.dumps(s, indent=2))
            if o.expand:
                return 1 if _print_palette(expand(s)) else 0
        elif o.cmd == "new":
            seeds, tags = {}, None
            if o.from_picture:
                seeds = seeds_from_picture(o.from_picture)
                tags = seeds.get("tags")
            if o.seeds:
                seeds.update(json.loads(o.seeds))
            if o.video:
                backdrop = {"video": o.video}
            else:
                backdrop = {"picture": o.picture or o.from_picture, "effects": o.effects, "seconds": o.seconds,
                            "strength": o.strength}
            slug = create_theme(o.name, seeds, backdrop, o.description, o.author, tags=tags, replace=o.replace)
            print("created", slug, "in", os.path.join(THEMES, slug))
            for n in load_theme(slug)["notes"]:
                print("note:", n)
            if o.build:
                return do_build(slug)
        elif o.cmd == "build":
            return do_build(o.slug, [s for s in o.only.split(",") if s] or None, o.render)
        elif o.cmd == "list":
            for t in list_user_themes():
                b = t["backdrop"]
                print(f"{t['slug']:28s} {t['name']:24s} {'built' if t['built'] else 'not built':10s} "
                      f"{b['kind']}{' + ' + ','.join(b['effects']) if b.get('effects') else ''}")
        elif o.cmd == "delete":
            delete_theme(o.slug)
            print("deleted", o.slug)
        elif o.cmd == "export":
            print("exported", export_theme(o.slug, o.file))
        elif o.cmd == "import":
            print("imported", import_theme(o.file, o.replace))
        elif o.cmd == "check":
            return 1 if _print_palette(expand(load_theme(o.slug)["seeds"])) else 0
    except ThemeError as e:
        print("Error:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
