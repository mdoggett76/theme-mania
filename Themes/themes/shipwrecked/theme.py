"""Shipwrecked - a desert-island cove: deep-sea navy surfaces, sun gold and ocean blue.

Palette approved 13 Dec 2026: option B (lagoon-turquoise primary, sand-gold gradient, coral close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Shipwrecked"
AUTHOR = "Mark Doggett"
WORDMARK = "SHIPWRECKED"
DESCRIPTION = "Tropical theme in lagoon turquoise, sand gold and deep-sea navy, matching the Shipwrecked WindowBlinds skin."
ABOUT = "Lagoon turquoise to sand gold on navy"
TAGS = ["dark", "yellow", "blue", "nature"]
SKIN_NOTES = "original desert-island artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): deep water off the reef, navy tinted
BG_0 = (6, 13, 21)         # #060D15  taskbar / deepest
BG_1 = (10, 21, 33)        # #0A1521  window frame, start menu
BG_2 = (15, 30, 46)        # #0F1E2E  title bar
BG_3 = (24, 45, 67)        # #182D43  raised controls
BG_4 = (34, 61, 89)        # #223D59  control hover
LINE = (58, 90, 122)       # #3A5A7A  borders
LINE_DIM = (33, 52, 74)    # #21344A

# Approved 13 Dec 2026: option B (lagoon-turquoise primary, sand-gold gradient, coral close)
GREEN = (40, 204, 222)              # #28CCDE
GREEN_HI = (124, 234, 246)          # #7CEAF6
GREEN_LO = (14, 152, 178)           # #0E98B2
GRAD_END = (232, 172, 40)           # #E8AC28
GRAD_END_HI = (255, 208, 104)       # #FFD068
GRAD_END_LO = (168, 114, 14)        # #A8720E
RED = (232, 78, 60)                 # #E84E3C
RED_HI = (255, 138, 118)            # #FF8A76
RED_LO = (170, 44, 32)              # #AA2C20
CAP_GREEN = (160, 240, 250)         # #A0F0FA
CAP_RED = (255, 160, 146)           # #FFA092
TITLE_TEXT = (132, 230, 244)        # #84E6F4
TITLE_TEXT_INACTIVE = (126, 150, 160)# #7E96A0
UI_TEXT = (232, 246, 250)           # #E8F6FA
TEXT_ON_GREEN = (2, 26, 32)         # #021A20
TEXT_ON_RED = (255, 255, 255)       # #FFFFFF
SKIN_SELECTION = (14, 100, 130)     # #0E6482
ACCENT = (20, 112, 140)             # #14708C
WARN = (255, 140, 60)               # #FF8C3C
WARN_LO = (204, 96, 24)             # #CC6018

# Faint gradient wash on title bar / taskbar (alpha 0-255)
GRADIENT_SHARP = 1.6         # turquoise -> gold would pass through sage green: keep the blend zone narrow

TINT_EDGE = 34
TINT_FAR = 10
TASKBAR_LEFT_WASH = (GREEN_LO, 70)   # 16 Dec 2026: the left of the taskbar looked navy - a lighter turquoise

CAPTION_STYLE = "plate"
START_EMBLEM = "helm"    # a ship's wheel

# Text / glyphs
TEXT = (246, 248, 246)     # #F6F8F6  primary text
TEXT_2 = (172, 186, 196)   # #ACBAC4  secondary text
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
RECOLOR_WARM_HUE = 44       # reds and yellows -> sun gold; tuned in the icons phase
RECOLOR_COOL_HUE = 188      # greens and blues -> lagoon turquoise (option B)
RECOLOR_COOL_SAT = 0.9
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = 1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (96, 116, 140)
EDGE_BUTTON_TINT = [1.1, 1.0, 0.85]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#4C5C70",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFBA3C", "brightYellow": "#FFD888",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#28CCDE", "brightCyan": "#7CEAF6",
    "white": "#D0DCE8",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.85, 0.97, 1.15)      # Steam's blue-grey -> deep-sea navy
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #3a5a7a !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #125896; color: #ffffff; }}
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

# Theme Mania shows CREDITS_NOTE and this list when Shipwrecked is selected, and they go in the theme's CREDITS.md.
# (The Poly Haven sky, sand and rocks are CC0 and need no credit.)
CREDITS_NOTE = ("The Shipwrecked backdrop uses these 3D models, used under Creative Commons Attribution 4.0 (CC BY 4.0) "
                "and modified (the ship wrecked: foremast removed, main topmast broken, flags removed, paint weathered; "
                "palms and plants re-lit and made to sway; the dolphins' path and leap made in the scene):")
CREDITS = [
    dict(what="Wreck", title="Aleksandr class archipelago frigate", author="Museovirasto Museiverket Finnish Heritage Agency",
         url="https://sketchfab.com/3d-models/f82f40ca04d84a24868a453c4e3a16c2"),
    dict(what="Dolphins", title="Dolphin", author="Alex_Pfe",
         url="https://sketchfab.com/3d-models/c24dc835a6aa4d3c827450513525cdb8"),
    dict(what="Palms", title="Realistic Palm Tree 2 Free", author="Next Spring",
         url="https://sketchfab.com/3d-models/d05c8ffb6ec64a7184c4b673e21f7224"),
    dict(what="Palm (front)", title="Realistic Palm Tree 4 Free", author="Next Spring",
         url="https://sketchfab.com/3d-models/917c18d6b2d04d33950dea6e20bc074f"),
    dict(what="Plants", title="Tropical Plants Pack M02P", author="MozzarellaARC",
         url="https://sketchfab.com/3d-models/2f093afb792742438f0f7ba7eaab90f0"),
]
CREDITS_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
