"""Lightning - night thunderstorm: storm-navy and indigo surfaces, violet cloud glow and bright lightning yellow.

Palette: first proposal, 28 Dec 2026 (not yet approved).
29 Dec 2026: TEXT_2 and TEXT_INACTIVE lifted a little (taskbar date and inactive title were just under 4.5:1);
emblem, sounds and icon recolouring added; Terminal yellow and purple set to the theme's own.

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Lightning"
AUTHOR = "Mark Doggett"
WORDMARK = "LIGHTNING"
DESCRIPTION = "Thunderstorm theme in dark blues and purples with bright lightning-yellow highlights, matching the Lightning WindowBlinds skin."
ABOUT = "Lightning yellow to storm violet"
TAGS = ['dark', 'blue', 'purple', 'yellow', 'sky']
SKIN_NOTES = "original thunderstorm artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (7, 8, 20)    # #070814
BG_1 = (12, 14, 32)    # #0C0E20
BG_2 = (18, 21, 46)    # #12152E
BG_3 = (29, 33, 68)    # #1D2144
BG_4 = (42, 47, 92)    # #2A2F5C
LINE = (74, 78, 140)    # #4A4E8C
LINE_DIM = (40, 43, 81)    # #282B51

GREEN = (255, 226, 48)    # #FFE230
GREEN_HI = (255, 238, 135)    # #FFEE87
GREEN_LO = (189, 167, 36)    # #BDA724
GRAD_END = (112, 70, 232)    # #7046E8
GRAD_END_HI = (155, 126, 239)    # #9B7EEF
GRAD_END_LO = (76, 48, 158)    # #4C309E
RED = (190, 124, 255)    # #BE7CFF
RED_HI = (210, 163, 255)    # #D2A3FF
STATUS_BAD = (255, 138, 154) # #FF8A9A  "something is wrong" in the other Mania programs: RED_HI is not a red here
RED_LO = (137, 89, 184)    # #8959B8
CAP_GREEN = (255, 233, 100)    # #FFE964
CAP_RED = (203, 150, 255)    # #CB96FF
TITLE_TEXT = (255, 233, 100)    # #FFE964
TITLE_TEXT_INACTIVE = (131, 133, 158)    # #83859E
UI_TEXT = (224, 224, 250)    # #E0E0FA
TEXT_ON_GREEN = (31, 27, 6)    # #1F1B06
SKIN_SELECTION = (58, 44, 150)    # #3A2C96
ACCENT = (84, 60, 190)    # #543CBE
TEXT_ON_RED = (23, 15, 31)    # #170F1F

WARN = (255, 186, 60)      # #FFBA3C  amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "bolt"    # a bolt of lightning out of a violet storm cloud (drawn by emblem.py in this folder)

# Text / glyphs
TEXT = (244, 244, 255)    # #F4F4FF
TEXT_2 = (169, 171, 190)    # #A9ABBE  (was #A2A4B8: 4.3:1 as the date on the taskbar over a white window)
TEXT_INACTIVE = (130, 132, 155)    # #82849B  (was #7E8098: 4.47:1 on the inactive title bar)
TEXT_DISABLED = (81, 83, 105)    # #515369

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (113, 115, 134)    # #717386
SCROLL_THUMB = (88, 92, 149)    # #585C95
PROGRESS_SHEEN = (255, 249, 214)    # #FFF9D6
PREVIEW_BG = (5, 6, 14)    # #05060E
CURSOR_FILL = (29, 33, 68)    # #1D2144


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 50       # reds and yellows -> lightning yellow
RECOLOR_COOL_HUE = 252      # greens and blues -> storm indigo-violet (tuned 29 Dec 2026: was 262, all violet)
RECOLOR_COOL_SAT = 0.75
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1      # yellow -> violet by way of magenta (the storm's glow), not through green


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (101, 105, 157)
EDGE_BUTTON_TINT = [0.9, 0.92, 1.25]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#40457E",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFE230", "brightYellow": "#FFEE87",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#BE7CFF", "brightPurple": "#D2A3FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#CACBE7",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.9, 0.92, 1.25)
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #4A4E8C !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #3A2C96; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0300.png"
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)
