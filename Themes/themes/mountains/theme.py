"""Mountains - the high Alps: blue-slate surfaces, snow white and deep alpine blue.

Palette: first proposal, 28 Dec 2026 (not yet approved).
29 Dec 2026: TEXT_2 lifted (the taskbar date was 4.2:1); GREEN_LO, the pressed colour, is now a snow-shadow blue
instead of neutral grey; emblem, sounds and icon recolouring added.

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Mountains"
AUTHOR = "Mark Doggett"
WORDMARK = "MOUNTAINS"
DESCRIPTION = "Alpine theme in snow white and mountain blues, matching the Mountains WindowBlinds skin."
ABOUT = "Snow white to alpine blue on slate"
TAGS = ['dark', 'blue', 'white', 'nature']
SKIN_NOTES = "original alpine artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (9, 12, 20)    # #090C14
BG_1 = (15, 20, 32)    # #0F1420
BG_2 = (22, 29, 46)    # #161D2E
BG_3 = (34, 45, 70)    # #222D46
BG_4 = (47, 62, 94)    # #2F3E5E
LINE = (76, 96, 136)    # #4C6088
LINE_DIM = (42, 54, 79)    # #2A364F

GREEN = (236, 243, 252)    # #ECF3FC
GREEN_HI = (244, 248, 253)    # #F4F8FD
GREEN_LO = (168, 186, 212)    # #A8BAD4  snow in shadow (was neutral grey #AFB4BA, which read as disabled)
GRAD_END = (44, 96, 214)    # #2C60D6
GRAD_END_HI = (107, 144, 226)    # #6B90E2
GRAD_END_LO = (30, 65, 146)    # #1E4192
RED = (96, 168, 255)    # #60A8FF
RED_HI = (144, 194, 255)    # #90C2FF
STATUS_BAD = (255, 122, 122) # #FF7A7A  "something is wrong" in the other Mania programs: RED_HI is not a red here
RED_LO = (69, 121, 184)    # #4579B8
CAP_GREEN = (241, 246, 253)    # #F1F6FD
CAP_RED = (128, 185, 255)    # #80B9FF
TITLE_TEXT = (241, 246, 253)    # #F1F6FD
TITLE_TEXT_INACTIVE = (131, 141, 157)    # #838D9D
UI_TEXT = (220, 232, 248)    # #DCE8F8
TEXT_ON_GREEN = (28, 29, 30)    # #1C1D1E
SKIN_SELECTION = (30, 70, 160)    # #1E46A0
ACCENT = (40, 96, 190)    # #2860BE
TEXT_ON_RED = (12, 20, 31)    # #0C141F

WARN = (255, 186, 60)      # #FFBA3C  amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "peak"    # a snow-capped peak above a band of cloud (drawn by emblem.py in this folder)

# Text / glyphs
TEXT = (244, 248, 255)    # #F4F8FF
TEXT_2 = (174, 180, 193)    # #AEB4C1  (was #A4ABB9: 4.2:1 as the date on the taskbar over a white window)
TEXT_INACTIVE = (128, 136, 153)    # #808899
TEXT_DISABLED = (84, 90, 105)    # #545A69

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (115, 121, 134)    # #737986
SCROLL_THUMB = (90, 109, 146)    # #5A6D92
PROGRESS_SHEEN = (251, 253, 254)    # #FBFDFE
PREVIEW_BG = (6, 8, 14)    # #06080E
CURSOR_FILL = (34, 45, 70)    # #222D46


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
# Tuned 29 Dec 2026. The first values (214 -> 220, direction -1) went the long way round the colour wheel, so icons
# came out purple and pink and greys got a rainbow wash; now everything stays between sky blue and deep alpine blue.
RECOLOR_WARM_HUE = 224      # reds and yellows -> deep alpine blue
RECOLOR_COOL_HUE = 208      # greens and blues -> sky blue
RECOLOR_COOL_SAT = 0.5      # muted: snow and haze
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (103, 120, 154)
EDGE_BUTTON_TINT = [0.85, 0.95, 1.22]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#43567B",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFBA3C", "brightYellow": "#FFD888",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#C7D4E6",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.85, 0.95, 1.22)
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #4C6088 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #1E46A0; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0300.png"    # the summit and a few island peaks above the cloud sea
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)
