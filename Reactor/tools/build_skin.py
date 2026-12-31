"""Build the Reactor skin from our artwork on top of the SkinStudio template.

  python -I build_skin.py stage    # template_backup -> ../build/Reactor (safe, no install)
  python -I build_skin.py install  # copy ../build/Reactor into the WindowBlinds skins folder

Only images we have original artwork for are replaced; every other template
file is left untouched. Config edits change individual keys in place and
leave all other lines exactly as they were.
"""
import math
import os
import re
import shutil
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from palette import *  # noqa: E402,F403
import generate as G  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
TEMPLATE = os.path.join(PROJ, "template_backup")
STAGE = os.path.join(PROJ, "build", "Reactor")
SKINS = r"C:\Users\Public\Documents\Stardock\Windowblinds"
INSTALL = os.path.join(SKINS, "Reactor")
ART = os.path.join(PROJ, "artwork", "100")
XP = "Diamond (Windows 7).xp"

SEL = (0, 112, 60)          # selection background: white text 6:1
DISABLED_TXT = (120, 128, 140)


# ------------------------------------------------------------ image helpers
def art(group, name):
    return Image.open(os.path.join(ART, group, name + ".png")).convert("RGBA")


def hstrip(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w * len(frames), h), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.paste(f, (i * w, 0))
    return out


def vstrip(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w, h * len(frames)), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


def save_tga(img, name):
    img.save(os.path.join(STAGE, name), "TGA")  # 32bpp, bottom-left like template


def save_bmp(img, name):
    img.convert("RGB").save(os.path.join(STAGE, name), "BMP")


def side_lines(img, left, right):
    """1px coloured line down the outer left/right edges (frame continuity)."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    d.line([(0, 0), (0, img.height - 1)], fill=left)
    d.line([(img.width - 1, 0), (img.width - 1, img.height - 1)], fill=right)
    return img


def over(base, color):
    """Composite an RGBA colour over an opaque base colour -> RGB."""
    a = color[3] / 255
    return tuple(round(b + (c - b) * a) for b, c in zip(base[:3], color[:3])) + (255,)


EDGE_L_ACT = over(BG_1, (*GREEN, 170))
EDGE_R_ACT = over(BG_1, (*RED, 170))
EDGE_INACT_L = over(BG_1, (*GREEN, G.EDGE_INACTIVE_A))
EDGE_INACT_R = over(BG_1, (*RED, G.EDGE_INACTIVE_A))
EDGE_INACT = EDGE_INACT_L


# ------------------------------------------------------------- ini editing
class Ini:
    """Line-preserving INI editor (latin-1, keeps CRLF and comments)."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as fh:
            self.raw = fh.read().decode("latin-1")
        self.nl = "\r\n" if "\r\n" in self.raw else "\n"
        self.lines = self.raw.split(self.nl)
        self.changes = 0

    def _section(self, name):
        start = None
        for i, l in enumerate(self.lines):
            if re.match(r"^\[(.+)\]\s*$", l):
                if start is not None:
                    return start, i
                if l.strip()[1:-1].lower() == name.lower():
                    start = i
        return (start, len(self.lines)) if start is not None else (None, None)

    def get(self, section, key):
        s, e = self._section(section)
        if s is None:
            return None
        for l in self.lines[s + 1:e]:
            k, _, v = l.partition("=")
            if k.strip().lower() == key.lower():
                return v.strip()
        return None

    def set(self, section, key, value):
        s, e = self._section(section)
        if s is None:
            # new section at end
            self.lines += [f"[{section}]", f"{key}={value}", ""]
            self.changes += 1
            return
        for i in range(s + 1, e):
            k, _, v = self.lines[i].partition("=")
            if k.strip().lower() == key.lower():
                if v.strip() != str(value):
                    self.lines[i] = f"{k.strip()}={value}"
                    self.changes += 1
                return
        # insert after last non-blank line of the section
        j = e
        while j > s + 1 and not self.lines[j - 1].strip():
            j -= 1
        self.lines.insert(j, f"{key}={value}")
        self.changes += 1

    def setmany(self, section, **kv):
        for k, v in kv.items():
            self.set(section, k, v)

    def save(self):
        with open(self.path, "wb") as fh:
            fh.write(self.nl.join(self.lines).encode("latin-1"))


def rgb(c, sep=", "):
    return sep.join(str(v) for v in c[:3])


