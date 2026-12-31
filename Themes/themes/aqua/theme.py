"""Aqua - deep-sea blues: ocean-navy surfaces, turquoise light, a deep-blue gradient and one warm coral for close.

Palette names are roles kept from the first theme:
  GREEN    = primary accent (turquoise) and the start of the signature gradient
  GRAD_END = the end of the gradient (deep ocean blue)
  RED      = close / alert / small warm details (coral, the only warm colour)
"""
NAME = "Aqua"
AUTHOR = "Mark Doggett"
WORDMARK = "AQUA"
DESCRIPTION = "Deep-sea blue theme matching the Aqua WindowBlinds skin."
ABOUT = "Turquoise to deep ocean blue"
TAGS = ["dark", "blue"]
SKIN_NOTES = "original underwater blue artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): ocean navy, darker with depth
BG_0 = (4, 13, 22)         # #040D16  taskbar / deepest
BG_1 = (8, 21, 34)         # #081522  window frame, start menu
BG_2 = (12, 29, 46)        # #0C1D2E  title bar
BG_3 = (19, 41, 62)        # #13293E  raised controls
BG_4 = (27, 54, 80)        # #1B3650  control hover
LINE = (40, 74, 104)       # #284A68  borders
LINE_DIM = (25, 47, 69)    # #192F45

# Accents
GREEN = (0, 206, 230)      # #00CEE6  turquoise: primary accent
GREEN_HI = (102, 240, 255)  # #66F0FF  hover glow (sunlit water)
GREEN_LO = (0, 150, 182)   # #0096B6  pressed
GRAD_END = (34, 96, 230)   # #2260E6  deep ocean blue: gradient end
GRAD_END_HI = (98, 150, 255)  # #6296FF
GRAD_END_LO = (20, 66, 180)   # #1442B4
RED = (206, 60, 50)        # #CE3C32  coral: close / alert (white glyph >= 4.5:1)
RED_HI = (255, 112, 96)    # #FF7060  close hover glow, small warm details
RED_LO = (164, 38, 32)     # #A42620  close pressed
WARN = (255, 196, 64)      # #FFC440  sand gold: warnings, paused progress
WARN_LO = (196, 140, 20)   # #C48C14

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 46
TINT_FAR = 14

CAPTION_STYLE = "plate"
START_EMBLEM = "coral"      # Start button: a piece of coral instead of Reactor's hexagon
CAP_GREEN = (102, 240, 255)  # #66F0FF  min/max glyph on plate
CAP_RED = (255, 128, 112)    # #FF8070  close glyph on plate

# Text / glyphs
TEXT = (238, 246, 250)     # #EEF6FA  primary text
TEXT_2 = (160, 184, 200)   # #A0B8C8  secondary text
TEXT_INACTIVE = (128, 152, 170)  # #8098AA
TEXT_DISABLED = (78, 98, 116)    # #4E6274
TEXT_ON_GREEN = (2, 22, 30)      # #02161E  dark text on turquoise
TEXT_ON_RED = (255, 255, 255)

TITLE_TEXT = (102, 240, 255)           # #66F0FF  active window titles, headings
TITLE_TEXT_INACTIVE = (112, 158, 180)  # #709EB4
UI_TEXT = (200, 242, 255)              # #C8F2FF  button, menu, tab and taskbar text
ACCENT = (16, 92, 128)                 # #105C80

# ---------------------------------------------------------------- skin extras
SKIN_SELECTION = (0, 96, 140)          # #00608C  selection background
SKIN_DISABLED_TEXT = (112, 132, 150)
SCROLL_THUMB = (74, 104, 130)
PROGRESS_SHEEN = (220, 248, 255)
PREVIEW_BG = (3, 9, 16)
CURSOR_FILL = (30, 52, 74)

