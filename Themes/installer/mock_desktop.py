"""The small mock desktop, drawn on a Tk canvas in a theme's palette.

One drawing, used twice: the theme creator's Colours page (creator_ui.draw_mock, 470 x 304) and the Preview window
(preview_ui.py), which draws it larger over the theme's own backdrop and adds the theme's real pieces: its Start
emblem, its icons and its pointer.

    draw(cv, p, size, backdrop=None, **extras)     p is a palette: theme_maker.expand(seeds), or a theme.py's names
    sizes(size)                                    how big the extras must be for a canvas of that size, in pixels

The drawing is laid out on a 304-unit-high sheet and scaled to the canvas height, so at 470 x 304 one unit is one
pixel. A canvas wider than 470 units has room for a column of desktop icons on the right.
"""
FONT = "Segoe UI"
SHEET_H = 304                        # the height the drawing is laid out for
SHEET_W = 470                        # ...and the width the window and Start menu need


def hx(c):
    return "#%02X%02X%02X" % tuple(c[:3])


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def sizes(size):
    """{'emblem', 'task_icon', 'desk_icon', 'pointer'} in pixels, and 'desk_slots': how many desktop icons fit."""
    W, H = size
    s = H / SHEET_H
    spare = W / s - SHEET_W
    return dict(scale=s, emblem=round(24 * s), task_icon=round(18 * s), desk_icon=round(30 * s), pointer=round(22 * s),
                desk_slots=5 if spare >= 56 else 0)