# ------------------------------------------------------------------ builders
def build_frame(uis):
    ta, ti = art("frame", "titlebar_active"), art("frame", "titlebar_inactive")
    # normal (with outer side lines) and maximised (no side borders shown)
    top = vstrip([side_lines(ta, EDGE_L_ACT, EDGE_R_ACT), side_lines(ti, EDGE_INACT_L, EDGE_INACT_R)])
    topmax = vstrip([ta, ti])
    for f in ("frame_top.tga", "frame_top_glass.tga"):
        save_tga(top, f)
    for f in ("frame_top_max.tga", "frame_top_max_glass.tga"):
        save_tga(topmax, f)

    left = hstrip([art("frame", "left_active"), art("frame", "left_inactive")])
    right = hstrip([art("frame", "right_active"), art("frame", "right_inactive")])
    ba, bi = art("frame", "bottom_active"), art("frame", "bottom_inactive")
    bottom = vstrip([side_lines(ba, EDGE_L_ACT, EDGE_R_ACT), side_lines(bi, EDGE_INACT_L, EDGE_INACT_R)])
    for suffix in ("", "_glass"):
        save_tga(left, f"frame_left{suffix}.tga")
        save_tga(right, f"frame_right{suffix}.tga")
        save_tga(bottom, f"frame_bottom{suffix}.tga")

    title_text = dict(ContentLeft=-2, ContentRight=145, ContentTop=0, ContentBottom=0,
                      NormalFont=1, PressedFont=5, NormalColour=0, PressedColour=9,
                      TextAlpha=255, TextAlphaInactive=255)
    for sec, img in (("WindowFrame.TopPerPixel", "frame_top.tga"),
                     ("WindowFrame.TopPerPixelGlass", "frame_top_glass.tga")):
        uis.setmany(sec, Image=f"Reactor\\{img}", LeftWidth=4, RightWidth=4,
                    TopHeight=0, BottomHeight=0, Tile=0, **title_text)
    for sec, img in (("WindowFrame.TopPerPixelMaximized", "frame_top_max.tga"),
                     ("WindowFrame.TopPerPixelMaximizedGlass", "frame_top_max_glass.tga")):
        uis.setmany(sec, Image=f"Reactor\\{img}", LeftWidth=4, RightWidth=4,
                    TopHeight=0, BottomHeight=0, NormalFont=9, **{k: v for k, v in title_text.items()
                                                                if k not in ("NormalFont",)})
    for suffix in ("", "Glass"):
        for side, img in (("Left", "frame_left"), ("Right", "frame_right")):
            uis.setmany(f"WindowFrame.{side}PerPixel{suffix}",
                        Image=f"Reactor\\{img}{'_glass' if suffix else ''}.tga",
                        TopHeight=0, BottomHeight=0, LeftWidth=0, RightWidth=0, Tile=0)
        uis.setmany(f"WindowFrame.BottomPerPixel{suffix}",
                    Image=f"Reactor\\frame_bottom{'_glass' if suffix else ''}.tga",
                    LeftWidth=4, RightWidth=4, TopHeight=0, BottomHeight=0, Tile=0)
    uis.set("Metrics", "CaptionHeight", 28)


CAP_ORDER = [("active", "normal"), ("active", "hover"), ("active", "pressed"), ("active", "disabled"),
             ("inactive", "normal"), ("inactive", "hover"), ("inactive", "pressed"),
             ("inactive", "disabled")]


def build_caption(uis):
    strips = {k: hstrip([art("caption", f"{k}_{a}_{s}") for a, s in CAP_ORDER])
              for k in ("close", "max", "min", "restore")}
    files = {"close": ["but_close_pp.tga", "but_close_single_pp.tga"], "max": ["but_max_pp.tga"],
             "min": ["but_min_pp.tga"], "restore": ["but_rest_pp.tga"]}
    for k, names in files.items():
        for n in names:
            save_tga(strips[k], n)
    # distance from the frame's right edge to each button's left edge
    coords = {"Close": 47, "CloseSingle": 47, "Max": 93, "Restore": 93, "Min": 139}
    for name, x in coords.items():
        uis.setmany(f"WindowFrame.{name}ButtonPerPixel", LeftCoord=x, TopCoord=0,
                    LeftCoordMaximized=x, TopCoordMaximized=0)
    # our hover frames carry their own glow; blank the template's glow overlays
    for f in ("but_glow_close.tga", "but_glow_close_single.tga", "but_glow_min.tga",
              "but_glow_max_rest.tga"):
        src = os.path.join(TEMPLATE, f)
        if os.path.exists(src):
            save_tga(Image.new("RGBA", Image.open(src).size, (0, 0, 0, 0)), f)


