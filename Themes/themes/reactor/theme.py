"""Reactor - green/red on near-black, built for legibility.

Every theme-specific value the engine uses lives here. Palette names are roles, kept from the first theme:
  GREEN = primary accent and the start of the signature gradient
  RED   = close / alert accent and the end of the signature gradient
"""
NAME = "Reactor"
AUTHOR = "Mark Doggett"
WORDMARK = "REACTOR"                                   # Big Box startup video title
DESCRIPTION = "Dark green-to-red theme matching the Reactor WindowBlinds skin."
ABOUT = "Green to red on near-black"
TAGS = ["dark", "green"]
SKIN_NOTES = "original green/red artwork"              # WindowBlinds "special notes" (after the copyright)
SKIN_CATEGORY = "Gaming"

# ---------------------------------------------------------------- palette
# Base surfaces (darkest -> lightest)
BG_0 = (11, 13, 16)        # #0B0D10  taskbar / deepest
BG_1 = (18, 21, 26)        # #12151A  window frame, start menu
BG_2 = (24, 28, 34)        # #181C22  title bar
BG_3 = (34, 39, 47)        # #22272F  raised controls
BG_4 = (44, 50, 60)        # #2C323C  control hover (neutral)
LINE = (58, 65, 76)        # #3A414C  borders
LINE_DIM = (40, 45, 53)    # #282D35

# Accents
GREEN = (0, 230, 118)      # #00E676  primary accent
GREEN_HI = (64, 255, 160)  # #40FFA0  hover glow
GREEN_LO = (0, 168, 84)    # #00A854  pressed
RED = (218, 22, 54)        # #DA1636  close / alert (white glyph >= 4.5:1)
RED_HI = (255, 69, 96)     # #FF4560  close hover glow
RED_LO = (176, 0, 32)      # #B00020  close pressed
WARN = (255, 184, 0)       # #FFB800  warnings, paused progress, amber icon parts
WARN_LO = (190, 130, 0)    # #BE8200

# Faint gradient wash on title bar / taskbar (alpha 0-255), strongest at the accent edge.
TINT_EDGE = 46   # ~18 %
TINT_FAR = 14    # ~5 %

# Caption buttons: "white" glyphs, coloured "glyph"s, or coloured glyphs on a tinted "plate"
CAPTION_STYLE = "plate"
CAP_GREEN = (64, 255, 160)   # #40FFA0  min/max glyph on plate
CAP_RED = (255, 112, 132)    # #FF7084  close glyph on plate

# Text / glyphs
TEXT = (242, 245, 247)     # #F2F5F7  primary text (15.9:1 on BG_1)
TEXT_2 = (169, 177, 188)   # #A9B1BC  secondary text
TEXT_INACTIVE = (138, 146, 158)  # #8A929E inactive caption glyphs
TEXT_DISABLED = (84, 92, 104)    # #545C68
TEXT_ON_GREEN = (6, 20, 12)      # #06140C  dark text on green (13:1)
TEXT_ON_RED = (255, 255, 255)    # white on red

# Themed UI text (skin text slots + system colours). Artwork keeps TEXT above.
TITLE_TEXT = (64, 255, 160)            # #40FFA0  active window titles, headings
TITLE_TEXT_INACTIVE = (118, 166, 142)  # #76A68E  inactive window titles
UI_TEXT = (196, 255, 222)              # #C4FFDE  button, menu, tab and taskbar text
ACCENT = (24, 102, 61)                 # #18663D  only if WindowBlinds "Apply Windows accent colour" is on

# ---------------------------------------------------------------- skin extras
SKIN_SELECTION = (0, 112, 60)          # selection background: white text 6:1
SKIN_DISABLED_TEXT = (120, 128, 140)
SCROLL_THUMB = (92, 100, 112)          # idle scrollbar thumb
PROGRESS_SHEEN = (220, 255, 235)       # moving light band on progress bars
PREVIEW_BG = (6, 8, 10)                # desktop behind the skin thumbnails
CURSOR_FILL = (40, 46, 56)             # cursor body