ACCENT_SHADES = [(0x2E, 0xB8, 0xD6), (0x23, 0x9A, 0xB8), (0x1A, 0x7E, 0x9C), (0x10, 0x5C, 0x80),
                 (8, 48, 70), (5, 34, 52), (3, 20, 32)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_WARM_HUE = 8        # coral
RECOLOR_COOL_HUE = 192      # turquoise-blue
RECOLOR_SPLIT_HUE = 200
RECOLOR_DIRECTION = -1      # coral -> turquoise the long way, through violet/purple (never green)


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps
EDGE_INACTIVE_LINE = (84, 108, 128)
EDGE_BUTTON_TINT = [0.53, 1.0, 0.7]

WT_SCHEME = {
    "selectionBackground": "#00608C", "brightBlack": "#4E6274",
    "green": "#3DDC84", "brightGreen": "#7CF0B0",          # real greens/reds so diffs and errors still read
    "red": "#FF5A4E", "brightRed": "#FF8C80",
    "yellow": "#FFC440", "brightYellow": "#FFDA80",
    "blue": "#2F7BFF", "brightBlue": "#6FA3FF",
    "purple": "#A77BFF", "brightPurple": "#C6A6FF",
    "cyan": "#2EE6E0", "brightCyan": "#8AFFF8",
    "white": "#C4D4DE",
}

STEAM_BELL = (255, 196, 64)
STEAM_SURFACE_TINT = (0.45, 1.0, 1.55)       # Steam's blue-grey surfaces -> ocean navy (Reactor: near-neutral)
STEAM_SELECTION = (0, 80, 120)
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #284a68 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #00608c; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (4, 12, 20)
LAUNCHBOX_SURFACE_TINT = (0.45, 1.0, 1.55)   # ApexCarpio navy -> ocean navy
LAUNCHBOX_MID = (14, 52, 80)                 # mid blue-greys (selected rows) -> dark sea blue

BIGBOX_PULSE_FROM = "00869E"

STARTUP_BAND = "#D8040D16"
STARTUP_BAR = [("#66F0FF", "0"), ("#00CEE6", "0.5"), ("#2260E6", "1")]
STARTUP_HEADING = "#66F0FF"
STARTUP_GLOW = "#00CEE6"
STARTUP_TEXT = "#C8F2FF"
PAUSE_HOVER = "#70005A80"
PAUSE_SELECTED = "#FF005A80"

FENCES_NOTES = ("Fences settings > Personalization: background colour deep blue (Custom color), title bar shading "
                "Dark, Round 8px corners, outline on, title font colour 102,240,255; Chameleon > Options > untick "
                "\"Groups and their icons\". Middle-third fences: hue sea-green teal, title colour 64,230,210. "
                "Right-third fences: hue reef violet, title colour 170,150,255.")

BACKDROP_STILL = "still_0450.png"         # the backdrop frame the app themes use for backgrounds (60 s loop: frame 450)

# Fences colours, applied by engine\apply_app_choices.ps1. Fences are coloured by position on their screen: left third the
# main colours, middle third `middle`, right third `right`.
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)


# ---------------------------------------------------------------- credits
# Theme Mania shows CREDITS_NOTE and this list when Aqua is selected; they are also in the theme's CREDITS.md.
# The model's licence asks for this acknowledgement: "The author(s) acknowledge the Digital Life project and the
# Department of Biodiversity, Conservation and Attractions' North West Shelf Flatback Turtle Conservation Program for
# creation of the 3D flatback turtle model".
CREDITS_NOTE = ("The Aqua backdrop's sea turtle (a 3D scan of a real flatback turtle), sharks, manta ray, blue tangs, "
                "yellow tangs and French angelfish are 3D models used under Creative Commons Attribution 4.0 (CC BY 4.0) and modified "
                "(re-lit, re-coloured, re-shaped, animated). With thanks to the Digital "
                "Life project and the Department of Biodiversity, Conservation and Attractions' North West Shelf "
                "Flatback Turtle Conservation Program for creating the 3D flatback turtle model.")
CREDITS = [
    dict(what="Sea turtle", title="Model 53A - Flatback Sea Turtle", author="DigitalLife3D",
         url="https://sketchfab.com/3d-models/model-53a-flatback-sea-turtle-442372b7f02b4730882d41d959726156"),
    dict(what="Sharks", title="Realistic Shark", author="MotionStreamStudios",
         url="https://sketchfab.com/3d-models/realistic-shark-e913e5092d2341749ff66e4359b1e4a3"),
    dict(what="Manta ray", title="Giant oceanic manta ray", author="Fayer Wildlife 3D",
         url="https://sketchfab.com/3d-models/giant-oceanic-manta-ray-cee021520e274e2f90f0de23728b698b"),
    dict(what="Blue tangs", title="BlueTang", author="bronze82",
         url="https://sketchfab.com/3d-models/bluetang-d06263fcde564bbc90af26a914d18b44"),
    dict(what="Yellow tangs", title="Yellow Tang", author="arwenrivendell",
         url="https://sketchfab.com/3d-models/yellow-tang-9c25121d214a4746b9b51df85e329a51"),
    dict(what="French angelfish", title="French Angelfish", author="denvr_3d",
         url="https://sketchfab.com/3d-models/ff79beafce4a42ce93ed6f9c0258c8d3"),
]
CREDITS_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