def build_controls(uis):
    # push buttons: Normal, Pressed, Disabled, Focus/Default, MouseOver
    save_tga(hstrip([art("controls", f"button_{s}") for s in
                     ("normal", "pressed", "disabled", "default", "hover")]), "buttons.tga")
    uis.setmany("Buttons", LeftWidth=6, RightWidth=6, TopHeight=6, BottomHeight=6, Tile=0)

    # checkbox / radio at the template's 13px, drawn natively (not downscaled)
    dpi = 13 / 16
    order = ("normal", "hover", "pressed", "disabled")
    G.ROOT = os.path.join(PROJ, "build", "_tmp13")
    G.checkbox_radio("13", dpi)
    t13 = os.path.join(G.ROOT, "13", "controls")
    ld = lambda n: Image.open(os.path.join(t13, n + ".png")).convert("RGBA")  # noqa: E731
    save_tga(hstrip([ld(f"check_{v}_{s}") for v in ("off", "on", "mixed") for s in order]), "checkbox.tga")
    save_tga(hstrip([ld(f"radio_{v}_{s}") for v in ("off", "on") for s in order]), "radiobox.tga")

    # tabs: Normal, Pressed(selected), Disabled, Focus, MouseOver  (66x24 each)
    def tab(state):
        c = G.Canvas(66, 24, 1.0)
        if state == "normal":
            c.rrect(0, 0, 66, 28, 4, fill=G.A(BG_1, 255), outline=G.A(LINE_DIM, 255), width=1)
        elif state == "hover":
            c.rrect(0, 0, 66, 28, 4, fill=G.A(BG_3, 255), outline=G.A(LINE, 255), width=1)
        elif state == "disabled":
            c.rrect(0, 0, 66, 28, 4, fill=G.A(BG_1, 255), outline=G.A(LINE_DIM, 255), width=1)
        else:  # selected / focus
            c.rrect(0, 0, 66, 28, 4, fill=G.A(BG_2, 255), outline=G.A(LINE, 255), width=1)
            c.rrect(8, 0, 58, 2.5, 1.2, fill=G.A(GREEN, 255))
        return c.out()
    save_tga(hstrip([tab(s) for s in ("normal", "selected", "disabled", "focus", "hover")]), "tabs.tga")
    uis.setmany("Tabs", LeftWidth=6, RightWidth=6, TopHeight=6, BottomHeight=2, Tile=0)
    pane = Image.new("RGBA", (60, 73), BG_2 + (255,))
    ImageDraw.Draw(pane).rectangle([0, 0, 59, 72], outline=LINE)
    save_bmp(pane, "tab_pane.bmp")
    save_bmp(Image.new("RGB", (10, 10), BG_2), "tab_page.bmp")


def build_menus(uis):
    bg = Image.new("RGB", (167, 111), BG_1)
    ImageDraw.Draw(bg).rectangle([0, 0, 166, 110], outline=LINE)
    save_bmp(bg, "menu_back.bmp")
    item = hstrip([Image.new("RGBA", (64, 28), (0, 0, 0, 0)), art("menu", "menu_item_hover")])
    save_tga(item, "menu_item.tga")
    save_tga(item, "menu_item_2.tga")
    for sec in ("MenuItem", "MenuItem.MSMenus"):
        uis.setmany(sec, LeftWidth=10, RightWidth=6, TopHeight=6, BottomHeight=6, Tile=0)
    for sec in ("MenuBackground", "MenuBackground.MSMenus"):
        uis.setmany(sec, LeftWidth=4, RightWidth=4, TopHeight=4, BottomHeight=4)
    # classic menu bar (Notepad-style apps)
    for f in ("menu_bar.bmp", "menu_bar_2.bmp"):
        sz = Image.open(os.path.join(TEMPLATE, f)).size
        save_bmp(Image.new("RGB", sz, BG_1), f)
    mb = hstrip([Image.new("RGBA", (48, 24), (0, 0, 0, 0)), art("menu", "menubar_item_hover"),
                 art("menu", "menubar_item_pressed")])
    save_tga(mb, "menu_bar_button.tga")
    uis.setmany("MenuBar", Image="Reactor\\menu_bar_button.tga", LeftWidth=6, RightWidth=6,
                TopHeight=6, BottomHeight=6, Tile=0, FrameCount=3)