# Windows accent shades (light 3..1, accent, dark 1..3) + the palette's last 4 bytes. Set by set_accent.ps1.
ACCENT_SHADES = [(0x29, 0xAC, 0x67), (0x22, 0x8F, 0x56), (0x1D, 0x7B, 0x4A), (0x18, 0x66, 0x3D),
                 (12, 54, 33), (8, 40, 24), (4, 22, 13)]
ACCENT_PALETTE_TAIL = (0x88, 0x17, 0x98, 0)

# ---------------------------------------------------------------- icons (recolour style)
# Each icon pixel's hue moves onto the axis warm hue <-> cool hue (degrees); SPLIT is the centre of the cool side.
RECOLOR_WARM_HUE = 350
RECOLOR_COOL_HUE = 150
RECOLOR_SPLIT_HUE = 165


def _hx(c):
    return "%02X%02X%02X" % c[:3]


# ---------------------------------------------------------------- apps
EDGE_INACTIVE_LINE = (90, 98, 110)
EDGE_BUTTON_TINT = [0.42, 1.0, 0.7]        # HSL tint for toolbar buttons

WT_SCHEME = {                               # Windows Terminal colours not taken from the palette
    "selectionBackground": "#00703C", "brightBlack": "#545C68",
    "yellow": "#FFB800", "brightYellow": "#FFD45C",
    "blue": "#3A8DFF", "brightBlue": "#6AAEFF",
    "purple": "#B45CFF", "brightPurple": "#D08CFF",
    "cyan": "#2EE6C8", "brightCyan": "#7DFFE6",
    "white": "#C4CCD6",
}

STEAM_BELL = (0xc8, 0x8a, 0x00)             # notification bell
STEAM_SELECTION = (0, 100, 55)              # selected rows (scaled by the source brightness)
STEAM_EXTRA_CSS = """
::-webkit-scrollbar-thumb {{ background: #3a414c !important; border-radius: 6px; }}
::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}
::-webkit-scrollbar-track {{ background: transparent !important; }}
::selection {{ background: #00703c; color: #ffffff; }}
html body {{ background-color: {page_bg}; }}
"""

LAUNCHBOX_BACKDROP_DIM = (8, 10, 12)        # backdrop still is blended 25% toward this
BACKDROP_FRAMES = 900       # 30 s loop at 30 fps (Blender backdrop, themes/reactor/blender/scene.py)

BIGBOX_PULSE_FROM = "00994F"                # selection outline pulses from this to GREEN_HI

STARTUP_BAND = "#D80B0D10"                  # band behind the loading / pause text
STARTUP_BAR = [("#00E676", "0"), ("#FFB800", "0.55"), ("#DA1636", "1")]   # loading bar gradient stops
STARTUP_HEADING = "#40FFA0"
STARTUP_GLOW = "#00E676"
STARTUP_TEXT = "#C4FFDE"
PAUSE_HOVER = "#7000703C"
PAUSE_SELECTED = "#FF00703C"

FENCES_NOTES = ("Fences settings > Personalization: background colour dark green (Custom color), title bar shading "
                "Dark, Round 8px corners, outline on, title font colour 64,255,160; Chameleon > Options > untick "
                "\"Groups and their icons\". Middle-third fences: hue amber, title colour 255,184,0. Right-third fences: "
                "hue crimson red, title colour 255,69,96.")

# Fences colours, applied by engine\apply_app_choices.ps1 (Fences closed while it writes). Read from this PC's
# Reactor setup on 12 Dec 2026. Fences are coloured by position on their screen: left third the
# main colours, middle third `middle`, right third `right`.
# Fences: only the style here. The colours follow the taskbar gradient (engine/theme.py fences_style, a rule for
# every theme since 16 Dec 2026): left third GREEN, right third GRAD_END, middle third halfway between.
FENCES = dict(outline=1, darken_titlebars=1, corner_radius=8)
