"""Nightmare - a haunted night forest: blue-violet black surfaces, spectral purple and midnight blue.

Palette approved 13 Dec 2026: option A (spectral violet primary, midnight-blue gradient, blood-red close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Nightmare"
AUTHOR = "Mark Doggett"
WORDMARK = "NIGHTMARE"
DESCRIPTION = "Spooky night theme in spectral purple, midnight blue and haunted black, matching the Nightmare WindowBlinds skin."
ABOUT = "Spectral purple to midnight blue"
TAGS = ["dark", "purple", "blue", "spooky"]
SKIN_NOTES = "original haunted-forest artwork"
SKIN_CATEGORY = "Fantasy"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): night sky through the trees, blue-violet tinted
BG_0 = (8, 7, 16)          # #080710  taskbar / deepest
BG_1 = (14, 12, 26)        # #0E0C1A  window frame, start menu
BG_2 = (21, 18, 38)        # #151226  title bar
BG_3 = (33, 28, 56)        # #211C38  raised controls
BG_4 = (46, 39, 76)        # #2E274C  control hover
LINE = (72, 60, 112)       # #483C70  borders
LINE_DIM = (42, 36, 68)    # #2A2444

# Approved 13 Dec 2026: option A (spectral violet primary, midnight-blue gradient, blood-red close)
GREEN = (170, 110, 255)             # #AA6EFF
GREEN_HI = (206, 166, 255)          # #CEA6FF
GREEN_LO = (124, 70, 214)           # #7C46D6
GRAD_END = (40, 56, 176)            # #2838B0
GRAD_END_HI = (86, 104, 232)        # #5668E8
GRAD_END_LO = (24, 32, 112)         # #182070
RED = (196, 22, 56)                 # #C41638
RED_HI = (255, 84, 116)             # #FF5474
RED_LO = (138, 12, 38)              # #8A0C26
CAP_GREEN = (214, 190, 255)         # #D6BEFF
CAP_RED = (255, 150, 170)           # #FF96AA
TITLE_TEXT = (200, 176, 255)        # #C8B0FF
TITLE_TEXT_INACTIVE = (126, 116, 160)# #7E74A0
UI_TEXT = (230, 224, 255)           # #E6E0FF
TEXT_ON_GREEN = (14, 6, 30)         # #0E061E
TEXT_ON_RED = (255, 255, 255)       # #FFFFFF
SKIN_SELECTION = (76, 40, 150)      # #4C2896
ACCENT = (92, 58, 172)              # #5C3AAC
WARN = (255, 150, 40)               # #FF9628
WARN_LO = (200, 104, 16)            # #C86810

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "owl"    # an owl's face with glowing eyes

# Text / glyphs
TEXT = (240, 236, 255)     # #F0ECFF  primary text
TEXT_2 = (170, 162, 200)   # #AAA2C8  secondary text
TEXT_INACTIVE = (132, 124, 164)
TEXT_DISABLED = (80, 72, 108)

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (116, 108, 148)
SCROLL_THUMB = (84, 72, 128)
PROGRESS_SHEEN = (240, 232, 255)
PREVIEW_BG = (5, 4, 10)
CURSOR_FILL = (36, 30, 60)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 272      # reds and yellows -> spectral violet; tuned in the icons phase
RECOLOR_COOL_HUE = 228      # greens and blues -> midnight blue
RECOLOR_COOL_SAT = 0.8
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (110, 100, 146)
EDGE_BUTTON_TINT = [0.95, 0.85, 1.15]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#5A5276",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFBA3C", "brightYellow": "#FFD888",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56C8E6", "brightCyan": "#9EE2F2",
    "white": "#D8D2EC",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.95, 0.85, 1.25)      # Steam's blue-grey -> haunted violet
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #483c70 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #4c2896; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (7, 6, 13)
LAUNCHBOX_SURFACE_TINT = (0.95, 0.85, 1.25)
LAUNCHBOX_MID = (60, 40, 104)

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

# ---------------------------------------------------------------- credits
# Third-party models in the backdrop. CC BY 4.0 requires the credit to be shown wherever the theme is offered: the
# Theme Mania shows CREDITS_NOTE and this list when Nightmare is selected, and they go in the theme's CREDITS.md.
# (The Poly Haven trunks, roots, stump, ferns and sky are CC0 and need no credit.)
CREDITS_NOTE = ("The Nightmare backdrop uses these 3D models, used under Creative Commons Attribution 4.0 (CC BY 4.0) "
                "and modified (re-lit, recoloured, posed; the owl's perch removed, the bat's wing beat made in the scene):")
CREDITS = [
    dict(what="Owl", title="Great Horned Owl", author="cmp_innovation_studio",
         url="https://sketchfab.com/3d-models/6e64e602bc7447afacdf63669128f367"),
    dict(what="Bat", title="Bat", author="theice9",
         url="https://sketchfab.com/3d-models/8719886cf8f645ca9d53d766976baf9c"),
    dict(what="Trees", title="Dead tree", author="YN14R",
         url="https://sketchfab.com/3d-models/3db412498aec432da8687afe37cc32bb"),
]
CREDITS_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