def build_taskbar(xp):
    save_tga(art("taskbar", "taskbar_bottom"), "taskbar_win7.tga")
    xp.setmany("Taskbar.Horz", LeftWidth=0, RightWidth=0, TopHeight=2, BottomHeight=0,
               Tile=0, FrameCount=1)
    save_tga(art("taskbar", "taskbar_left"), "taskbar_vert_win7.tga")
    xp.setmany("Taskbar.Vert", LeftWidth=0, RightWidth=2, TopHeight=0, BottomHeight=0, Tile=0)

    # start button: Normal, Pressed, Disabled, Focus, MouseOver
    sb = {s: art("start", f"startbutton_{s}") for s in ("normal", "hover", "pressed")}
    save_tga(hstrip([sb["normal"], sb["pressed"], sb["normal"], sb["normal"], sb["hover"]]),
             "start_but_win7.tga")

    # task buttons: Normal, Pressed, Disabled, Focus(active), MouseOver, FocusPressed
    tb = lambda s: art("taskbar", f"taskbutton_wide_{s}")  # noqa: E731
    save_tga(hstrip([tb("normal"), tb("pressed"), tb("normal"), tb("active"), tb("hover"),
                     tb("active_hover")]), "taskbar_but_win7.tga")
    for sec in ("Taskbar.ButtonHorz", "Taskbar.PinnedApp", "Taskbar.FlashingButton"):
        xp.setmany(sec, LeftWidth=8, RightWidth=8, TopHeight=6, BottomHeight=6)
    empty = Image.new("RGBA", tb("normal").size, (0, 0, 0, 0))
    save_tga(hstrip([empty, tb("hover")]), "taskbar_but_pinned_win7.tga")
    save_tga(tb("flash"), "taskbar_but_flashing_win7.tga")


def build_colours(uis):
    T = lambda c: dict(R=c[0], G=c[1], B=c[2])  # noqa: E731
    # 0 active title / group-box headings, 9 & 7 inactive title, 2 & 3 normal/pressed
    # taskbar, menu-bar and tab text, 5 hover/focus, 4 & 8 disabled, 14 dark.
    U, H, I = UI_TEXT, TITLE_TEXT, TITLE_TEXT_INACTIVE
    slots = {0: H, 1: U, 2: U, 3: U, 4: DISABLED_TXT, 5: H, 6: U,
             7: I, 8: DISABLED_TXT, 9: I, 10: U, 11: U,
             12: U, 13: U, 14: BG_1, 15: U}
    for n, c in slots.items():
        uis.setmany(f"Colour{n}", **T(c))
    uis.set("Colour16", "Colour", rgb(U, " "))
    # title text: Segoe UI Semibold-weight, a touch larger; dark halo instead of light glow
    for n in (1, 5, 9):
        uis.setmany(f"Font{n}", FontName="Segoe UI", FontHeight=-12, FontWeight=600,
                    ShadowR=0, ShadowG=0, ShadowB=0)
    uis.setmany("Font5", FontWeight=400)  # inactive title: regular weight
    sysc = {
        "Scrollbar": BG_1, "ActiveTitle": BG_2, "InactiveTitle": BG_1, "Menu": BG_1,
        "Window": BG_1, "MenuText": UI_TEXT, "WindowText": TEXT, "TitleText": TITLE_TEXT,
        "ActiveBorder": BG_1, "InactiveBorder": BG_1, "AppWorkSpace": BG_0,
        "Hilight": SEL, "HilightText": TEXT, "ButtonFace": BG_2, "ButtonShadow": LINE,
        "GrayText": DISABLED_TXT, "ButtonText": UI_TEXT, "InactiveTitleText": TITLE_TEXT_INACTIVE,
        "ButtonHilight": BG_4, "ButtonDkShadow": BG_0, "ButtonLight": BG_3,
        "InfoText": UI_TEXT, "InfoWindow": BG_3, "ButtonAlternateFace": BG_3,
        "HotTrackingColor": GREEN, "GradientActiveTitle": BG_2, "GradientInactiveTitle": BG_1,
        "MenuHilight": BG_3, "Background": BG_0, "WindowFrame": LINE,
    }
    for k, c in sysc.items():
        uis.set("Colours", k, rgb(c))
    uis.set("Colours", "MenuBar", rgb(BG_1, " "))
    uis.set("Colours", "AccentColour", rgb(ACCENT, " "))


