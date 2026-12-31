"""Glacial - polar sea: deep ocean-navy surfaces, ice white and glacier blue.

Palette approved 13 Dec 2026: option B (glacier cyan primary, ice-white close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Glacial"
AUTHOR = "Mark Doggett"
WORDMARK = "GLACIAL"
DESCRIPTION = "Arctic theme in ice white, glacier blue and deep polar navy, matching the Glacial WindowBlinds skin."
ABOUT = "Glacier blue to polar navy"
TAGS = ["dark", "blue", "white", "nature"]
SKIN_NOTES = "original arctic ice artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): deep polar water, blue-tinted (Aqua's are teal, Reactor's neutral)
BG_0 = (7, 11, 17)         # #070B11  taskbar / deepest
BG_1 = (12, 19, 29)        # #0C131D  window frame, start menu
BG_2 = (18, 28, 41)        # #121C29  title bar
BG_3 = (29, 43, 61)        # #1D2B3D  raised controls
BG_4 = (41, 59, 82)        # #293B52  control hover
LINE = (64, 88, 116)       # #405874  borders
LINE_DIM = (38, 53, 72)    # #263548

# Approved 13 Dec 2026: option B (glacier cyan primary, ice-white close)
GREEN = (86, 206, 246)     # #56CEF6
GREEN_HI = (160, 232, 255)    # #A0E8FF
GREEN_LO = (40, 156, 204)     # #289CCC
GRAD_END = (28, 76, 196)      # #1C4CC4
GRAD_END_HI = (84, 128, 240)     # #5480F0
GRAD_END_LO = (16, 48, 138)      # #10308A
RED = (232, 242, 252)    # #E8F2FC
RED_HI = (255, 255, 255)    # #FFFFFF
STATUS_BAD = (255, 122, 122) # #FF7A7A  "something is wrong" in the other Mania programs: RED_HI is not a red here
RED_LO = (176, 196, 216)    # #B0C4D8
CAP_GREEN = (150, 226, 255)    # #96E2FF
CAP_RED = (236, 244, 252)    # #ECF4FC
TITLE_TEXT = (150, 226, 255)    # #96E2FF
TITLE_TEXT_INACTIVE = (120, 146, 170)    # #7892AA
UI_TEXT = (214, 236, 250)    # #D6ECFA
TEXT_ON_GREEN = (4, 22, 34)        # #041622
SKIN_SELECTION = (20, 70, 140)      # #14468C
ACCENT = (30, 110, 160)     # #1E6EA0
TEXT_ON_RED = (10, 24, 44)          # dark glyph on the ice-white close plate

WARN = (255, 186, 60)      # #FFBA3C  polar-sun amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "crystal"    # a six-armed ice crystal

# Text / glyphs
TEXT = (242, 248, 255)     # #F2F8FF  primary text
TEXT_2 = (166, 182, 200)   # #A6B6C8  secondary text
TEXT_INACTIVE = (128, 144, 162)
TEXT_DISABLED = (76, 92, 112)

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (112, 128, 146)
SCROLL_THUMB = (78, 100, 128)
PROGRESS_SHEEN = (236, 248, 255)
PREVIEW_BG = (5, 8, 12)
CURSOR_FILL = (30, 44, 62)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 222      # reds and yellows -> deep sapphire (the close is ice white, so no red); tuned in the icons phase
RECOLOR_COOL_HUE = 205      # greens and blues -> glacier blue
RECOLOR_COOL_SAT = 0.6
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (96, 116, 140)
EDGE_BUTTON_TINT = [0.8, 0.95, 1.1]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#4C5C70",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFBA3C", "brightYellow": "#FFD888",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#D0DCE8",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.85, 0.95, 1.2)       # Steam's blue-grey -> polar navy
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #405874 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #185496; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (6, 9, 14)
LAUNCHBOX_SURFACE_TINT = (0.85, 0.95, 1.2)
LAUNCHBOX_MID = (28, 56, 90)

BIGBOX_PULSE_FROM = _hx(GREEN_LO)

STARTUP_BAND = "#D8" + _hx(BG_0)
STARTUP_BAR = [("#" + _hx(GREEN_HI), "0"), ("#" + _hx(GREEN), "0.5"), ("#" + _hx(GRAD_END), "1")]
STARTUP_HEADING = "#" + _hx(TITLE_TEXT)
STARTUP_GLOW = "#" + _hx(GREEN)
STARTUP_TEXT = "#" + _hx(UI_TEXT)
PAUSE_HOVER = "#70" + _hx(SKIN_SELECTION)
PAUSE_SELECTED = "#FF" + _hx(SKIN_SELECTION)

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0300.png"
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)
