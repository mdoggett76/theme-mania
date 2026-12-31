"""Flight - above the clouds: slate sky-grey surfaces, sky blue and cloud white.

Palette approved 13 Dec 2026: option A (sky-blue primary, cloud-white gradient, beacon-red close).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Flight"
AUTHOR = "Mark Doggett"
WORDMARK = "FLIGHT"
DESCRIPTION = "Sky theme in cloud white, sky blue and slate storm-grey, matching the Flight WindowBlinds skin."
ABOUT = "Sky blue to cloud white on storm grey"
TAGS = ["dark", "blue", "white", "sky"]
SKIN_NOTES = "original cloudscape artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): storm-cloud slate, grey-blue (Glacial's are deep navy, Aqua's teal)
BG_0 = (12, 17, 24)        # #0C1118  taskbar / deepest
BG_1 = (19, 26, 36)        # #131A24  window frame, start menu
BG_2 = (27, 36, 49)        # #1B2431  title bar
BG_3 = (40, 52, 69)        # #283445  raised controls
BG_4 = (55, 70, 92)        # #37465C  control hover
# The taskbar is lifted to a lighter, bluer sky slate (asked 27 Dec 2026: the near-black bar was too dark and
# too grey for this backdrop). Everything else keeps the surfaces above.
TASKBAR_BG = (40, 74, 118)          # #284A76  taskbar
TASKBAR_HOVER = (74, 116, 170)      # #4A74AA  task button hover (lighter than the bar)
TASKBAR_ACTIVE = (60, 100, 152)     # #3C6498  task button of the active window
LINE = (84, 102, 128)      # #546680  borders
LINE_DIM = (48, 60, 78)    # #303C4E

# Approved 13 Dec 2026: option A (sky-blue primary, cloud-white gradient, beacon-red close)
GREEN = (116, 192, 255)             # #74C0FF
GREEN_HI = (170, 218, 255)          # #AADAFF
GREEN_LO = (64, 146, 226)           # #4092E2
GRAD_END = (232, 240, 250)          # #E8F0FA
GRAD_END_HI = (255, 255, 255)       # #FFFFFF
GRAD_END_LO = (150, 168, 192)       # #96A8C0
RED = (214, 36, 48)                 # #D62430
RED_HI = (255, 96, 104)             # #FF6068
RED_LO = (150, 18, 28)              # #96121C
CAP_GREEN = (190, 226, 255)         # #BEE2FF
CAP_RED = (255, 150, 156)           # #FF969C
TITLE_TEXT = (186, 222, 255)        # #BADEFF
TITLE_TEXT_INACTIVE = (130, 144, 164)# #8290A4
UI_TEXT = (228, 238, 250)           # #E4EEFA
TEXT_ON_GREEN = (6, 22, 40)         # #061628
TEXT_ON_RED = (255, 255, 255)       # #FFFFFF
SKIN_SELECTION = (40, 100, 170)     # #2864AA
ACCENT = (48, 116, 190)             # #3074BE
WARN = (255, 190, 60)               # #FFBE3C
WARN_LO = (204, 140, 20)            # #CC8C14

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "plane"    # a jet climbing through the sky with contrails

# Text / glyphs
TEXT = (242, 248, 255)     # #F2F8FF  primary text
TEXT_2 = (172, 184, 200)   # #ACB8C8  secondary text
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


_BLUE = GREEN                 # the Windows accent follows the theme's blue, not its white gradient end
_BLUE_LO = GREEN_LO
ACCENT_SHADES = [_mix(_BLUE, (255, 255, 255), 0.45), _mix(_BLUE, (255, 255, 255), 0.2), _BLUE, _BLUE_LO,
                 _mix(_BLUE_LO, BG_0, 0.5), _mix(_BLUE_LO, BG_0, 0.7), _mix(_BLUE_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 214      # reds and yellows -> sky blue; tuned in the icons phase
RECOLOR_COOL_HUE = 206      # greens and blues -> pale sky
RECOLOR_COOL_SAT = 0.45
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
STEAM_SURFACE_TINT = (0.95, 1.0, 1.1)        # Steam's blue-grey -> storm slate
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #546680 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #185496; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (6, 9, 14)
LAUNCHBOX_SURFACE_TINT = (0.95, 1.0, 1.1)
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