# --------------------------------------------------------- round 2 builders
MAGENTA = (255, 0, 255)
THUMB = (92, 100, 112)  # idle scrollbar thumb: visible on BG_1 without shouting


def keyed_bmp(canvas_img, bg):
    """Flatten an RGBA drawing onto bg; fully-outside pixels become the
    magenta transparency key used by WindowBlinds BMPs (Trans=1)."""
    flat = Image.new("RGBA", canvas_img.size, bg + (255,))
    flat.alpha_composite(canvas_img)
    flat = flat.convert("RGB")
    a = canvas_img.split()[3]
    px, ap = flat.load(), a.load()
    for y in range(flat.height):
        for x in range(flat.width):
            if ap[x, y] < 40:
                px[x, y] = MAGENTA
    return flat


def tri(c, d, s=16, col=TEXT_2):
    m, k = s / 2, 3.2
    pts = {"left": [(m + 1.6, m - k), (m - 1.8, m), (m + 1.6, m + k)],
           "right": [(m - 1.6, m - k), (m + 1.8, m), (m - 1.6, m + k)],
           "up": [(m - k, m + 1.6), (m, m - 1.8), (m + k, m + 1.6)],
           "down": [(m - k, m - 1.6), (m, m + 1.8), (m + k, m - 1.6)]}[d]
    c.polygon(pts, fill=G.A(col, 255))


def build_scrollbars(uis):
    S = 16
    # 23 frames: 4 directions x (normal, pressed, disabled, hover), 6 thumb-grip, 1 spare
    order = ("normal", "pressed", "disabled", "hover")
    btn_bg = {"normal": None, "pressed": BG_4, "disabled": None, "hover": BG_3}
    glyph_col = {"normal": TEXT_2, "pressed": GREEN_HI, "disabled": TEXT_DISABLED, "hover": GREEN}
    bgs, glyphs = [], []
    for dname in ("left", "right", "up", "down"):
        for st in order:
            c = G.Canvas(S, S, 1.0, bg=BG_1 + (255,))
            if btn_bg[st]:
                c.rrect(1, 1, S - 1, S - 1, 3, fill=G.A(btn_bg[st], 255))
            bgs.append(c.out())
            g = G.Canvas(S, S, 1.0)
            tri(g, dname, S, glyph_col[st])
            glyphs.append(g.out())
    blank = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    key = Image.new("RGBA", (S, S), MAGENTA + (255,))
    track = Image.new("RGBA", (S, S), BG_1 + (255,))
    arrows = hstrip(bgs + [key] * 6 + [track])
    save_bmp(arrows, "arrows.bmp")
    save_tga(hstrip(bgs + [blank] * 6 + [track]), "arrows_glass.tga")
    gl = hstrip(glyphs + [blank] * 7)
    save_tga(gl, "arrows_glyph.tga")
    save_tga(gl, "arrows_glyph_glass.tga")

    # tracks
    for name in ("scrollbar_back_v", "scrollbar_back_h"):
        save_bmp(Image.new("RGB", (64, 16), BG_1), name + ".bmp")
        save_tga(Image.new("RGBA", (64, 16), BG_1 + (255,)), name + "_glass.tga")

    # thumbs: pill, 8px thick, centred in the 16px bar
    tcol = {"normal": THUMB, "pressed": GREEN, "hover": over(BG_1, (*GREEN, 200))[:3],
            "disabled": LINE_DIM}

    def vthumb(h, st):
        c = G.Canvas(S, h, 1.0, bg=BG_1 + (255,))
        c.rrect(4, 1, 12, h - 1, 4, fill=G.A(tcol[st], 255))
        return c.out()

    def hthumb(w, st):
        c = G.Canvas(w, S, 1.0, bg=BG_1 + (255,))
        c.rrect(1, 4, w - 1, 12, 4, fill=G.A(tcol[st], 255))
        return c.out()

    save_bmp(hstrip([vthumb(16, s) for s in ("normal", "pressed", "hover")]), "scrollbar_v.bmp")
    save_bmp(hstrip([hthumb(16, s) for s in ("normal", "pressed", "hover")]), "scrollbar_h.bmp")
    save_tga(hstrip([vthumb(54, s) for s in ("normal", "pressed", "hover", "disabled")]),
             "scrollbar_v_glass.tga")
    save_tga(hstrip([hthumb(54, s) for s in ("normal", "pressed", "hover", "disabled")]),
             "scrollbar_h_glass.tga")
    for sec in ("VERTSCROLLTHUMB", "SMALLVSCROLLTHUMB", "VertScrollThumb.Glass", "SmallVScrollThumb.Glass"):
        uis.setmany(sec, LeftWidth=15, RightWidth=0, TopHeight=5, BottomHeight=5, ShowDot=0, Tile=0)
    for sec in ("HORZSCROLLTHUMB", "SmallHScrollThumb", "HorzScrollThumb.Glass", "SmallHScrollThumb.Glass"):
        uis.setmany(sec, LeftWidth=5, RightWidth=5, TopHeight=15, BottomHeight=0, ShowDot=0, Tile=0)
    for sec in ("SCROLLBAR", "Scrollbar.Glass"):
        uis.setmany(sec, LeftWidth=3, RightWidth=3, TopHeight=3, BottomHeight=3)


