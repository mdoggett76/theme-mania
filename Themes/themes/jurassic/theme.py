"""Jurassic - a dinosaur meadow: dark fern-olive surfaces, light green, amber yellow and red.

Palette: first proposal, 28 Dec 2026 (shown to the owner, no objection; not formally approved). Checked against the
rendered backdrop on 29 Dec 2026: no palette colour changed.

Palette names are roles kept from the first theme:
  GREEN    = primary accent and the start of the signature gradient
  GRAD_END = the end of the gradient
  RED      = close / alert
"""
NAME = "Jurassic"
AUTHOR = "Mark Doggett"
WORDMARK = "JURASSIC"
DESCRIPTION = "Dinosaur theme in light greens with reds and yellows, matching the Jurassic WindowBlinds skin."
ABOUT = "Fern green to amber on dark olive"
TAGS = ['dark', 'green', 'red', 'yellow', 'nature']
SKIN_NOTES = "original prehistoric artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (9, 13, 7)    # #090D07
BG_1 = (15, 21, 11)    # #0F150B
BG_2 = (22, 30, 16)    # #161E10
BG_3 = (34, 46, 25)    # #222E19
BG_4 = (47, 63, 35)    # #2F3F23
LINE = (78, 104, 56)    # #4E6838
LINE_DIM = (43, 58, 31)    # #2B3A1F

GREEN = (156, 230, 110)    # #9CE66E
GREEN_HI = (198, 240, 171)    # #C6F0AB
GREEN_LO = (115, 170, 81)    # #73AA51
GRAD_END = (240, 196, 44)    # #F0C42C
GRAD_END_HI = (244, 214, 107)    # #F4D66B
GRAD_END_LO = (163, 133, 30)    # #A3851E
RED = (236, 64, 48)    # #EC4030
RED_HI = (242, 121, 110)    # #F2796E
RED_LO = (170, 46, 35)    # #AA2E23
CAP_GREEN = (181, 236, 146)    # #B5EC92
CAP_RED = (240, 102, 89)    # #F06659
TITLE_TEXT = (181, 236, 146)    # #B5EC92
TITLE_TEXT_INACTIVE = (134, 146, 125)    # #86927D
UI_TEXT = (226, 240, 214)    # #E2F0D6
TEXT_ON_GREEN = (19, 28, 13)    # #131C0D
SKIN_SELECTION = (48, 104, 40)    # #306828
ACCENT = (70, 140, 50)    # #468C32
TEXT_ON_RED = (255, 255, 255)    # #FFFFFF

WARN = (255, 186, 60)      # #FFBA3C  amber: warnings, paused progress
WARN_LO = (200, 130, 20)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 34
TINT_FAR = 10

CAPTION_STYLE = "plate"
START_EMBLEM = "sauropod"   # a long-necked sauropod in front of a low red sun, drawn by this theme's emblem.py

# Text / glyphs
TEXT = (246, 252, 240)    # #F6FCF0
TEXT_2 = (165, 174, 158)    # #A5AE9E
TEXT_INACTIVE = (129, 139, 122)    # #818B7A
TEXT_DISABLED = (85, 92, 79)    # #555C4F

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (116, 123, 110)    # #747B6E
SCROLL_THUMB = (92, 116, 72)    # #5C7448
PROGRESS_SHEEN = (235, 250, 226)    # #EBFAE2
PREVIEW_BG = (6, 9, 5)    # #060905
CURSOR_FILL = (34, 46, 25)    # #222E19


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


ACCENT_SHADES = [_mix(GRAD_END, (255, 255, 255), 0.45), _mix(GRAD_END, (255, 255, 255), 0.2), GRAD_END, GRAD_END_LO,
                 _mix(GRAD_END_LO, BG_0, 0.5), _mix(GRAD_END_LO, BG_0, 0.7), _mix(GRAD_END_LO, BG_0, 0.88)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 4      # reds and yellows; to be tuned in the icons phase
RECOLOR_COOL_HUE = 104      # greens and blues
RECOLOR_COOL_SAT = 0.7
RECOLOR_SPLIT_HUE = 180
RECOLOR_DIRECTION = 1


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps (tuned after approval)
EDGE_INACTIVE_LINE = (105, 127, 86)
EDGE_BUTTON_TINT = [0.9, 1.15, 0.8]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#455C32",
    "green": "#8ADC5A", "brightGreen": "#C6F0AB",      # the meadow's light green
    "red": "#F2594A", "brightRed": "#F58F85",          # real reds/blues so errors and diffs still read
    "yellow": "#F0C42C", "brightYellow": "#F4D66B",
    "blue": "#3F8CFF", "brightBlue": "#8FB8FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#56CEF6", "brightCyan": "#A0E8FF",
    "white": "#CDDBC1",
}

STEAM_BELL = WARN
STEAM_SURFACE_TINT = (0.9, 1.15, 0.8)
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #4E6838 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #306828; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

FENCES_NOTES = "Fences colours are applied automatically (FENCES below)."
BACKDROP_STILL = "still_0300.png"
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)


# ---------------------------------------------------------------- credits
# Third-party models in the backdrop. CC BY 4.0 requires the credit to be shown wherever the theme is offered: Theme
# Mania shows CREDITS_NOTE and this list when Jurassic is selected, and they are in the theme's CREDITS.md (which also
# says what was changed in each model). Remove any model that doesn't make it into the final backdrop.
CREDITS_NOTE = ("The dinosaurs in the Jurassic backdrop are 3D models used under Creative Commons Attribution 4.0 "
                "(CC BY 4.0) and modified (resized, re-coloured, given new or looped motion):")
CREDITS = [
    dict(what="Sauropods", title="Paluxysaurus", author="FreddyFoxFreddy",
         url="https://sketchfab.com/3d-models/paluxysaurus-afb6b5c7221b4f43a40762cdd9cdf90c"),
    dict(what="Stegosaurus", title="PBR Stegasaurus (Animated)", author="Ferocious Industries",
         url="https://sketchfab.com/3d-models/pbr-stegasaurus-animated-ec254ea1554941fe8a131f62db0faf3d"),
    dict(what="Triceratops", title="triceratops", author="victory_",
         url="https://sketchfab.com/3d-models/triceratops-5e2fa21610ab4cd59abcbcb15007ffd5"),
    dict(what="Pachycephalosaurus", title="PBR Pachycephalasaurus (Animated)", author="Ferocious Industries",
         url="https://sketchfab.com/3d-models/6eea5cee4afa4730bf75c6329a43e56d"),
    dict(what="Pterosaurs", title="Animated Flying Pteradactal Dinosaur Loop", author="LasquetiSpice",
         url="https://sketchfab.com/3d-models/animated-flying-pteradactal-dinosaur-loop-09f6b1ff7bfd4a2d8d9c0b9827f2a708"),
]
CREDITS_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
