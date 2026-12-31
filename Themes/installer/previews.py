"""What a preview of a theme shows, as pictures: its backdrop, Start button, icons, cursors and real colours.

The Preview window and its mock desktop are in the Avalonia app (app/ThemeMania/Preview); it asks for these pieces
through engine_host.py. Nothing on the PC is changed.

The backdrop plays when the video is on this PC and ffmpeg is too (theme_maker.find_ffmpeg): the first seconds are
taken out as small pictures, once, into the temporary folder, by ffmpeg on two processor threads at low priority,
with no graphics-card decoding.

    theme_palette(theme, lib)     the palette names the mock desktop needs, from themes\\<slug>\\theme.py
    find_parts(theme, lib, theme_files)   which of the theme's files are here
    pieces(theme, lib, ...)       the pictures the window draws with, saved as PNG files in a folder
    extract_frames(...)           the backdrop's first seconds as numbered JPEGs that loop without a jump
"""
import os
import re
import runpy
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
LOW_PRIORITY = 0x00004000 if os.name == "nt" else 0       # BELOW_NORMAL_PRIORITY_CLASS
VIEW = (832, 468)                    # the mock desktop, 16:9
SECONDS, FPS, FADE = 12, 12, 6       # how much of the backdrop plays, how smoothly, and the frames that blend the loop
PALETTE_NAMES = ("BG_0", "BG_1", "BG_2", "BG_3", "BG_4", "LINE", "LINE_DIM", "GREEN", "GREEN_HI", "GRAD_END", "RED",
                 "TITLE_TEXT", "TEXT", "TEXT_2", "TEXT_ON_GREEN", "TEXT_ON_RED", "SKIN_SELECTION", "TINT_EDGE",
                 "PREVIEW_BG")
TASK_ICONS = ("folder", "home", "gallery", "control_panel")
DESK_ICONS = (("this_pc", "This PC"), ("bin_empty", "Recycle Bin"), ("folder_documents", "Documents"),
              ("network", "Network"), ("user", "Me"))


# ====================================================================== what the theme has
def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


def _rgb(c):
    return tuple(int(v) for v in c[:3])


def palette_from_ui(theme):
    """A palette worked out from theme.json alone (its "ui" colours), for a theme whose theme.py is not here."""
    ui = theme.get("ui") or {}
    get = lambda k, d: _rgb(ui[k]) if k in ui else d      # noqa: E731
    bg, panel, raised = get("bg", (7, 11, 17)), get("panel", (12, 19, 29)), get("raised", (29, 43, 61))
    line, acc, hi = get("line", (64, 88, 116)), get("accent", (86, 206, 246)), get("accentHi", (160, 232, 255))
    text, dim = get("text", (242, 248, 255)), get("dim", (166, 182, 200))
    shades = theme.get("accentShades") or []
    end = _rgb(shades[2]) if len(shades) > 2 else mix(acc, bg, 0.5)
    sel = _rgb((theme.get("start11") or {}).get("highlight") or mix(end, bg, 0.4))
    return dict(BG_0=bg, BG_1=panel, BG_2=mix(panel, raised, 0.35), BG_3=raised, BG_4=mix(raised, line, 0.4), LINE=line,
                LINE_DIM=mix(line, bg, 0.5), GREEN=acc, GREEN_HI=hi, GRAD_END=end, RED=get("alert", (236, 72, 72)),
                TITLE_TEXT=hi, TEXT=text, TEXT_2=dim, TEXT_ON_GREEN=bg, TEXT_ON_RED=bg, SKIN_SELECTION=sel,
                TINT_EDGE=34, PREVIEW_BG=mix(bg, (0, 0, 0), 0.3))


def theme_palette(theme, lib):
    """The theme's real palette: the names in themes\\<slug>\\theme.py (the file its skin was built from). Any
    name missing there, or the whole file, is made up from theme.json's colours."""
    p = palette_from_ui(theme)
    src = os.path.join(lib, "themes", theme.get("slug", ""), "theme.py")
    if os.path.isfile(src):
        try:
            names = runpy.run_path(src)
            for k in PALETTE_NAMES:
                v = names.get(k)
                if isinstance(v, (tuple, list)) and len(v) >= 3:
                    p[k] = _rgb(v)
                elif isinstance(v, (int, float)) and k == "TINT_EDGE":
                    p[k] = v
        except Exception:  # noqa: BLE001  (a theme.py that will not run: the colours from theme.json will do)
            pass
    return p