def draw(cv, p, size, backdrop=None, *, emblem=None, task_icons=(), desk_icons=(), pointer=None, title="Pictures",
         clock=("14:05", "29/12/2026")):
    """Draws a small desktop in the palette `p`: a window with its title bar and caption buttons, text, a
    selection, a text field, two buttons, a Start menu with tiles, and the taskbar.

    backdrop      a PhotoImage the size of the canvas (its canvas item is tagged "backdrop", so a moving backdrop
                  only has to change that item's image); None draws a gradient in the theme's colours
    emblem        a PhotoImage of the theme's Start button (sizes()['emblem'] square); None draws a plain disc
    task_icons    PhotoImages for the taskbar (sizes()['task_icon'] square); plain squares stand in for missing ones
    desk_icons    (PhotoImage, label) pairs for the desktop, when the canvas is wide enough (sizes()['desk_slots'])
    pointer       a PhotoImage of the theme's pointer, drawn over the window
    """
    W, H = size
    s = H / SHEET_H
    cv.delete("all")

    def pt(n):                                           # a font size: Tk takes whole points
        return max(6, int(round(n * s)))
    f8, f9, f9b = (FONT, pt(8)), (FONT, pt(9)), (FONT + " Semibold", pt(9))

    def rect(x0, y0, x1, y1, **kw):
        return cv.create_rectangle(x0 * s, y0 * s, x1 * s, y1 * s, **kw)

    def text(x, y, **kw):
        return cv.create_text(x * s, y * s, **kw)

    def grad(x0, y0, x1, y1, a, b, steps=32):
        for i in range(steps):
            xa, xb = x0 + (x1 - x0) * i / steps, x0 + (x1 - x0) * (i + 1) / steps
            cv.create_rectangle(xa * s, y0 * s, xb * s + 1, y1 * s, fill=hx(mix(a, b, i / max(1, steps - 1))), outline="")

    Wd, Hd = W / s, SHEET_H                               # the sheet's size in units
    if backdrop is not None:
        cv.create_image(0, 0, image=backdrop, anchor="nw", tags="backdrop")
    else:
        top, low = mix(p["BG_0"], p["GRAD_END"], 0.30), p["PREVIEW_BG"]
        for i in range(24):
            cv.create_rectangle(0, H * i / 24, W, H * (i + 1) / 24 + 1, fill=hx(mix(top, low, i / 23)), outline="")
    # ---- the desktop's icons, down the right-hand side (only where there is room beside the Start menu)
    if desk_icons and Wd - SHEET_W >= 56:
        cx = Wd - 34
        for i, (image, label) in enumerate(list(desk_icons)[:5]):
            cy = 30 + i * 50
            cv.create_image(cx * s, cy * s, image=image)
            text(cx + 0.6, cy + 24.6, text=label, fill="#000000", font=f8)                 # a soft shadow, as Windows draws
            text(cx, cy + 24, text=label, fill="#FFFFFF", font=f8)
    # ---- the window
    x0, y0, x1, y1 = 16, 14, 318, 226
    rect(x0, y0, x1, y1, fill=hx(p["BG_1"]), outline=hx(p["LINE"]))
    wash = p["TINT_EDGE"] / 255 * 1.6
    grad(x0 + 1, y0 + 1, x1 - 1, y0 + 27, mix(p["BG_2"], p["GREEN"], wash), mix(p["BG_2"], p["GRAD_END"], wash))
    text(x0 + 10, y0 + 14, text=title, anchor="w", fill=hx(p["TITLE_TEXT"]), font=f9b)
    for i, (glyph, back, fore) in enumerate((("\u2013", None, p["TEXT"]), ("\u25a1", None, p["TEXT"]),
                                             ("\u2715", p["RED"], p["TEXT_ON_RED"]))):
        bx = x1 - 1 - 28 * (3 - i)
        if back:
            rect(bx, y0 + 1, bx + 28, y0 + 27, fill=hx(back), outline="")
        text(bx + 14, y0 + 14, text=glyph, fill=hx(fore), font=f9)
    text(x0 + 12, y0 + 46, text="Text looks like this", anchor="w", fill=hx(p["TEXT"]), font=f9)
    text(x0 + 12, y0 + 64, text="Secondary text, such as dates and sizes", anchor="w", fill=hx(p["TEXT_2"]), font=f8)
    rect(x0 + 8, y0 + 78, x1 - 8, y0 + 100, fill=hx(p["SKIN_SELECTION"]), outline="")
    text(x0 + 14, y0 + 89, text="A selected item", anchor="w", fill=hx(p["TEXT"]), font=f9)
    text(x0 + 14, y0 + 113, text="An item that is not selected", anchor="w", fill=hx(p["TEXT"]), font=f9)
    rect(x0 + 10, y0 + 130, x1 - 10, y0 + 156, fill=hx(p["BG_0"]), outline=hx(p["LINE"]))
    text(x0 + 18, y0 + 143, text="A text field", anchor="w", fill=hx(p["TEXT"]), font=f9)
    cv.create_line((x0 + 84) * s, (y0 + 135) * s, (x0 + 84) * s, (y0 + 151) * s, fill=hx(p["GREEN"]))
    by = y0 + 172
    rect(x1 - 172, by, x1 - 94, by + 28, fill=hx(p["GREEN"]), outline=hx(p["GREEN_HI"]))
    text(x1 - 133, by + 14, text="OK", fill=hx(p["TEXT_ON_GREEN"]), font=f9b)
    rect(x1 - 88, by, x1 - 10, by + 28, fill=hx(p["BG_3"]), outline=hx(p["LINE"]))
    text(x1 - 49, by + 14, text="Cancel", fill=hx(p["TEXT"]), font=f9)
    text(x0 + 12, by + 14, text="Button text", anchor="w", fill=hx(p["TEXT_2"]), font=f8)
    if pointer is not None:
        cv.create_image((x0 + 196) * s, (y0 + 104) * s, image=pointer, anchor="nw")
    # ---- the Start menu
    sx0, sy0, sx1, sy1 = 330, 96, SHEET_W - 12, Hd - 40
    rect(sx0, sy0, sx1, sy1, fill=hx(p["BG_1"]), outline=hx(p["LINE"]))
    text(sx0 + 10, sy0 + 14, text="Start", anchor="w", fill=hx(p["TEXT"]), font=f9b)
    tile = (sx1 - sx0 - 30) // 2
    for i in range(4):
        tx, ty = sx0 + 10 + (tile + 10) * (i % 2), sy0 + 28 + (tile + 10) * (i // 2)
        if i == 0:
            grad(tx, ty, tx + tile, ty + tile, p["GREEN"], p["GRAD_END"], 16)
        else:
            rect(tx, ty, tx + tile, ty + tile, fill=hx(p["BG_3"]), outline=hx(p["LINE_DIM"]))
            rect(tx + tile // 2 - 8, ty + tile // 2 - 8, tx + tile // 2 + 8, ty + tile // 2 + 8,
                 fill=hx((p["GREEN"], p["GRAD_END"], p["TEXT_2"])[i - 1]), outline="")
    # ---- the taskbar
    ty = Hd - 32
    rect(0, ty, Wd, Hd, fill=hx(p["BG_1"]), outline="")
    grad(0, ty, Wd, ty + 2, p["GREEN"], p["GRAD_END"], 48)
    if emblem is not None:
        cv.create_image(20 * s, (ty + 17) * s, image=emblem)
    else:
        cv.create_oval(10 * s, (ty + 7) * s, 30 * s, (ty + 27) * s, fill=hx(p["GREEN"]), outline=hx(p["GREEN_HI"]))
    task_icons = list(task_icons)
    for i in range(max(4, min(len(task_icons), 8))):
        ax = 44 + i * 30
        if i < len(task_icons):
            cv.create_image((ax + 9) * s, (ty + 17) * s, image=task_icons[i])
        else:
            rect(ax, ty + 8, ax + 18, ty + 26, fill=hx(p["BG_3"] if i else p["BG_4"]), outline=hx(p["LINE"]))
        if i == 0:
            rect(ax + 2, ty + 29, ax + 16, ty + 31, fill=hx(p["GREEN"]), outline="")
    text(Wd - 10, ty + 11, text=clock[0], anchor="e", fill=hx(p["TEXT"]), font=f8)
    text(Wd - 10, ty + 23, text=clock[1], anchor="e", fill=hx(p["TEXT_2"]), font=f8)
