"""Lava - volcanic: basalt-black surfaces, molten orange and deep magma red.

Palette approved 13 Dec 2026: option A (molten orange primary, crimson close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Lava"
AUTHOR = "Mark Doggett"
WORDMARK = "LAVA"
DESCRIPTION = "Volcanic theme in molten orange, magma red and basalt black, matching the Lava WindowBlinds skin."
ABOUT = "Molten orange to magma red on basalt"
TAGS = ["dark", "red", "orange", "nature"]
SKIN_NOTES = "original volcanic artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): cooled basalt, warm-tinted black (Reactor's are neutral grey)
BG_0 = (12, 9, 8)          # #0C0908  taskbar / deepest
BG_1 = (21, 15, 13)        # #150F0D  window frame, start menu
BG_2 = (30, 22, 19)        # #1E1613  title bar
BG_3 = (45, 33, 28)        # #2D211C  raised controls
BG_4 = (61, 45, 38)        # #3D2D26  control hover
LINE = (88, 62, 50)        # #583E32  borders
LINE_DIM = (54, 39, 32)    # #362720

# Approved 13 Dec 2026: option A (molten orange primary, crimson close)
GREEN = (255, 112, 24)     # #FF7018
GREEN_HI = (255, 168, 84)     # #FFA854
GREEN_LO = (204, 74, 10)      # #CC4A0A
GRAD_END = (170, 22, 14)      # #AA160E
GRAD_END_HI = (226, 60, 36)      # #E23C24
GRAD_END_LO = (116, 12, 8)       # #740C08
RED = (196, 20, 44)      # #C4142C
RED_HI = (255, 76, 96)      # #FF4C60
RED_LO = (142, 10, 30)      # #8E0A1E
CAP_GREEN = (255, 196, 140)    # #FFC48C
CAP_RED = (255, 140, 150)    # #FF8C96
TITLE_TEXT = (255, 178, 110)    # #FFB26E
TITLE_TEXT_INACTIVE = (160, 120, 100)    # #A07864
UI_TEXT = (255, 228, 210)    # #FFE4D2
TEXT_ON_GREEN = (28, 10, 2)        # #1C0A02
SKIN_SELECTION = (150, 48, 8)       # #963008
ACCENT = (150, 60, 16)      # #963C10
TEXT_ON_RED = (255, 255, 255)

WARN = (255, 214, 64)      # #FFD640  sulphur yellow: warnings, paused progress (amber would sit on the orange)
WARN_LO = (200, 160, 24)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 40
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "volcano"    # a basalt cone with a glowing crater and a lava fountain

# Text / glyphs
TEXT = (250, 242, 236)     # #FAF2EC  primary text
TEXT_2 = (186, 168, 158)   # #BAA89E  secondary text
TEXT_INACTIVE = (150, 132, 122)
TEXT_DISABLED = (96, 80, 72)

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (130, 114, 106)
SCROLL_THUMB = (104, 80, 68)
PROGRESS_SHEEN = (255, 236, 210)
PREVIEW_BG = (8, 6, 5)
CURSOR_FILL = (48, 32, 26)


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GREEN, (255, 255, 255), 0.2), GREEN, _mix(GREEN, GRAD_END, 0.5), GRAD_END,
                 _mix(GRAD_END, BG_0, 0.55), _mix(GRAD_END, BG_0, 0.75), _mix(GRAD_END, BG_0, 0.9)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 22       # reds and yellows -> molten orange
RECOLOR_COOL_HUE = 2        # greens and blues -> magma red
RECOLOR_COOL_SAT = 1.0
RECOLOR_COOL_VALUE = 0.62   # light blues would turn salmon pink: darken them to a deep red
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (120, 96, 86)
EDGE_BUTTON_TINT = [1.0, 0.7, 0.5]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#5E4E46",
    "green": "#7CCF5A", "brightGreen": "#A8E890",                # real greens/blues so diffs and errors still read
    "red": "#FF4A3A", "brightRed": "#FF8A7A",
    "yellow": "#FFD640", "brightYellow": "#FFE688",
    "blue": "#4F8CFF", "brightBlue": "#8FB4FF",
    "purple": "#C77BFF", "brightPurple": "#DCA6FF",
    "cyan": "#3ACFE0", "brightCyan": "#90EEF8",
    "white": "#DCCFC6",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (1.25, 0.9, 0.75)        # Steam's blue-grey -> warm basalt
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #583e32 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #962c0c; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (10, 7, 6)
LAUNCHBOX_SURFACE_TINT = (1.25, 0.9, 0.75)
LAUNCHBOX_MID = (72, 36, 22)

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
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=6)
