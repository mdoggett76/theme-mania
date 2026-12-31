"""Eclipse - a total solar eclipse: near-black warm surfaces, corona gold and deep orange.

Palette: first proposal, 28 Dec 2026 (not yet approved).
29 Dec 2026: TEXT_2 lifted a little (the taskbar date was just under 4.5:1); emblem, sounds and icon recolouring
added; the still is totality (frame 600); Terminal yellow set to corona gold.

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Eclipse"
AUTHOR = "Mark Doggett"
WORDMARK = "ECLIPSE"
DESCRIPTION = "Total-eclipse theme in corona yellows and oranges on near black, matching the Eclipse WindowBlinds skin."
ABOUT = "Corona gold to deep orange on warm black"
TAGS = ['dark', 'yellow', 'orange', 'space', 'sky']
SKIN_NOTES = "original solar-eclipse artwork"
SKIN_CATEGORY = "Sci-Fi"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (8, 7, 6)    # #080706
BG_1 = (14, 12, 10)    # #0E0C0A
BG_2 = (21, 18, 15)    # #15120F
BG_3 = (34, 29, 23)    # #221D17
BG_4 = (48, 41, 32)    # #302920
LINE = (94, 78, 54)    # #5E4E36
LINE_DIM = (50, 42, 30)    # #322A1E

GREEN = (255, 222, 120)    # #FFDE78
GREEN_HI = (255, 236, 177)    # #FFECB1
GREEN_LO = (189, 164, 89)    # #BDA459
GRAD_END = (240, 112, 20)    # #F07014
GRAD_END_HI = (244, 155, 90)    # #F49B5A
GRAD_END_LO = (163, 76, 14)    # #A34C0E
RED = (255, 100, 44)    # #FF642C
RED_HI = (255, 146, 107)    # #FF926B
RED_LO = (184, 72, 32)    # #B84820
CAP_GREEN = (255, 230, 154)    # #FFE69A
CAP_RED = (255, 131, 86)    # #FF8356
TITLE_TEXT = (255, 230, 154)    # #FFE69A
TITLE_TEXT_INACTIVE = (145, 137, 123)    # #91897B
UI_TEXT = (246, 234, 212)    # #F6EAD4
TEXT_ON_GREEN = (31, 27, 14)    # #1F1B0E
SKIN_SELECTION = (140, 70, 12)    # #8C460C
ACCENT = (190, 100, 16)    # #BE6410
TEXT_ON_RED = (31, 12, 5)    # #1F0C05

WARN = (255, 186, 60)      # #FFBA3C  amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "eclipse"    # the eclipsed Sun: corona, bright ring and the diamond (drawn by emblem.py in this folder)

# Text / glyphs
TEXT = (255, 250, 240)    # #FFFAF0
TEXT_2 = (174, 170, 162)    # #AEAAA2  (was #ABA69E: 4.48:1 as the date on the taskbar over a white window)
TEXT_INACTIVE = (133, 128, 121)    # #858079
TEXT_DISABLED = (87, 83, 78)    # #57534E

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (119, 115, 110)    # #77736E
SCROLL_THUMB = (107, 92, 70)    # #6B5C46
PROGRESS_SHEEN = (255, 248, 228)    # #FFF8E4
PREVIEW_BG = (6, 5, 4)    # #060504
CURSOR_FILL = (34, 29, 23)    # #221D17


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
# Tuned 29 Dec 2026. The first values (38 -> 26, direction +1) went the long way round the colour wheel, so icons
# came out green, red and pink; now everything stays between corona gold and deep orange.
RECOLOR_WARM_HUE = 46       # reds and yellows -> corona gold
RECOLOR_COOL_HUE = 20       # greens and blues -> deep orange
RECOLOR_COOL_SAT = 0.95
RECOLOR_COOL_VALUE = 0.88   # and a little darker, like the sky at totality, so icons keep light and dark parts
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (118, 105, 84)
EDGE_BUTTON_TINT = [1.2, 1.0, 0.8]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#50432F",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A68", "brightRed": "#FF96A0",
    "yellow": "#FFDE78", "brightYellow": "#FFECB1",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#DED3BE",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (1.2, 1.0, 0.8)
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #5E4E36 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #8C460C; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0600.png"    # totality: the corona over the city at dusk (frame 300 is the deep crescent)
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)
