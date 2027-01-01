"""Colours the browser and editor themes share, worked out from the active theme's palette: the window surfaces, and a
syntax palette for code built from the theme's accents. Used here by the Chrome theme; Firefox, VS Code and Notepad++
are C# and have the same sums in app/ThemeMania.Builder/AppColours.cs: change both together.

    python -I engine/app_colors.py      prints the syntax colours and their contrast on the editor background

Rules: code text needs 4.5:1 on the editor background (comments 4:1); a colour that is too dark is lifted towards
white just enough. Two kinds of code word must not look the same: when an accent is too close to one already used
(or to plain text), the next candidate is taken - first the theme's other accents, then its terminal colours.
"""
import colorsys
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import palette as P  # noqa: E402

WHITE = (255, 255, 255)


def hx(c, a=None):
    return "#%02X%02X%02X" % tuple(c[:3]) + ("" if a is None else "%02X" % a)


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def lift(c, bg, least=4.5):
    """c, lightened towards white until it reads on bg."""
    out, t = tuple(c[:3]), 0.0
    while P.contrast(out, bg) < least and t < 1.0:
        t += 0.02
        out = mix(c, WHITE, t)
    return out


def apart(a, b):
    """How different two colours look (0 = the same; about 765 = black and white). The 'redmean' distance."""
    rm = (a[0] + b[0]) / 2
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return (((512 + rm) * dr * dr) / 256 + 4 * dg * dg + ((767 - rm) * db * db) / 256) ** 0.5


def same_family(a, b):
    """Two clearly coloured colours of nearly the same hue (a light blue and a mid blue) read as one colour in code."""
    ha, sa, _ = colorsys.rgb_to_hsv(*(x / 255 for x in a[:3]))
    hb, sb, _ = colorsys.rgb_to_hsv(*(x / 255 for x in b[:3]))
    gap = abs(ha - hb) * 360
    return sa >= 0.25 and sb >= 0.25 and min(gap, 360 - gap) < 28


def distinct(c, taken):
    return all(apart(c, t) >= MIN_APART and not same_family(c, t) for t in taken)


X = {k: rgb(v) for k, v in P.WT_SCHEME.items() if isinstance(v, str) and v.startswith("#")}
EDITOR_BG = P.BG_0                       # where code is read
PANEL_BG = P.BG_1                        # side bars, toolbars
TEXT = P.UI_TEXT                         # plain code text
POOL = [X[k] for k in ("brightGreen", "brightCyan", "brightYellow", "brightPurple", "brightBlue", "brightRed",
                       "cyan", "yellow", "purple", "blue", "green", "red") if k in X]
MIN_APART = 95


def _syntax():
    taken = [lift(TEXT, EDITOR_BG)]
    invalid = lift(X.get("red", (255, 90, 104)), EDITOR_BG)      # errors: only a theme's own accent may look like it
    out = {}

    def pick(role, *first):
        for i, c in enumerate(list(first) + POOL):
            c = lift(c, EDITOR_BG)
            if distinct(c, taken + ([invalid] if i >= len(first) else [])):
                break
        else:                                    # nothing is far enough from the rest: the one furthest away
            rest = [lift(c, EDITOR_BG) for c in list(first) + POOL]
            rest = [c for c in rest if not same_family(c, invalid)] or rest
            c = max(rest, key=lambda c: min(apart(c, t) for t in taken))
        taken.append(c)
        out[role] = c

    pick("keyword", P.GREEN, P.GRAD_END_HI, P.RED_HI)                 # the primary accent
    pick("number", P.WARN)
    pick("string", P.GRAD_END_HI, P.GRAD_END, P.RED_HI, P.GREEN_HI)   # the other end of the gradient
    pick("function", X.get("brightBlue", P.RED_HI))
    pick("type", X.get("brightCyan", P.GREEN_HI))
    pick("constant", X.get("brightPurple", P.RED_HI))
    pick("attribute", X.get("brightYellow", P.WARN))
    out["text"] = taken[0]
    out["comment"] = lift(mix(P.TEXT_2, EDITOR_BG, 0.25), EDITOR_BG, 4.0)
    out["punctuation"] = lift(mix(P.TEXT_2, TEXT, 0.35), EDITOR_BG)
    out["tag"] = out["keyword"]
    out["escape"] = lift(P.RED_HI, EDITOR_BG)
    out["invalid"] = invalid
    out["added"] = lift(X.get("green", (92, 214, 138)), EDITOR_BG)
    out["removed"] = out["invalid"]
    out["changed"] = lift(P.WARN, EDITOR_BG)
    return out


SYNTAX = _syntax()

# selection behind code: the skin's selection colour, kept dark enough that every code colour still reads on it
SELECTION = P.SKIN_SELECTION
_t = 0.0
while min(P.contrast(c, SELECTION) for c in SYNTAX.values()) < 3.0 and _t < 0.8:
    _t += 0.05
    SELECTION = mix(P.SKIN_SELECTION, EDITOR_BG, _t)
LINE_BG = mix(EDITOR_BG, P.BG_2, 0.6)    # the line the caret is on
ACCENT = lift(P.GREEN, EDITOR_BG, 3.0)   # focus rings, the caret, active marks
ACCENT_TEXT = P.TEXT_ON_GREEN if P.contrast(P.TEXT_ON_GREEN, P.GREEN) >= 4.5 else \
    max(((0, 0, 0), WHITE), key=lambda c: P.contrast(c, P.GREEN))
# text on the selected row of a list (the skin's selection colour as a solid background)
SEL_TEXT = max((P.TEXT, P.TEXT_ON_GREEN), key=lambda c: P.contrast(c, P.SKIN_SELECTION))
DIM = lift(P.TEXT_2, PANEL_BG, 4.5)      # secondary text on panels
LINK = lift(P.GREEN_HI if apart(P.GREEN_HI, TEXT) >= 60 else P.GRAD_END_HI, EDITOR_BG)

if __name__ == "__main__":
    for k, c in SYNTAX.items():
        print(f"{k:12s} {hx(c)}  {P.contrast(c, EDITOR_BG):5.2f}:1 on the editor, {P.contrast(c, SELECTION):5.2f}:1 selected")
    print("selection", hx(SELECTION), " accent", hx(ACCENT), " link", hx(LINK))
