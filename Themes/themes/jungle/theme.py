"""Jungle - rainforest greens: canopy-shadow surfaces, sunlit leaf-green light, a deep emerald gradient and one
tropical colour for close.

Palette names are roles kept from the first theme:
  GREEN    = primary accent (sunlit leaf green) and the start of the signature gradient
  GRAD_END = the end of the gradient (deep emerald canopy)
  RED      = close / alert / small warm details (orchid magenta, the one tropical colour)
"""
NAME = "Jungle"
AUTHOR = "Mark Doggett"
WORDMARK = "JUNGLE"
DESCRIPTION = "Rainforest green theme matching the Jungle WindowBlinds skin."
ABOUT = "Sunlit leaf to deep emerald"
TAGS = ["dark", "green", "nature"]
SKIN_NOTES = "original rainforest green artwork"
SKIN_CATEGORY = "Nature"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest): canopy shadow, green-tinted (Reactor's are neutral grey)
BG_0 = (7, 14, 9)          # #070E09  taskbar / deepest
BG_1 = (11, 21, 14)        # #0B150E  window frame, start menu
BG_2 = (16, 30, 20)        # #101E14  title bar
BG_3 = (25, 44, 29)        # #192C1D  raised controls
BG_4 = (35, 59, 39)        # #233B27  control hover
LINE = (52, 82, 54)        # #345236  borders
LINE_DIM = (31, 51, 34)    # #1F3322

# Accents: natural leaf greens, warmer and softer than Reactor's neon mint
GREEN = (138, 206, 58)     # #8ACE3A  sunlit leaf: primary accent
GREEN_HI = (190, 240, 112)  # #BEF070  hover glow (new growth)
GREEN_LO = (96, 160, 36)   # #60A024  pressed
GRAD_END = (20, 126, 82)   # #147E52  deep emerald canopy: gradient end
GRAD_END_HI = (72, 186, 132)  # #48BA84
GRAD_END_LO = (12, 88, 58)    # #0C583A
RED = (176, 36, 128)       # #B02480  close / alert (white glyph >= 4.5:1)
RED_HI = (246, 96, 196)    # #F660C4  close hover glow, small warm details
RED_LO = (136, 20, 98)     # #881462  close pressed
CAP_RED = (255, 128, 210)  # #FF80D2  close glyph on plate
RECOLOR_WARM_HUE = 322
WARN = (255, 196, 56)      # #FFC438  sunbeam gold: warnings, paused progress
WARN_LO = (196, 140, 18)   # #C48C12

# Faint gradient wash on title bar / taskbar (alpha 0-255)
TINT_EDGE = 44
TINT_FAR = 12

CAPTION_STYLE = "plate"
START_EMBLEM = "leaf"    # palette stage: the leaf emblem is designed in Phase 3
CAP_GREEN = (190, 240, 112)  # #BEF070  min/max glyph on plate

# Text / glyphs
TEXT = (240, 246, 234)     # #F0F6EA  primary text
TEXT_2 = (168, 186, 158)   # #A8BA9E  secondary text
TEXT_INACTIVE = (134, 152, 126)  # #86987E
TEXT_DISABLED = (80, 98, 76)     # #50624C
TEXT_ON_GREEN = (10, 24, 6)      # #0A1806  dark text on leaf green
TEXT_ON_RED = (255, 255, 255)

TITLE_TEXT = (190, 240, 112)           # #BEF070  active window titles, headings
TITLE_TEXT_INACTIVE = (128, 158, 110)  # #809E6E
UI_TEXT = (220, 244, 200)              # #DCF4C8  button, menu, tab and taskbar text
ACCENT = (44, 96, 30)                  # #2C601E

# ---------------------------------------------------------------- skin extras
SKIN_SELECTION = (40, 104, 30)         # #28681E  selection background
SKIN_DISABLED_TEXT = (116, 136, 108)
SCROLL_THUMB = (78, 108, 72)
PROGRESS_SHEEN = (236, 255, 218)
PREVIEW_BG = (5, 10, 6)
CURSOR_FILL = (30, 52, 32)

ACCENT_SHADES = [(0x9C, 0xD6, 0x5A), (0x7E, 0xB8, 0x40), (0x5E, 0x96, 0x2C), (0x2C, 0x60, 0x1E),
                 (24, 52, 18), (16, 36, 12), (9, 22, 7)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
RECOLOR_COOL_HUE = 96       # leaf green
RECOLOR_SPLIT_HUE = 180     # blues and cyans count as leaf green; reds and yellows go orchid
RECOLOR_DIRECTION = 1       # close colour -> green the warm way, through sunlit gold (natural, never blue)


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps
EDGE_INACTIVE_LINE = (96, 120, 90)
EDGE_BUTTON_TINT = [0.85, 1.0, 0.6]

WT_SCHEME = {
    "selectionBackground": "#28681E", "brightBlack": "#50624C",
    "green": "#8ACE3A", "brightGreen": "#BEF070",
    "red": "#FF5A4E", "brightRed": "#FF8C80",          # real reds/blues so errors and diffs still read
    "yellow": "#FFC438", "brightYellow": "#FFDA80",
    "blue": "#3F8CFF", "brightBlue": "#7FB2FF",
    "purple": "#C77BFF", "brightPurple": "#DCA6FF",
    "cyan": "#2ED6B0", "brightCyan": "#8AF2D8",
    "white": "#CCD8C4",
}

STEAM_BELL = (255, 196, 56)
STEAM_SURFACE_TINT = (0.8, 1.25, 0.75)       # Steam's blue-grey surfaces -> canopy green
STEAM_SELECTION = (40, 96, 28)
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #345236 !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #28681e; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (6, 12, 7)
LAUNCHBOX_SURFACE_TINT = (0.8, 1.25, 0.75)
LAUNCHBOX_MID = (30, 64, 30)

BIGBOX_PULSE_FROM = "5E962C"

STARTUP_BAND = "#D8070E09"
STARTUP_BAR = [("#BEF070", "0"), ("#8ACE3A", "0.5"), ("#147E52", "1")]
STARTUP_HEADING = "#BEF070"
STARTUP_GLOW = "#8ACE3A"
STARTUP_TEXT = "#DCF4C8"
PAUSE_HOVER = "#70305A1E"
PAUSE_SELECTED = "#FF305A1E"

FENCES_NOTES = ("Fences settings > Personalization: background colour canopy green (Custom color), title bar shading "
                "Dark, Round 8px corners, outline on, title font colour 190,240,112. Middle-third fences: emerald, "
                "title colour 72,206,150. Right-third fences: sunbeam gold, title colour 255,206,96.")

BACKDROP_STILL = "still_0300.png"

# Fences colours, applied by engine\apply_app_choices.ps1. Fences are coloured by position on their screen: left third the
# main colours, middle third `middle`, right third `right`.
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)


# ---------------------------------------------------------------- credits
# Third-party models in the backdrop. CC BY 4.0 requires the credit to be shown wherever the theme is offered: the
# Theme Mania shows CREDITS_NOTE and this list when Jungle is selected, and they go in the theme's CREDITS.md.
# Remove any model that doesn't make it into the final backdrop.
CREDITS_NOTE = "The Jungle backdrop uses these 3D models, used under Creative Commons Attribution 4.0 (CC BY 4.0) and modified (re-lit, recoloured, posed):"
CREDITS = [
    dict(what="Tiger", title="White Tiger (RIGGED ANIMATED)", author="MotionStreamStudios",
         url="https://sketchfab.com/3d-models/white-tiger-rigged-animated-9dd099d283e54f99b7cbd40b531b1a29"),
    dict(what="Elephant", title="Elephant CYCLE", author="exegetpro",
         url="https://sketchfab.com/3d-models/elephant-cycle-50e17ba5c2dc4e3d9ed0effc7d2f9fd5"),
    dict(what="Elephant", title="Elephant Animation Idle", author="GremorySaiyan",
         url="https://sketchfab.com/3d-models/elephant-animation-idle-a8e7e10f005f4baab0a2f5079d759fcd"),
    dict(what="Monkey", title="Monkey 3D Model Free", author="iRahulRajput",
         url="https://sketchfab.com/3d-models/monkey-3d-model-free-0524eadc8a8a4e728eec2e791ac922c5"),
    dict(what="Toucan", title="Toucan Bird", author="sevketkabatas",
         url="https://sketchfab.com/3d-models/toucan-bird-eb77223ebfd946e69fb58ffe9ad32adf"),
    dict(what="Macaw", title="Parrotbird", author="kenchoo",
         url="https://sketchfab.com/3d-models/parrotbird-97b9d8948f2f4afb8e317b981f16c1f3"),
    dict(what="Hummingbird", title="Hummingbird \u2013 Rigged, 6 Animations (Open Bill)", author="Animal Animator",
         url="https://sketchfab.com/3d-models/hummingbird-rigged-6-animations-open-bill-d9b448ac1025485e843d54bebf35390a"),
    dict(what="Snake", title="Snake attack Animations (Multiple)", author="Imagigoo",
         url="https://sketchfab.com/3d-models/snake-attack-animations-multiple-83c4290cd4b648fd942d4bbc2280a3f6"),
]
CREDITS_LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
