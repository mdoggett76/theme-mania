"""The active theme's palette (see theme.py). Tools import colours from here:  from palette import GREEN, BG_1"""
import theme as _theme

for _k, _v in vars(_theme.T).items():
    if _k.isupper():
        globals()[_k] = _v

# The signature gradient runs GREEN -> GRAD_END. A theme that doesn't set GRAD_END ends it on its close colour.
for _k, _d in (("GRAD_END", "RED"), ("GRAD_END_HI", "RED_HI"), ("GRAD_END_LO", "RED_LO")):
    globals().setdefault(_k, globals()[_d])

# Title bar and taskbar surfaces. They default to the base surfaces; a theme may lift them (Frontier: steel).
for _k, _d in (("TITLE_BG", "BG_2"), ("TITLE_BG_INACTIVE", "BG_1"), ("TASKBAR_BG", "BG_0"),
               ("TASKBAR_HOVER", "BG_4"), ("TASKBAR_ACTIVE", "BG_3")):
    globals().setdefault(_k, globals()[_d])


def hexs(c):
    return "#%02X%02X%02X" % c[:3]


def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


if __name__ == "__main__":
    pairs = {
        "Text on frame": (TEXT, BG_1),
        "Text on title bar": (TEXT, BG_2),
        "Text on button": (TEXT, BG_3),
        "Dark text on green": (TEXT_ON_GREEN, GREEN),
        "Dark text on pressed green": (TEXT_ON_GREEN, GREEN_LO),
        "White on red (close hover)": (TEXT_ON_RED, RED),
        "White on red pressed": (TEXT_ON_RED, RED_LO),
        "Inactive glyph on title": (TEXT_INACTIVE, BG_2),
        "Secondary text on frame": (TEXT_2, BG_1),
        "Green accent on frame": (GREEN, BG_1),
    }
    for name, (fg, bg) in pairs.items():
        r = contrast(fg, bg)
        print(f"{name:30s} {hexs(fg)} on {hexs(bg)}  {r:5.2f}:1  {'PASS' if r >= 4.5 else 'UI-only' if r >= 3 else 'FAIL'}")