def backdrop_still(theme, lib):
    """The still picture of the backdrop: the one the theme names (BACKDROP_STILL), else any that is here."""
    slug = theme.get("slug", "")
    bdir = os.path.join(lib, "build", slug, "backdrop")
    named = []
    try:
        src = open(os.path.join(lib, "themes", slug, "theme.py"), encoding="utf-8").read()
        m = re.search(r'^BACKDROP_STILL\s*=\s*"([^"]+)"', src, re.M)
        if m:
            named.append(m.group(1))
    except OSError:
        pass
    stills = sorted(f for f in os.listdir(bdir) if f.startswith("still_")) if os.path.isdir(bdir) else []
    for f in named + ["still_0300.png", "still_0225.png", "still_0000.png"] + stills:
        if os.path.isfile(os.path.join(bdir, f)):
            return os.path.join(bdir, f)
    return None


def find_parts(theme, lib, theme_files=None):
    """Which of the theme's files are on this PC: {'video', 'video_mb', 'still', 'emblem', 'icons', 'cursors',
    'missing'}. `missing` lists, in words, what the preview has to do without."""
    slug = theme.get("slug", "")
    build = os.path.join(lib, "build", slug)
    video = os.path.join(build, "backdrop", theme.get("backdropFile") or "-")
    video_mb = 0
    for item in ((theme_files or {}).get(slug) or {}).get("DeskScapes") or []:
        if item.get("what") == "backdrop":
            video_mb = round(item.get("size", 0) / 1e6)
    emblem = next((p for p in (os.path.join(build, "artwork", scale, "start", "startbutton_normal.png")
                               for scale in ("200", "150", "100")) if os.path.isfile(p)), None)
    idir = os.path.join(build, "icons", "out", "system")
    icons = {os.path.splitext(f)[0]: os.path.join(idir, f) for f in sorted(os.listdir(idir))
             if f.lower().endswith(".ico")} if os.path.isdir(idir) else {}
    cursors = next((p for p in (os.path.join(build, "cursors", f) for f in ("preview_1x.png", "preview_1.5x.png"))
                    if os.path.isfile(p)), None)
    parts = dict(video=video if os.path.isfile(video) else None, video_mb=video_mb, still=backdrop_still(theme, lib),
                 emblem=emblem, icons=icons, cursors=cursors)
    missing = []
    if not emblem:
        missing.append("its Start button")
    if not cursors:
        missing.append("its cursors")
    if not icons:
        missing.append("its icons")
    parts["missing"] = missing
    return parts


# ====================================================================== pictures
def fit(im, size):
    """The picture filling `size` exactly: scaled until it covers, then cropped evenly."""
    W, H = size
    k = max(W / im.width, H / im.height)
    im = im.resize((max(W, round(im.width * k)), max(H, round(im.height * k))), Image.BILINEAR)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def icon_image(path, px):
    """An .ico file as a picture `px` across (from the size inside it that is nearest above)."""
    im = Image.open(path)
    try:
        sizes = sorted(im.ico.sizes())
        want = next((s for s in sizes if s[0] >= px), sizes[-1])
        im = im.ico.getimage(want)
    except Exception:  # noqa: BLE001
        pass
    return im.convert("RGBA").resize((px, px), Image.LANCZOS)


def cursor_row(path):
    """(the strip of the theme's cursors on a dark ground, the arrow alone with a clear ground) from the cursor
    preview sheet the build draws: 15 cursors across, names above, a dark row then a light row."""
    sheet = Image.open(path).convert("RGB")
    cell = sheet.width / 15
    top = round(sheet.height * 18 / 186)
    mid = round(sheet.height * 102 / 186)
    row = sheet.crop((0, top, sheet.width, mid))
    arrow = row.crop((round(cell * 0.2), 0, round(cell * 0.8), row.height))
    ground = Image.new("RGB", arrow.size, arrow.getpixel((0, 0)))
    alpha = ImageChops.difference(arrow, ground).convert("L").point(lambda v: min(255, v * 8))
    arrow = arrow.convert("RGBA")
    arrow.putalpha(alpha)
    box = alpha.getbbox()
    return row, (arrow.crop(box) if box else None)


# ====================================================================== the moving backdrop
def cache_folder(video, size, base=None):
    st = os.stat(video)
    name = re.sub(r"[^A-Za-z0-9]+", "_", os.path.basename(video))[:40]
    return os.path.join(base or os.path.join(tempfile.gettempdir(), "ThemeManiaPreview"),
                        f"{name}_{st.st_size}_{int(st.st_mtime)}_{size[0]}x{size[1]}")


def _prune(base, keep):
    """keeps the temporary folder small: the three most recent themes' frames stay"""
    try:
        dirs = sorted((d for d in (os.path.join(base, n) for n in os.listdir(base)) if os.path.isdir(d)),
                      key=os.path.getmtime, reverse=True)
    except OSError:
        return
    for d in dirs[3:]:
        if d != keep:
            shutil.rmtree(d, ignore_errors=True)


