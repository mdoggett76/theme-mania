"""Compose a mock desktop from the generated 100% artwork for review."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from palette import *  # noqa: E402,F403

ART = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "artwork", "100"))
OUT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "preview"))
F = "C:/Windows/Fonts/"
font = ImageFont.truetype(F + "segoeui.ttf", 12)
fontb = ImageFont.truetype(F + "segoeuisb.ttf" if os.path.exists(F + "segoeuisb.ttf") else F + "segoeuib.ttf", 12)
fonth = ImageFont.truetype(F + "segoeuib.ttf", 15)


def im(group, name):
    return Image.open(os.path.join(ART, group, name + ".png")).convert("RGBA")


def nine(img, w, h, m):
    """9-slice stretch with margin m (px)."""
    W, H = img.size
    out = Image.new("RGBA", (w, h))
    xs = [(0, m, 0, m), (m, W - m, m, w - m), (W - m, W, w - m, w)]
    ys = [(0, m, 0, m), (m, H - m, m, h - m), (H - m, H, h - m, h)]
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            if dx1 > dx0 and dy1 > dy0:
                out.paste(img.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0)), (dx0, dy0))
    return out


def paste(dst, src, xy):
    dst.alpha_composite(src, xy)


def window(canvas, x, y, w, h, title, active, content):
    tag = "active" if active else "inactive"
    tb = im("frame", f"titlebar_{tag}").resize((w, 32))
    body = Image.new("RGBA", (w, h), BG_1 + (255,))
    paste(body, tb, (0, 0))
    paste(body, im("frame", f"left_{tag}").resize((4, h - 32)), (0, 32))
    paste(body, im("frame", f"right_{tag}").resize((4, h - 32)), (w - 4, 32))
    paste(body, im("frame", f"bottom_{tag}").resize((w, 4)), (0, h - 4))
    d = ImageDraw.Draw(body)
    paste(body, im("start", "startbutton_normal").resize((24, 24)), (8, 4))
    d.text((38, 8), title, font=fontb, fill=TEXT if active else TEXT_INACTIVE)
    states = content.get("caption_states", {})
    for i, k in enumerate(("min", "max", "close")):
        st = states.get(k, "normal")
        paste(body, im("caption", f"{k}_{tag}_{st}"), (w - 46 * (3 - i), 0))
    content["draw"](body, d)
    canvas.alpha_composite(body, (x, y))


def main_content(body, d):
    x0, y = 24, 50
    d.text((x0, y), "Reactor - control sampler", font=fonth, fill=TEXT); y += 30
    d.text((x0, y), "Primary text is high-contrast; secondary text stays readable.", font=font, fill=TEXT_2); y += 28
    # buttons
    for i, st in enumerate(("normal", "hover", "pressed", "default", "disabled")):
        b = nine(im("controls", f"button_{st}"), 96, 30, 6)
        paste(body, b, (x0 + i * 106, y))
        label = st.capitalize()
        tw = d.textlength(label, font=fontb)
        d.text((x0 + i * 106 + 48 - tw / 2, y + 7), label, font=fontb,
               fill=TEXT if st != "disabled" else TEXT_DISABLED)
    y += 48
    # checks & radios
    for i, (k, v, st, lab) in enumerate((("check", "on", "normal", "Enable overlay"),
                                         ("check", "off", "hover", "V-Sync"),
                                         ("check", "mixed", "normal", "Some features"),
                                         ("radio", "on", "normal", "Performance"),
                                         ("radio", "off", "normal", "Balanced"))):
        cx = x0 + (i % 3) * 180
        cy = y + (i // 3) * 26
        paste(body, im("controls", f"{k}_{v}_{st}"), (cx, cy))
        d.text((cx + 24, cy), lab, font=font, fill=TEXT)
    y += 62
    # textbox
    paste(body, nine(im("controls", "textbox_focused"), 260, 30, 6), (x0, y))
    d.text((x0 + 10, y + 7), "Search games...", font=font, fill=TEXT_2)
    paste(body, nine(im("controls", "textbox_normal"), 240, 30, 6), (x0 + 280, y))
    d.text((x0 + 290, y + 7), "Player name", font=font, fill=TEXT_2)
    y += 46
    # progress bars
    for i, n in enumerate(("normal", "error", "paused")):
        paste(body, im("controls", "progress_track").resize((300, 8)), (x0, y + i * 20))
        f = im("controls", f"progress_fill_{n}")
        paste(body, nine(f, [210, 120, 160][i], 8, 4), (x0, y + i * 20))
        d.text((x0 + 312, y + i * 20 - 5), ["Downloading 70%", "Update failed", "Paused"][i],
               font=font, fill=TEXT_2)
    y += 70
    # tabs
    for i, st in enumerate(("selected", "hover", "normal")):
        paste(body, im("controls", f"tab_{st}"), (x0 + i * 98, y))
        lab = ["Graphics", "Audio", "Controls"][i]
        tw = d.textlength(lab, font=fontb)
        d.text((x0 + i * 98 + 48 - tw / 2, y + 8), lab, font=fontb,
               fill=TEXT if st != "normal" else TEXT_2)
    # scrollbar
    sx = body.width - 4 - 14
    paste(body, im("controls", "scroll_track_v").resize((14, body.height - 36 - 4)), (sx, 32))
    paste(body, im("controls", "scroll_arrow_up_normal"), (sx, 34))
    paste(body, nine(im("controls", "scroll_thumb_v_hover"), 14, 90, 6), (sx, 70))
    paste(body, im("controls", "scroll_arrow_down_normal"), (sx, body.height - 4 - 16))


def menu_popup(canvas, x, y):
    w, items = 200, ["Open", "Run as administrator", None, "Pin to taskbar", "Properties"]
    h = 8 + sum(28 if i else 9 for i in items) + 8
    paste(canvas, nine(im("menu", "menu_bg"), w, h, 8), (x, y))
    d = ImageDraw.Draw(canvas)
    cy = y + 8
    for i, it in enumerate(items):
        if it is None:
            paste(canvas, im("menu", "menu_separator").resize((w, 9)), (x, cy)); cy += 9; continue
        if i == 1:
            paste(canvas, nine(im("menu", "menu_item_hover"), w, 28, 8), (x, cy))
        if i == 3:
            paste(canvas, im("menu", "menu_check"), (x + 12, cy + 6))
        d.text((x + 36, cy + 6), it, font=font, fill=TEXT)
        cy += 28


def start_menu(canvas, x, y):
    w, h = 420, 470
    paste(canvas, nine(im("startmenu", "panel"), w, h, 12), (x, y))
    d = ImageDraw.Draw(canvas)
    paste(canvas, nine(im("startmenu", "search_focused"), w - 40, 36, 17), (x + 20, y + 20))
    paste(canvas, im("startmenu", "search_icon_focused"), (x + 32, y + 28))
    d.text((x + 56, y + 29), "Type to search apps, games, settings", font=font, fill=TEXT_2)
    d.text((x + 24, y + 74), "Pinned", font=fonth, fill=TEXT)
    tiles = ["Steam", "Discord", "Armoury", "Browser", "Settings", "Explorer",
             "OBS", "Terminal", "Spotify"]
    for i, t in enumerate(tiles):
        tx, ty = x + 20 + (i % 3) * 128, y + 104 + (i // 3) * 92
        if i == 0:
            paste(canvas, nine(im("startmenu", "tile_hover"), 120, 84, 8), (tx, ty))
        c = [GREEN, RED, GREEN_LO, TEXT_2, LINE, TEXT_2, RED_LO, GREEN, GREEN_HI][i]
        d.rounded_rectangle([tx + 44, ty + 12, tx + 76, ty + 44], 7, fill=c)
        tw = d.textlength(t, font=font)
        d.text((tx + 60 - tw / 2, ty + 54), t, font=font, fill=TEXT)
    # footer
    d.line([(x + 1, y + h - 56), (x + w - 2, y + h - 56)], fill=LINE_DIM)
    d.ellipse([x + 24, y + h - 42, x + 52, y + h - 14], fill=BG_4)
    d.text((x + 62, y + h - 36), "Player One", font=fontb, fill=TEXT)
    paste(canvas, im("startmenu", "power_hover"), (x + w - 56, y + h - 46))


def taskbar(canvas):
    W, H = canvas.size
    tb = im("taskbar", "taskbar_bottom").resize((W, 48))
    paste(canvas, tb, (0, H - 48))
    x = W // 2 - 140
    paste(canvas, im("start", "startbutton_hover"), (x, H - 48))
    x += 52
    d = ImageDraw.Draw(canvas)
    icons = [("active", GREEN), ("normal", RED), ("hover", TEXT_2), ("flash", GREEN_LO), ("normal", LINE)]
    for st, col in icons:
        paste(canvas, im("taskbar", f"taskbutton_icon_{st}"), (x, H - 44))
        d.rounded_rectangle([x + 12, H - 34, x + 32, H - 14], 4, fill=col)
        x += 46
    d.text((W - 88, H - 40), "21:37", font=fontb, fill=TEXT)
    d.text((W - 96, H - 22), "10/12/2026", font=font, fill=TEXT_2)


def main():
    os.makedirs(OUT, exist_ok=True)
    W, H = 1440, 860
    canvas = Image.new("RGBA", (W, H), (6, 8, 10, 255))
    # subtle placeholder backdrop (real one will be a DeskScapes dream)
    g = ImageDraw.Draw(canvas)
    for i in range(0, W, 40):
        g.line([(i, 0), (i, H)], fill=(14, 18, 20))
    for j in range(0, H, 40):
        g.line([(0, j), (W, j)], fill=(14, 18, 20))

    window(canvas, 660, 50, 520, 300, "Game Library", False,
           {"draw": lambda b, d: d.text((24, 56), "Inactive window - muted title and glyphs",
                                        font=font, fill=TEXT_2)})
    window(canvas, 470, 150, 700, 560, "Reactor Control Centre", True,
           {"draw": main_content, "caption_states": {"close": "hover"}})
    start_menu(canvas, 30, H - 48 - 470 - 12)
    menu_popup(canvas, 1190, 300)
    taskbar(canvas)
    p = os.path.join(OUT, "desktop_mock.png")
    canvas.convert("RGB").save(p)

    # caption button state sheet, 200% for close inspection
    art2 = os.path.join(os.path.dirname(ART), "200", "caption")
    sheet = Image.new("RGBA", (92 * 4 + 140, 64 * 10 + 40), BG_2 + (255,))
    d = ImageDraw.Draw(sheet)
    for ci, st in enumerate(("normal", "hover", "pressed", "disabled")):
        d.text((140 + ci * 92 + 20, 10), st, font=fontb, fill=TEXT)
    r = 0
    for k in ("min", "max", "restore", "close", "help"):
        for a in ("active", "inactive"):
            d.text((10, 40 + r * 64 + 24), f"{k} / {a}", font=font, fill=TEXT_2)
            for ci, st in enumerate(("normal", "hover", "pressed", "disabled")):
                b = Image.open(os.path.join(art2, f"{k}_{a}_{st}.png")).convert("RGBA")
                sheet.alpha_composite(b, (140 + ci * 92, 40 + r * 64))
            r += 1
    sheet.convert("RGB").save(os.path.join(OUT, "caption_buttons_200.png"))

    # start button sheet: 200% art on a strip of real 200% taskbar
    a2 = os.path.join(os.path.dirname(ART), "200")
    W2, H2 = 980, 300
    s = Image.new("RGBA", (W2, H2), (6, 8, 10, 255))
    d = ImageDraw.Draw(s)
    bar = Image.open(os.path.join(a2, "taskbar", "taskbar_bottom.png")).convert("RGBA").resize((W2, 96))
    s.alpha_composite(bar, (0, 40))
    s.alpha_composite(bar, (0, 180))
    for i, st in enumerate(("normal", "hover", "pressed")):
        d.text((40 + i * 140, 14), st, font=fontb, fill=TEXT)
        s.alpha_composite(Image.open(os.path.join(a2, "start", f"startbutton_{st}.png")).convert("RGBA"),
                          (40 + i * 140, 40))
        d.text((40 + i * 260, 154), "wide / " + st, font=fontb, fill=TEXT)
        s.alpha_composite(Image.open(os.path.join(a2, "start", f"startbutton_wide_{st}.png")).convert("RGBA"),
                          (40 + i * 260, 188))
    logo = Image.open(os.path.join(a2, "start", "logo_128.png")).convert("RGBA").resize((128, 128))
    s.alpha_composite(logo, (W2 - 150, 12))
    s.convert("RGB").save(os.path.join(OUT, "start_button_200.png"))
    print(p)


if __name__ == "__main__":
    main()