def build_progress(uis):
    W, H = 108, 16
    bg = BG_2  # dialog surface the bar sits on

    def track():
        c = G.Canvas(W, H, 1.0)
        c.rrect(0, 2, W, H - 2, 6, fill=G.A(BG_3, 255), outline=G.A(LINE, 255), width=1)
        return c.img.resize(c.size, Image.LANCZOS)

    def fill(c0, c1):
        c = G.Canvas(W, H, 1.0)
        m = G.Canvas(W, H, 1.0)
        m.rrect(1, 3, W - 1, H - 3, 5, fill=(255, 255, 255, 255))
        c.vgrad(1, 3, W - 1, H - 3, G.A(c1, 255), G.A(c0, 255))
        c.img.putalpha(m.img.split()[3])
        return c.out()

    t = track()
    fills = {"": fill(GREEN_LO, GREEN), "_r": fill(RED_LO, RED),
             "_y": fill((190, 130, 0), (255, 184, 0)), "_b": fill(GREEN_LO, GREEN_HI)}
    save_bmp(keyed_bmp(t, bg), "progress_back_h.bmp")
    for suf, f in fills.items():
        save_bmp(keyed_bmp(f, bg), f"progress_shunk_h{suf}.bmp")
    save_bmp(keyed_bmp(hstrip([t, fills[""]]), bg), "progress_bar.bmp")
    rot = lambda im: im.transpose(Image.Transpose.ROTATE_90)  # noqa: E731
    save_bmp(keyed_bmp(rot(t), bg), "progress_back_v.bmp")
    save_bmp(keyed_bmp(rot(fills[""]), bg), "progress_shunk_v.bmp")
    # moving sheen: soft light band, brightest in the middle
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gp = glow.load()
    for x in range(W):
        a = int(70 * math.sin(math.pi * x / (W - 1)) ** 2)
        for y in range(4, H - 4):
            gp[x, y] = (220, 255, 235, a)
    save_tga(glow, "progress_glow_h.tga")
    save_tga(rot(glow), "progress_glow_v.tga")
    m4 = dict(LeftWidth=6, RightWidth=6, TopHeight=4, BottomHeight=4)
    for sec in ("Progress", "ProgressXP.HorzBlock", "ProgressXP.HorzEdge", "Progressxp.HorzBlockRed",
                "Progressxp.HorzBlockYellow", "Progressxp.HorzBlockBlue"):
        uis.setmany(sec, **m4)
    for sec in ("ProgressXP.VertBlock", "ProgressXP.VertEdge"):
        uis.setmany(sec, LeftWidth=4, RightWidth=4, TopHeight=6, BottomHeight=6)