def extract_frames(ffmpeg, video, out_dir, size=VIEW, seconds=SECONDS, fps=FPS, fade=FADE, cancel=None):
    """The first `seconds` of the video as JPEGs `size` big in out_dir; returns their paths in order.

    A little more than `seconds` is taken, and the extra frames are blended into the first ones, so the last
    frame runs into the first without a jump. A finished folder is used again as it is. `cancel` (an Event) stops
    ffmpeg. Raises OSError when ffmpeg fails.
    """
    count = seconds * fps
    done = os.path.join(out_dir, "done.txt")
    names = [os.path.join(out_dir, f"f_{i:04d}.jpg") for i in range(1, count + fade + 1)]
    if os.path.exists(done):
        have = [n for n in names[:count] if os.path.exists(n)]
        if have:
            return have
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-threads", "2",
           "-t", str(seconds + fade / fps + 0.5), "-i", video, "-an", "-sn",
           "-vf", f"fps={fps},scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase:flags=bilinear,"
                  f"crop={size[0]}:{size[1]}",
           "-frames:v", str(count + fade), "-threads", "2", "-q:v", "4", os.path.join(out_dir, "f_%04d.jpg")]
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                         creationflags=NO_WINDOW | LOW_PRIORITY)
    while True:
        try:
            _out, err = p.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                p.kill()
                p.communicate()
                shutil.rmtree(out_dir, ignore_errors=True)
                raise OSError("stopped") from None
    have = [n for n in names if os.path.exists(n)]
    if p.returncode != 0 or len(have) < 2:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise OSError((err or b"").decode("utf-8", "replace").strip()[-300:] or "ffmpeg made no pictures")
    loop = have[:count]
    extra = have[count:]                                  # the frames after the loop's end, blended into its start
    for i, name in enumerate(extra):
        if i < len(loop):
            a, b = Image.open(name).convert("RGB"), Image.open(loop[i]).convert("RGB")
            Image.blend(a, b, (i + 1) / (len(extra) + 1)).save(loop[i], quality=88)
        os.remove(name)
    with open(done, "w", encoding="utf-8") as f:
        f.write(str(len(loop)))
    _prune(os.path.dirname(out_dir), out_dir)
    return loop


# ====================================================================== everything the window draws with
def pieces(theme, lib, theme_files, sizes, out_dir):
    """Saves the theme's pieces into out_dir and says what they are: {'parts', 'palette', 'files'}.

    sizes   how big each must be, in pixels: 'view' (width, height), 'emblem', 'task_icon', 'desk_icon', 'pointer'
    files   'backdrop', 'emblem', 'pointer', 'cursor_strip', 'icon_strip' (paths, when the theme has them here),
            'task' [paths] and 'desk' [[path, label]]
    """
    parts = find_parts(theme, lib, theme_files)
    os.makedirs(out_dir, exist_ok=True)
    files = dict(task=[], desk=[])

    def keep(name, im):
        path = os.path.join(out_dir, name + ".png")
        im.save(path)
        return path
    view = tuple(sizes["view"])
    if parts["still"]:
        files["backdrop"] = keep("backdrop", fit(Image.open(parts["still"]).convert("RGB"), view))
    if parts["emblem"]:
        files["emblem"] = keep("emblem", Image.open(parts["emblem"]).convert("RGBA").resize((sizes["emblem"],) * 2, Image.LANCZOS))
    icons = parts["icons"]
    files["task"] = [keep("task_" + n, icon_image(icons[n], sizes["task_icon"])) for n in TASK_ICONS if n in icons]
    files["desk"] = [[keep("desk_" + n, icon_image(icons[n], sizes["desk_icon"])), label] for n, label in DESK_ICONS if n in icons]
    shown = list(icons)[:16]
    if shown:
        px, gap = 36, 12
        strip = Image.new("RGBA", (len(shown) * (px + gap) - gap, px), (0, 0, 0, 0))
        for i, n in enumerate(shown):
            strip.alpha_composite(icon_image(icons[n], px), (i * (px + gap), 0))
        files["icon_strip"] = keep("icon_strip", strip)
    if parts["cursors"]:
        row, arrow = cursor_row(parts["cursors"])
        width = min(row.width, view[0] - 90)
        files["cursor_strip"] = keep("cursor_strip", row.resize((width, round(row.height * width / row.width)), Image.LANCZOS))
        if arrow:
            h = sizes["pointer"]
            files["pointer"] = keep("pointer", arrow.resize((max(1, round(arrow.width * h / arrow.height)), h), Image.LANCZOS))
    return dict(parts=parts, palette=theme_palette(theme, lib), files=files)
