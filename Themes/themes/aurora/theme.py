"""Aurora - the northern lights: night-sky surfaces, aurora mint and deep emerald-teal.

Palette approved 13 Dec 2026: option A (aurora-mint primary, deep-teal gradient, aurora-violet close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Aurora"
AUTHOR = "Mark Doggett"
WORDMARK = "AURORA"
DESCRIPTION = "Northern-lights theme in glowing aurora green, deep teal and night-sky black, matching the Aurora WindowBlinds skin."
ABOUT = "Northern-lights green to deep teal"
TAGS = ["dark", "green", "sky", "nature"]
SKIN_NOTES = "original northern-lights artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): arctic night sky, blue-green black (Reactor's are neutral, Jungle's leaf green)
BG_0 = (5, 11, 12)         # #050B0C  taskbar / deepest
BG_1 = (9, 18, 20)         # #091214  window frame, start menu
BG_2 = (14, 26, 29)        # #0E1A1D  title bar
BG_3 = (22, 40, 44)        # #16282C  raised controls
BG_4 = (32, 55, 60)        # #20373C  control hover
LINE = (52, 86, 90)        # #34565A  borders
LINE_DIM = (30, 50, 54)    # #1E3236

# Approved 13 Dec 2026: option A (aurora-mint primary, deep-teal gradient, aurora-violet close)
GREEN = (64, 240, 164)              # #40F0A4
GREEN_HI = (150, 255, 206)          # #96FFCE
GREEN_LO = (24, 186, 120)           # #18BA78
GRAD_END = (10, 128, 116)           # #0A8074
GRAD_END_HI = (36, 176, 158)        # #24B09E
GRAD_END_LO = (6, 80, 74)           # #06504A
RED = (146, 84, 236)                # #9254EC
RED_HI = (196, 150, 255)            # #C496FF
RED_LO = (100, 50, 180)             # #6432B4
CAP_GREEN = (170, 255, 214)         # #AAFFD6
CAP_RED = (212, 186, 255)           # #D4BAFF
TITLE_TEXT = (150, 250, 200)        # #96FAC8
TITLE_TEXT_INACTIVE = (110, 146, 136)# #6E9288
UI_TEXT = (220, 250, 236)           # #DCFAEC
TEXT_ON_GREEN = (2, 28, 18)         # #021C12
TEXT_ON_RED = (255, 255, 255)       # #FFFFFF
SKIN_SELECTION = (10, 110, 86)      # #0A6E56
ACCENT = (14, 124, 100)             # #0E7C64
WARN = (255, 200, 70)               # #FFC846
WARN_LO = (204, 150, 30)            # #CC961E

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "aurora"    # northern-lights curtains over a pine-tree line

# Text / glyphs
TEXT = (240, 252, 246)     # #F0FCF6  primary text
TEXT_2 = (160, 190, 180)   # #A0BEB4  secondary text
TEXT_INACTIVE = (122, 150, 142)
TEXT_DISABLED = (70, 96, 90)

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (106, 132, 124)
SCROLL_THUMB = (62, 100, 96)
PROGRESS_SHEEN = (226, 255, 240)
PREVIEW_BG = (3, 7, 8)
CURSOR_FILL = (22, 42, 44)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 150      # reds and yellows -> aurora green; tuned in the icons phase
RECOLOR_COOL_HUE = 172      # greens and blues -> deep teal
RECOLOR_COOL_SAT = 0.85
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = 1         # aurora green -> teal the short way round the colour wheel


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (90, 126, 120)
EDGE_BUTTON_TINT = [0.8, 1.1, 0.95]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#4A645E",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFBA3C", "brightYellow": "#FFD888",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#D0E8DE",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.8, 1.05, 1.0)        # Steam's blue-grey -> night teal
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #34565a !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #0c6e56; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (4, 9, 9)
LAUNCHBOX_SURFACE_TINT = (0.8, 1.05, 1.0)
LAUNCHBOX_MID = (18, 76, 66)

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
