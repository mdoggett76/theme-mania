"""Reactor skin palette - green/red on near-black, built for legibility."""

# Base surfaces (darkest -> lightest)
BG_0 = (11, 13, 16)        # #0B0D10  taskbar / deepest
BG_1 = (18, 21, 26)        # #12151A  window frame, start menu
BG_2 = (24, 28, 34)        # #181C22  title bar
BG_3 = (34, 39, 47)        # #22272F  raised controls
BG_4 = (44, 50, 60)        # #2C323C  control hover (neutral)
LINE = (58, 65, 76)        # #3A414C  borders
LINE_DIM = (40, 45, 53)    # #282D35

# Accents
GREEN = (0, 230, 118)      # #00E676  primary accent
GREEN_HI = (64, 255, 160)  # #40FFA0  hover glow
GREEN_LO = (0, 168, 84)    # #00A854  pressed
RED = (218, 22, 54)        # #DA1636  close / alert (white glyph >= 4.5:1)
RED_HI = (255, 69, 96)     # #FF4560  close hover glow
RED_LO = (176, 0, 32)      # #B00020  close pressed

# Faint green->red wash on title bar / taskbar (alpha 0-255).
# Strongest at the accent edge, fading across the bar. Raise for more colour.
TINT_EDGE = 46   # ~18 %
TINT_FAR = 14    # ~5 %

# Caption buttons (min / max / close) in the normal, active state:
#   "white" - white glyphs (original)
#   "glyph" - green glyphs for min/max, red for close
#   "plate" - coloured glyphs on a faint tinted rounded plate
CAPTION_STYLE = "plate"
CAP_GREEN = (64, 255, 160)   # #40FFA0  min/max glyph on plate
CAP_RED = (255, 112, 132)    # #FF7084  close glyph on plate (lighter red reads better on dark)

# Text / glyphs
TEXT = (242, 245, 247)     # #F2F5F7  primary text (15.9:1 on BG_1)
TEXT_2 = (169, 177, 188)   # #A9B1BC  secondary text
TEXT_INACTIVE = (138, 146, 158)  # #8A929E inactive caption glyphs
TEXT_DISABLED = (84, 92, 104)    # #545C68
TEXT_ON_GREEN = (6, 20, 12)      # #06140C  dark text on green (13:1)
TEXT_ON_RED = (255, 255, 255)    # white on red

# Themed UI text (skin text slots + system colours). Artwork keeps TEXT above.
TITLE_TEXT = (64, 255, 160)          # #40FFA0  active window titles, headings, hovered taskbar/tabs
TITLE_TEXT_INACTIVE = (118, 166, 142)  # #76A68E  inactive window titles (muted green)
UI_TEXT = (196, 255, 222)            # #C4FFDE  button, menu, tab and taskbar text (mint)
# Windows accent that WindowBlinds applies: colours the tray overflow flyout, toasts, etc.
ACCENT = (24, 102, 61)               # #18663D  only used if WindowBlinds "Apply Windows accent colour" is turned back on (it is off: flyout stays neutral grey)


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
