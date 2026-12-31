"""Frontier - orbital station: gunmetal surfaces, hull white and signal red.

Palette names are roles kept from the first theme:
  GREEN    = primary accent (hull white) and the start of the signature gradient
  GRAD_END = the end of the gradient (signal red)
  RED      = close / alert (signal red)

"""
NAME = "Frontier"
AUTHOR = "Mark Doggett"
WORDMARK = "FRONTIER"
DESCRIPTION = "Orbital space-station theme in red, gunmetal and white, matching the Frontier WindowBlinds skin."
ABOUT = "Hull white to signal red on gunmetal"
TAGS = ["dark", "red", "space"]
SKIN_NOTES = "original space-station artwork"
SKIN_CATEGORY = "Sci-Fi"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): gunmetal, a touch cooler and lighter than Reactor's near-black
BG_0 = (10, 11, 13)        # #0A0B0D  taskbar / deepest (space)
BG_1 = (20, 22, 25)        # #141619  window frame, start menu
BG_2 = (28, 31, 35)        # #1C1F23  title bar
BG_3 = (42, 46, 52)        # #2A2E34  raised controls (hull plate)
BG_4 = (56, 61, 68)        # #383D44  control hover
# Title bars and the taskbar are lifted to brushed steel (asked 14 Dec 2026: the near-black was too dark for
# the backdrop). Everything else keeps the gunmetal surfaces above.
TITLE_BG = (98, 106, 118)           # #626A76  active title bar
TITLE_BG_INACTIVE = (62, 68, 77)    # #3E444D  inactive title bar
TASKBAR_BG = (72, 79, 89)           # #484F59  taskbar
TASKBAR_HOVER = (110, 118, 130)     # task button hover (lighter than the bar)
TASKBAR_ACTIVE = (96, 104, 116)     # task button of the active window
LINE = (78, 84, 92)        # #4E545C  borders (panel seams)
LINE_DIM = (48, 52, 58)    # #30343A

GREEN = (226, 230, 236)    # #E2E6EC  hull white: primary accent
GREEN_HI = (255, 255, 255)  # #FFFFFF
GREEN_LO = (168, 176, 186)  # #A8B0BA
GRAD_END = (214, 38, 38)   # #D62626  signal red: gradient end
GRAD_END_HI = (255, 92, 84)
GRAD_END_LO = (160, 22, 24)
RED = (200, 30, 34)        # #C81E22  close / alert
RED_HI = (255, 84, 78)     # #FF544E
RED_LO = (150, 14, 18)     # #960E12
CAP_GREEN = (255, 255, 255)
CAP_RED = (255, 120, 112)
TEXT_ON_GREEN = (14, 16, 20)
TEXT_ON_RED = (255, 255, 255)
TITLE_TEXT = (240, 244, 248)           # #F0F4F8
TITLE_TEXT_INACTIVE = (168, 176, 186)   # lighter, to read on the steel inactive title bar
UI_TEXT = (226, 232, 238)
ACCENT = (110, 118, 128)
SKIN_SELECTION = (150, 24, 28)
RECOLOR_WARM_HUE, RECOLOR_COOL_HUE, RECOLOR_SPLIT_HUE, RECOLOR_DIRECTION = 356, 212, 180, -1   # greens/blues -> steel, reds/yellows -> red
RECOLOR_COOL_SAT = 0.3      # the cool side is muted to hull steel, so icons read red, white and grey
WARN = (255, 170, 40)      # #FFAA28  caution amber: warnings, paused progress
WARN_LO = (196, 120, 10)

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 26             # a white wash lifts the bar: kept faint so taskbar text stays readable
TINT_FAR = 8

CAPTION_STYLE = "plate"
BACKDROP_FRAMES = 3600      # 2-minute loop (30 fps): the Earth makes one slow turn per loop
START_EMBLEM = "patch"    # palette stage: the mission-patch emblem is designed in Phase 3

# Text / glyphs
TEXT = (244, 246, 248)     # #F4F6F8  primary text
TEXT_2 = (170, 176, 184)   # #AAB0B8  secondary text
TEXT_INACTIVE = (136, 142, 150)
TEXT_DISABLED = (84, 90, 98)

# ---------------------------------------------------------------- skin extras
SKIN_DISABLED_TEXT = (120, 126, 134)
SCROLL_THUMB = (92, 98, 108)
PROGRESS_SHEEN = (255, 240, 236)
PREVIEW_BG = (6, 7, 9)
CURSOR_FILL = (40, 44, 50)

ACCENT_SHADES = [(0xE8, 0x5A, 0x52), (0xC8, 0x3A, 0x34), (0xA8, 0x26, 0x22), (0x96, 0x1E, 0x1C),
                 (70, 16, 16), (46, 12, 12), (24, 8, 8)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps
EDGE_INACTIVE_LINE = (110, 116, 124)
EDGE_BUTTON_TINT = [1.0, 0.95, 0.95]

WT_SCHEME = {
    "selectionBackground": "#" + _hx(SKIN_SELECTION), "brightBlack": "#545A62",
    "green": "#3DDC84", "brightGreen": "#7CF0B0",
    "red": "#FF4A40", "brightRed": "#FF8A80",
    "yellow": "#FFAA28", "brightYellow": "#FFD080",
    "blue": "#4F8CFF", "brightBlue": "#8FB4FF",
    "purple": "#B07BFF", "brightPurple": "#CCA6FF",
    "cyan": "#3ACFE0", "brightCyan": "#90EEF8",
    "white": "#D0D4DA",
}

STEAM_BELL = (255, 170, 40)
STEAM_SURFACE_TINT = (1.0, 1.0, 1.05)        # Steam's blue-grey -> neutral gunmetal
STEAM_SELECTION = SKIN_SELECTION
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #4e545c !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #961c1a; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (8, 9, 11)
LAUNCHBOX_SURFACE_TINT = (1.0, 1.0, 1.05)
LAUNCHBOX_MID = (60, 40, 42)

BIGBOX_PULSE_FROM = _hx(GREEN_LO)

STARTUP_BAND = "#D80A0B0D"
STARTUP_BAR = [("#" + _hx(GREEN_HI), "0"), ("#" + _hx(GREEN), "0.5"), ("#" + _hx(GRAD_END), "1")]
STARTUP_HEADING = "#" + _hx(TITLE_TEXT)
STARTUP_GLOW = "#" + _hx(GREEN)
STARTUP_TEXT = "#" + _hx(UI_TEXT)
PAUSE_HOVER = "#70961C1A"
PAUSE_SELECTED = "#FF961C1A"

FENCES_NOTES = ("Fences settings > Personalization: background colour gunmetal (Custom color), title bar shading "
                "Dark, Round 4px corners, outline on. Middle-third fences: steel blue. Right-third fences: signal red.")

BACKDROP_STILL = "still_0300.png"

# Fences colours, applied by engine\apply_app_choices.ps1. Fences are coloured by position on their screen: left third the
# main colours, middle third `middle`, right third `right`.
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=4)