def build_tooltips(uis):
    tb = Image.new("RGB", (50, 22), BG_3)
    ImageDraw.Draw(tb).rectangle([0, 0, 49, 21], outline=LINE)
    save_bmp(tb, "tooltip_back.bmp")
    # balloon tails: keep the template's transparent-key shape, fill with our surface
    src = Image.open(os.path.join(TEMPLATE, "tooltip_arrows.bmp")).convert("RGB")
    out = Image.new("RGB", src.size, BG_3)
    sp, op = src.load(), out.load()
    for y in range(src.height):
        for x in range(src.width):
            if sp[x, y] == MAGENTA:
                op[x, y] = MAGENTA
    save_bmp(out, "tooltip_arrows.bmp")

    def small_btn(kind, st):
        c = G.Canvas(16, 16, 1.0)
        accent, lo = (RED, RED_LO) if kind == "close" else (GREEN, GREEN_LO)
        if st != "normal":
            c.rrect(0.5, 0.5, 15.5, 15.5, 3.5, fill=G.A(accent if st == "hover" else lo, 255))
        fg = (TEXT if kind == "close" else TEXT_ON_GREEN) if st != "normal" else \
             (CAP_RED if kind == "close" else TEXT_2)
        if kind == "close":
            c.line([(5, 5), (11, 11)], G.A(fg, 255), 1.6)
            c.line([(5, 11), (11, 5)], G.A(fg, 255), 1.6)
        else:  # settings cog
            for i in range(8):
                a = math.radians(i * 45)
                c.line([(8 + 4.2 * math.cos(a), 8 + 4.2 * math.sin(a)),
                        (8 + 5.6 * math.cos(a), 8 + 5.6 * math.sin(a))], G.A(fg, 255), 1.6)
            c.ellipse(4.6, 4.6, 11.4, 11.4, outline=G.A(fg, 255), width=1.5)
        return c.out()
    for kind, f in (("close", "tooltip_but_close.tga"), ("cfg", "tooltip_but_settings.tga")):
        save_tga(hstrip([small_btn(kind, s) for s in ("normal", "hover", "pressed")]), f)


def build_theme_colours(uis):
    """Theme text/fill colour overrides (format: count, then 'part, state, R, G, B,')."""
    path = os.path.join(STAGE, "Reactor.uis~_TaskDialog.colours")
    rows = [(1, 0, BG_1), (2, 0, TEXT)]  # primary panel, main instruction text
    with open(path, "w", newline="\r\n") as fh:
        fh.write(f"{len(rows)}\n")
        for p, s, c in rows:
            fh.write(f"{p}, {s}, {c[0]}, {c[1]}, {c[2]}, \n")
    uis.set("Colours", "Colours", "Reactor\\Reactor.uis~_TaskDialog.colours")


