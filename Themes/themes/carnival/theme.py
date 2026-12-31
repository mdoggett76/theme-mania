"""Carnival - circus and funfair at dusk: warm dark-maroon surfaces, big-top yellow, orange and red.

Palette: first proposal, 28 Dec 2026 (shown to the owner, no objection; not formally approved). Checked against the
rendered backdrop on 29 Dec 2026: one change, the close red (see RED).

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Carnival"
AUTHOR = "Mark Doggett"
WORDMARK = "CARNIVAL"
DESCRIPTION = "Circus and funfair theme in yellows, oranges and reds, matching the Carnival WindowBlinds skin."
ABOUT = "Big-top yellow to red on dusk maroon"
TAGS = ['dark', 'yellow', 'red', 'orange', 'fun']
SKIN_NOTES = "original circus and funfair artwork"
SKIN_CATEGORY = "Fantasy"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (16, 7, 6)    # #100706
BG_1 = (26, 12, 10)    # #1A0C0A
BG_2 = (36, 17, 14)    # #24110E
BG_3 = (56, 27, 21)    # #381B15
BG_4 = (76, 38, 29)    # #4C261D
LINE = (124, 66, 44)    # #7C422C
LINE_DIM = (70, 36, 25)    # #462419

GREEN = (255, 204, 20)    # #FFCC14
GREEN_HI = (255, 225, 119)    # #FFE177
GREEN_LO = (189, 151, 15)    # #BD970F
GRAD_END = (226, 36, 36)    # #E22424
GRAD_END_HI = (235, 102, 102)    # #EB6666
GRAD_END_LO = (154, 24, 24)    # #9A1818
# 29 Dec 2026: the close red was #FF543C; the white X on it read at only 3.2:1, the lowest of any theme. A slightly
# deeper tomato gives 3.9:1 (as Jurassic and Shipwrecked) and is still plainly more orange than the gradient's red.
RED = (238, 62, 40)    # #EE3E28
RED_HI = (243, 120, 105)    # #F37869
RED_LO = (171, 45, 29)    # #AB2D1D
CAP_GREEN = (255, 217, 79)    # #FFD94F
CAP_RED = (241, 101, 83)    # #F16553
TITLE_TEXT = (255, 217, 79)    # #FFD94F
TITLE_TEXT_INACTIVE = (154, 135, 122)    # #9A877A
UI_TEXT = (250, 232, 210)    # #FAE8D2
TEXT_ON_GREEN = (31, 24, 2)    # #1F1802
SKIN_SELECTION = (150, 40, 24)    # #962818
ACCENT = (196, 70, 20)    # #C44614
TEXT_ON_RED = (255, 255, 255)    # #FFFFFF

WARN = (255, 186, 60)      # #FFBA3C  amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "bigtop"     # a striped big top with a pennant, drawn by this theme's emblem.py

# Text / glyphs
TEXT = (255, 248, 238)    # #FFF8EE
TEXT_2 = (179, 164, 156)    # #B3A49C
TEXT_INACTIVE = (146, 126, 119)    # #927E77
TEXT_DISABLED = (97, 82, 77)    # #61524D

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (128, 114, 108)    # #80726C
SCROLL_THUMB = (134, 81, 61)    # #86513D
PROGRESS_SHEEN = (255, 245, 208)    # #FFF5D0
PREVIEW_BG = (11, 5, 4)    # #0B0504
CURSOR_FILL = (56, 27, 21)    # #381B15


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 46      # reds and yellows -> big-top yellow
RECOLOR_COOL_HUE = 14      # greens and blues -> tent red-orange
RECOLOR_COOL_SAT = 0.95
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = -1     # tuned 29 Dec 2026: yellow -> red the short way, through orange. It was +1, the long way
#                            round the colour wheel, which turned in-between colours pink and crimson (Xbox, C64 Forever)


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (144, 94, 76)
EDGE_BUTTON_TINT = [1.25, 0.9, 0.8]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#6E3A28",
    "green": "#5CD68A", "brightGreen": "#9AF0BA",
    "red": "#FF5A4E", "brightRed": "#FF8C80",          # real greens/blues so diffs and errors still read
    "yellow": "#FFCC14", "brightYellow": "#FFE177",    # the big-top yellow
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#E5D1BC",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (1.25, 0.9, 0.8)
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #7C422C !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #962818; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0300.png"
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)


# ---------------------------------------------------------------- credits
# Nothing in the Carnival backdrop needs a credit by licence: the scene is made in code, the performers are MakeHuman
# figures (CC0) and their movement is Mixamo motion used in the rendered video only (see CREDITS.md). They are named
# with thanks; Theme Mania shows CREDITS_NOTE and this list when Carnival is selected. No CREDITS_LICENCE_URL: the app
# labels that link "CC BY 4.0", which would be wrong here.
CREDITS_NOTE = ("The Carnival backdrop's performers are MakeHuman figures (public domain, CC0) in costumes made for Theme "
                "Mania. Their movement comes from Mixamo (Adobe) motion clips, used in the rendered video only. "
                "The showground, tent and rides are original. No credit is required; with thanks to:")
CREDITS = [
    dict(what="Performers' figures", title="MakeHuman system assets", author="the MakeHuman team",
         url="http://www.makehumancommunity.org"),
    dict(what="Figure builder", title="MPFB 2 (MakeHuman Plugin For Blender)", author="the MakeHuman community",
         url="https://static.makehumancommunity.org/mpfb.html"),
]