def build_preview():
    """Thumbnail for WindowBlinds' style picker and SkinStudio."""
    def thumb(W, H):
        im = Image.new("RGBA", (W, H), (6, 8, 10, 255))
        tb_h = 26
        # two windows
        for (x, y, w, h, act) in ((W * 0.36, 10, W * 0.56, H * 0.42, False),
                                  (W * 0.08, H * 0.2, W * 0.62, H * 0.5, True)):
            x, y, w, h = int(x), int(y), int(w), int(h)
            win = Image.new("RGBA", (w, h), BG_1 + (255,))
            tag = "active" if act else "inactive"
            win.alpha_composite(art("frame", f"titlebar_{tag}").resize((w, 20)), (0, 0))
            d = ImageDraw.Draw(win)
            d.rectangle([0, 0, w - 1, h - 1], outline=(EDGE_L_ACT if act else EDGE_INACT)[:3])
            if act:
                d.line([(w - 1, 0), (w - 1, h - 1)], fill=EDGE_R_ACT[:3])
                d.line([(0, h - 1), (w - 1, h - 1)], fill=RED)
            for i, k in enumerate(("min", "max", "close")):
                st = "hover" if (act and k == "close") else "normal"
                g = art("caption", f"{k}_{tag}_{st}").resize((23, 16))
                win.alpha_composite(g, (w - 23 * (3 - i) - 1, 2))
            if act:
                b = art("controls", "button_default").resize((40, 13))
                win.alpha_composite(b, (8, h - 22))
                win.alpha_composite(art("controls", "check_on_normal").resize((10, 10)), (54, h - 20))
                d.rounded_rectangle([8, 28, w - 30, 32], 2, fill=BG_3)
                d.rounded_rectangle([8, 28, int((w - 30) * 0.7), 32], 2, fill=GREEN)
            im.alpha_composite(win, (x, y))
        im.alpha_composite(art("taskbar", "taskbar_bottom").resize((W, tb_h)), (0, H - tb_h))
        im.alpha_composite(art("start", "startbutton_normal").resize((24, 24)), (W // 2 - 40, H - tb_h + 1))
        tbn = art("taskbar", "taskbutton_icon_active").resize((22, 20))
        im.alpha_composite(tbn, (W // 2 - 12, H - tb_h + 3))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([W // 2 - 6, H - tb_h + 7, W // 2 + 4, H - tb_h + 16], 2, fill=GREEN)
        return im
    thumb(240, 145).save(os.path.join(STAGE, "Reactor.uis.preview10"), "PNG")
    thumb(250, 165).save(os.path.join(STAGE, "SKSPreview.png"), "PNG")


def build_meta(uis):
    uis.setmany("TitlebarSkin", SkinName="Reactor", SkinAuthor="Mark Doggett",
                SpecialNotes="Reactor (c) 2026 Mark Doggett - original green/red artwork, "
                             "built on the SkinStudio template",
                AuthorsURL="", AuthorEmail="", Category="Gaming")
    # the same author block is repeated in the substyle / extras files
    meta = {"SkinAuthor": "Mark Doggett", "AuthorsURL": "", "AuthorEmail": "",
            "SpecialNotes": "Reactor (c) 2026 Mark Doggett",
            "EditorNotes": "Reactor (c) 2026 Mark Doggett"}
    for f in os.listdir(STAGE):
        if f.lower().endswith((".sss", ".animations", ".toolbaricons", ".uis~", ".toolbaricons~")):
            p = os.path.join(STAGE, f)
            ini = Ini(p)
            changed = False
            for i, line in enumerate(ini.lines):
                k = line.partition("=")[0].strip()
                if k in meta and "=" in line:
                    ini.lines[i] = f"{k}={meta[k]}"
                    changed = True
            if changed:
                ini.save()
    # dark skin: keep Windows apps (Notepad, Settings...) in dark mode.
    # Without this WindowBlinds defaults to light and flips AppsUseLightTheme to 1.
    uis.set("Settings", "LightMode", 0)
    # substyle names shown in WindowBlinds' Substyle dropdown
    ssd = Ini(os.path.join(STAGE, "Reactor.SSD"))
    ssd.set("SkinStyle0", "Name", "Reactor")
    ssd.set("SkinStyle1", "Name", "Reactor (legacy Vista)")
    ssd.set("SkinStyle2", "Name", "Reactor (legacy XP)")
    ssd.save()


# ------------------------------------------------------------------- main
def stage():
    if os.path.exists(STAGE):
        shutil.rmtree(STAGE)
    shutil.copytree(TEMPLATE, STAGE)
    uis = Ini(os.path.join(STAGE, "Reactor.uis"))
    xp = Ini(os.path.join(STAGE, XP))
    build_frame(uis)
    build_caption(uis)
    build_controls(uis)
    build_menus(uis)
    build_taskbar(xp)
    build_colours(uis)
    build_scrollbars(uis)
    build_progress(uis)
    build_tooltips(uis)
    # build_theme_colours(uis) - disabled: WindowBlinds can't recolour the task-dialog
    # panel (it stays white), so light heading text there would be unreadable.
    build_meta(uis)
    build_preview()
    uis.save()
    xp.save()
    shutil.rmtree(os.path.join(PROJ, "build", "_tmp13"), ignore_errors=True)
    print(f"staged at {STAGE}: {uis.changes} .uis edits, {xp.changes} .xp edits")
    # contrast of the selection colour
    print(f"selection text {contrast(TEXT, SEL):.2f}:1, disabled text on dialog "
          f"{contrast(DISABLED_TXT, BG_2):.2f}:1")


def install():
    running = os.popen('tasklist /FI "IMAGENAME eq SkinStudio.exe" /NH').read()
    if "SkinStudio.exe" in running:
        sys.exit("SkinStudio is still running - close it (don't save) and re-run install.")
    changed = 0
    for f in os.listdir(STAGE):
        s, d = os.path.join(STAGE, f), os.path.join(INSTALL, f)
        if not os.path.exists(d) or open(s, "rb").read() != open(d, "rb").read():
            shutil.copy2(s, d)
            changed += 1
    print(f"installed {changed} changed files into {INSTALL}")


if __name__ == "__main__":
    {"stage": stage, "install": install}[sys.argv[1] if len(sys.argv) > 1 else "stage"]()
