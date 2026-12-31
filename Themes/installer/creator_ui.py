"""The theme creator's windows: "Create a theme…" in the main window, and what the main window does with the
user's own themes (Edit, Delete, Export, Import, Settings > AI Engine).

The real work is done elsewhere and only driven from here:

    theme_maker.py     colours from a picture or the AI, the readable palette, writing and building a theme
    ai_engine.py       the AI engine the user chose (colours from any engine; pictures from OpenAI or Gemini only)
    engine\\motion.py   gentle motion over a still picture (Motion.frame gives the previews their frames)

    CreatorWizard(parent, colours, edit=slug or None, on_built=fn).show()
        four steps with Back and Next: 1 Name, 2 Colours, 3 Backdrop, 4 Build
    attach(app, built_themes)      adds the buttons to theme_mania.App and returns the MainHooks that serve them
    ensure_ffmpeg(progress)        ffmpeg.exe, downloading it into <library>\\ffmpeg\\ when theme_files.json has a
                                   "tools/ffmpeg" entry (the same download-in-parts mechanism as the theme files)
    wallpaper_prompt(description, seeds)   the words sent to the picture model

Everything slow (the AI, painting, previews, the build, downloads) runs on a worker thread, so the windows never
freeze. The file, colour and yes/no dialogs are attributes of the wizard (ask_open, ask_colour, confirm), so the
tests can stand in for them.
"""
import datetime
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageOps, ImageTk

import suite
import ui_kit

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)
EXE_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
PREVIEW = (480, 270)                 # the backdrop preview, 16:9
PREVIEW_FPS = 15
MOCK = (470, 304)                    # the mock desktop on the Colours page
SETTINGS_PLACE = "Settings > AI Engine"

SEED_LABELS = (("surface", "Surface", "windows, menus and the taskbar"),
               ("primary", "Primary", "highlights and the Start button"),
               ("secondary", "Gradient end", "the other end of the gradient, and selections"),
               ("alert", "Close / alert", "the close button"),
               ("text", "Text", "the main text"))
EFFECT_LABELS = (("drift", "Slow drift"), ("rain", "Rain"), ("snow", "Snow"), ("embers", "Embers"),
                 ("fog", "Fog"), ("clouds", "Passing clouds"), ("twinkle", "Twinkling lights"),
                 ("shimmer", "Shimmer (water or heat)"))
KINDS = (("video", "My own video"), ("picture", "My own picture"),
         ("motion", "My own picture with gentle motion"), ("ai", "A picture painted by AI"))
NEEDS_PAINTER = f"A picture painted by AI needs OpenAI or Google Gemini as the AI engine ({SETTINGS_PLACE})."
NO_FFMPEG = ("Making the backdrop needs ffmpeg, a free video program, and it was not found on this PC. "
             "The theme cannot be built until it is here.")
INSTALL_FFMPEG = (" Install it yourself (for example, type \u201cwinget install ffmpeg\u201d in a PowerShell window), "
                  "then press Check again.")


def _maker():
    import theme_maker
    return theme_maker


# ====================================================================== ffmpeg
def ffmpeg_items(theme_files=None, library=None):
    """The "tools/ffmpeg" entry of theme_files.json as a list of download items ([] when there is none).

    The entry may be written as {"tools/ffmpeg": item}, {"tools/ffmpeg": [items]} or {"tools": {"ffmpeg": ...}}.
    An item is what assets.install_item takes for a theme file: kind ("file" or "zip"), tag, size, sha256, parts
    and dest. Whatever dest says, the files go into <library>\\ffmpeg\\: a "file" item becomes
    ffmpeg\\<its file name> (ffmpeg.exe unless dest names another), a "zip" item is unpacked into ffmpeg\\ and
    must hold ffmpeg.exe at its top level.
    """
    if theme_files is None:
        path = os.path.join(library or _maker().LIB, "theme_files.json")
        try:
            with open(path, encoding="utf-8") as f:
                theme_files = json.load(f)
        except (OSError, ValueError):
            theme_files = {}
    entry = theme_files.get("tools/ffmpeg") if isinstance(theme_files, dict) else None
    if entry is None and isinstance(theme_files, dict) and isinstance(theme_files.get("tools"), dict):
        entry = theme_files["tools"].get("ffmpeg")
    items = [entry] if isinstance(entry, dict) else entry if isinstance(entry, list) else []
    out = []
    for item in items:
        if not (isinstance(item, dict) and item.get("parts") and item.get("tag") and item.get("sha256")
                and isinstance(item.get("size"), int)):
            continue
        if item.get("kind") == "zip":
            out.append(dict(item, dest="ffmpeg"))
        else:
            name = os.path.basename(str(item.get("dest") or "").replace("\\", "/")) or "ffmpeg.exe"
            out.append(dict(item, kind="file", dest=os.path.join("ffmpeg", name)))
    return out


def ensure_ffmpeg(progress=None, *, theme_files=None, library=None, repo=None, cancelled=None):
    """The path of ffmpeg.exe, downloading it first if it is not on this PC.

    progress(done_bytes, total_bytes) is called while it downloads. When ffmpeg is already here (THEME_FFMPEG,
    <library>\\ffmpeg\\ffmpeg.exe or PATH: theme_maker.find_ffmpeg) nothing is downloaded. Otherwise it comes
    through the app's own download mechanism (assets.py: published in checked parts on the app's GitHub releases)
    from the "tools/ffmpeg" entry of theme_files.json, into <library>\\ffmpeg\\. There is no other source: with no
    such entry a ThemeError says, in plain English, that ffmpeg has to be installed by hand.
    """
    maker = _maker()
    library = library or maker.LIB
    exe = os.path.join(library, "ffmpeg", "ffmpeg.exe")
    found = maker.find_ffmpeg()
    if found:
        return found
    if os.path.isfile(exe):
        return exe
    items = ffmpeg_items(theme_files, library)
    if not items:
        raise maker.ThemeError("ffmpeg, the free video program that makes the backdrop, is not on this PC, and this "
                               "version of Theme Mania cannot download it." + INSTALL_FFMPEG.replace(
                                   ", then press Check again", ", then try again"))
    import assets
    if repo is None:
        import updater
        repo = updater.load_release(EXE_DIR)["repo"]
    total = sum(i["size"] for i in items)
    before = 0
    for item in items:
        assets.install_item(repo, library, item,
                            (lambda d, t, b=before: progress(b + d, total)) if progress else None, cancelled)
        before += item["size"]
    if not os.path.isfile(exe):
        raise maker.ThemeError("ffmpeg was downloaded, but ffmpeg.exe was not in the download. Install ffmpeg "
                               "yourself (for example with \u201cwinget install ffmpeg\u201d), then try again.")
    return exe


# ====================================================================== the wallpaper prompt, and what comes back
def wallpaper_prompt(description, seeds=None, name=""):
    """What the picture model is asked to paint: the theme's description as a calm 16:9 wallpaper in its colours."""
    maker = _maker()
    subject = " ".join(str(description or "").split()).rstrip(".")
    if not subject:
        subject = f"A scene to suit a desktop theme called \u201c{name.strip()}\u201d" if str(name or "").strip() \
            else "An atmospheric scene"
    s = maker.clean_seeds(seeds or maker.DEFAULT_SEEDS)

    def word(key):
        w = maker.colour_word(maker.rgb(s[key]))
        return {"black": "near-black", "grey": "charcoal", "white": "pale"}.get(w, w)
    if word("primary") == word("secondary"):
        accents = f"{word('primary')} ({s['primary']} and {s['secondary']})"
    else:
        accents = " and ".join(f"{word(k)} ({s[k]})" for k in ("primary", "secondary"))
    return (f"{subject}. A wide 16:9 desktop wallpaper. Colours: a dark {word('surface')} base ({s['surface']}) "
            f"with {accents} as the main colours. Calm, uncluttered composition, with the lower third darker and "
            "quieter so that a taskbar and desktop icons stay easy to read. No text, letters, numbers, logos, "
            "watermarks, borders or frames. Richly detailed and atmospheric.")


def keep_painted(data, dest, size=None):
    """Saves the picture the AI painted as a PNG. One smaller than the backdrop (2560 x 1440) is enlarged to fill
    it with Lanczos. Returns (path, (width, height) as painted, whether it was enlarged)."""
    size = size or _maker().SIZE
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise _maker().ThemeError(f"The picture that came back could not be opened ({e}). Press Paint again.") from None
    im = im.convert("RGB")
    painted = im.size
    small = im.width < size[0] or im.height < size[1]
    if small:
        im = ImageOps.fit(im, size, Image.LANCZOS, centering=(0.5, 0.5))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    im.save(dest, "PNG")
    return dest, painted, small


def painted_folder():
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "ThemeMania", "painted")


def engine_state(ai, settings):
    """(ready, name, why not): whether the chosen AI engine has what it needs to be asked."""
    try:
        cfg = settings.config()
        p = cfg.provider
    except Exception:  # noqa: BLE001
        return False, "the AI", "No AI engine has been chosen yet."
    name = "the service you set up" if p.id == "custom" else p.name
    if p.id == "custom" and not cfg.address:
        return False, name, "The other service has no address yet."
    if p.needs_key and not cfg.key:
        return False, name, f"{p.name} has no API key yet."
    if p.id not in ("ollama", "claude") and not cfg.model:
        return False, name, f"No model has been chosen for {name} yet."
    return True, name, ""


def ai_problem(ai, e):
    """an AiError (or anything else) as words for the user, with what to do next by its kind"""
    if isinstance(e, ai.AiError):
        text, low = e.message, e.message.lower()
        if e.kind == ai.BUSY and "minute" not in low and "wait" not in low:
            text += " Wait a minute, then ask again."
        elif e.kind == ai.THIS_REQUEST and "try" not in low:
            text += " Try again, or word it another way."
        elif e.kind == ai.SETUP and "settings" not in low:
            text += f" Put it right in {SETTINGS_PLACE}."
        return text
    if isinstance(e, _maker().ThemeError):
        return str(e)
    return f"Something went wrong: {e}"


# ====================================================================== the mock desktop
def draw_mock(cv, p, size=MOCK, backdrop=None, **extras):
    """Draws a small desktop in the palette `p` (from theme_maker.expand): a window with its title bar and caption
    buttons, text, a selection, a text field, two buttons, a Start menu with tiles, and the taskbar. The drawing
    itself is in mock_desktop.py, which the Preview window shares (it passes the theme's own pieces as `extras`)."""
    import mock_desktop
    mock_desktop.draw(cv, p, size, backdrop, **extras)


# ====================================================================== the moving preview
class Player:
    """Draws the frames of a motion preview on its own thread; the window takes them from .frames as it shows them."""

    def __init__(self, motion, picture, effects, seconds, strength, size=PREVIEW, fps=PREVIEW_FPS):
        self.stop = threading.Event()
        self.frames = queue.Queue(maxsize=6)
        self.error = None
        self.count = 0
        self._args = (motion, picture, list(effects), seconds, fps, size, strength)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        motion, picture, effects, seconds, fps, size, strength = self._args
        try:
            mo = motion.Motion(picture, effects, seconds, fps, size, strength)
            i = 0
            while not self.stop.is_set():
                im = mo.frame(i % mo.N)
                while not self.stop.is_set():
                    try:
                        self.frames.put(im, timeout=0.1)
                        break
                    except queue.Full:
                        pass
                i += 1
        except Exception as e:  # noqa: BLE001
            self.error = e


# ====================================================================== the wizard
class CreatorWizard(ui_kit.Window):
    PAGES = (("name", "Name", "What the theme is called."),
             ("colours", "Colours", "Five colours make the whole theme. Choose them any of three ways; the preview "
                                    "shows the result."),
             ("backdrop", "Backdrop", "What plays on the desktop behind your windows."),
             ("build", "Build", "Check the summary, then build the theme."))

    def __init__(self, parent, colours, edit=None, on_built=None, *, ai=None, maker=None, settings=None,
                 painted_dir=None, theme_files=None, fresh=False, start_page=0):
        if ai is None:
            import ai_engine as ai
        self.ai = ai
        self.maker = maker or _maker()
        self.settings = settings or ai.default_settings()
        self.on_built = on_built
        self.painted_dir = painted_dir or painted_folder()
        self.theme_files = theme_files
        self.editing = edit
        self.fresh = bool(fresh)         # an imported theme: treated as new (removed again if never built)
        self.ffmpeg = None
        self.ffmpeg_download = []
        self.can_paint = False
        self.ai_name = "the AI"
        self.build_tried = False
        self.built_slug = None
        from tkinter import colorchooser, filedialog, messagebox
        self.ask_open = filedialog.askopenfilename
        self.ask_colour = colorchooser.askcolor
        self.confirm = messagebox.askyesno
        super().__init__(parent, colours, "Change a theme" if edit and not fresh else "Create a theme",
                         (1060, 820), (940, 640))
        m = self.maker
        self.tmp = tempfile.mkdtemp(prefix="tm_creator_")
        self.page = 0
        self.seeds = dict(m.DEFAULT_SEEDS)
        self.palette = m.expand(self.seeds)
        self.tags = None
        self.ai_result = None
        self.ai_busy = False
        self.ai_ok = False
        self.colours_from = ""
        self.video_path = ""
        self.picture_path = ""
        self.ai_picture = ""
        self.video_thumb = ""
        self.auto_prompt = ""
        self.painting = False
        self.player = None
        self.photo = None
        self.mock_photo = None
        self._preview_job = None
        self._preview_gen = 0
        self.building = False
        self.built = False
        self.created_slug = None         # a new theme written by this wizard (removed again if it is never built)
        self.cancel_build = None
        self._close_when_stopped = False
        self.kind = tk.StringVar(value="picture")
        self.ai_motion = tk.BooleanVar(value=False)
        self.effects = {e: tk.BooleanVar(value=False) for e, _label in EFFECT_LABELS}
        self.strength = tk.DoubleVar(value=0.5)
        self.seconds = tk.IntVar(value=20)
        self.name = tk.StringVar()
        self._build_ui()
        if edit:
            self._load(edit)
        self.set_seeds(self.seeds)
        self.go(start_page if edit else 0)

    # -------------------------------------------------- layout
    def _build_ui(self):
        w, c = self.win, self.c
        head = self.frame(w)
        head.pack(fill="x", padx=20, pady=(16, 6))
        self.step_title = self.label(head, "", "title")
        self.step_title.pack(anchor="w", fill="x")
        self.step_hint = self.label(head, "", "dim", wrap=True)
        self.step_hint.pack(fill="x")

        bar = self.frame(w)
        bar.pack(side="bottom", fill="x", padx=20, pady=(8, 16))
        self.bar = bar
        self.next_btn = ttk.Button(bar, text="Next", style="Main.TButton", command=self.next_clicked, width=14)
        self.next_btn.pack(side="right")
        self.back_btn = ttk.Button(bar, text="Back", command=self.back_clicked, width=9)
        self.back_btn.pack(side="right", padx=(0, 10))
        self.cancel_btn = ttk.Button(bar, text="Cancel", command=self.cancel_clicked, width=9)
        self.cancel_btn.pack(side="right", padx=(0, 10))
        self.status = self.label(bar, "", "dim", wrap=True)
        self.status.pack(side="left", fill="x", expand=True, padx=(0, 14))

        self.body = self.frame(w)
        self.body.pack(fill="both", expand=True, padx=20, pady=(6, 0))
        self.pages = [self._page_name(), self._page_colours(), self._page_backdrop(), self._page_build()]
        bar.lift()                       # Tab goes through the page first, then Cancel, Back and Next
        for b in (self.cancel_btn, self.back_btn, self.next_btn):
            b.lift()
        w.bind("<Return>", self._enter)

    def _enter(self, e):
        if isinstance(e.widget, (ttk.Button, ttk.Combobox, tk.Text, tk.Button)):
            return None
        self.next_clicked()
        return "break"

    # ---------------------------------------- page 1: name
    def _page_name(self):
        f = self.frame(self.body)
        self.label(f, "A theme is made from five colours and a backdrop. Theme Mania works out everything else from "
                      "them: the window frames, taskbar, Start menu, cursor, icons and the colours of your apps. "
                      "Nothing on this PC changes until you choose Apply in the main window.",
                   "dim", wrap=True).pack(fill="x", pady=(4, 18))
        self.label(f, "Name", "head").pack(anchor="w")
        self.name_entry = ttk.Entry(f, textvariable=self.name, width=44, font=(ui_kit.FONT, 11))
        self.name_entry.pack(anchor="w", pady=(4, 2))
        self.name_hint = self.label(f, "2 to 40 characters: letters, digits, spaces, hyphens and underscores.", "hint")
        self.name_hint.pack(anchor="w", pady=(0, 18))
        self.label(f, "Description (optional)", "head").pack(anchor="w")
        self.desc = self.text(f, height=3, width=70)
        self.desc.pack(anchor="w", fill="x", pady=(4, 2))
        ui_kit.text_tab_moves_on(self.desc)
        self.label(f, "One sentence for the theme list, such as \u201cThunderstorm theme in dark blues with "
                      "lightning-yellow highlights\u201d. It is also where the AI starts when it paints a wallpaper. "
                      "Leave it empty and the AI's own description is used if you ask it for colours.",
                   "hint", wrap=True).pack(fill="x")
        return f

    # ---------------------------------------- page 2: colours
    def _page_colours(self):
        f = self.frame(self.body)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        scroll = ui_kit.ScrollFrame(f, self.c["bg"])    # scrolls if the window is made too short for it
        scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left = scroll.body
        right = self.frame(f)
        right.grid(row=0, column=1, sticky="n")

        # -- the AI
        self.label(left, "Describe it to the AI", "head").pack(anchor="w")
        self.ai_prompt_hint = self.label(left, "", "hint", wrap=True)
        self.ai_prompt_hint.pack(fill="x", pady=(0, 3))
        self.ai_text = self.text(left, height=3, width=40)
        self.ai_text.pack(fill="x")
        ui_kit.text_tab_moves_on(self.ai_text)
        self.ai_text.bind("<Return>", lambda e: (self.ask_ai(), "break")[1])
        row = self.frame(left)
        row.pack(fill="x", pady=(6, 0))
        self.ask_btn = ttk.Button(row, text="Ask", command=self.ask_ai, width=8)
        self.ask_btn.pack(side="left")
        self.afresh_btn = ttk.Button(row, text="Start again", command=self.ai_start_again)
        self.ai_set_btn = ttk.Button(row, text="AI Engine…", command=self.open_ai_settings)
        self.ai_set_btn.pack(side="right")
        self.ai_who = self.label(left, "", "hint", wrap=True)
        self.ai_who.pack(fill="x", pady=(5, 0))
        self.ai_status = self.label(left, "", "dim", wrap=True)
        self.ai_status.pack(fill="x", pady=(3, 0))

        # -- a picture
        self.label(left, "Take them from a picture", "head").pack(anchor="w", pady=(14, 0))
        row = self.frame(left)
        row.pack(fill="x", pady=(4, 0))
        self.from_pic_btn = ttk.Button(row, text="Choose a picture…", command=self.colours_from_picture)
        self.from_pic_btn.pack(side="left")
        self.from_pic_note = self.label(row, "", "dim", wrap=True)
        self.from_pic_note.pack(side="left", fill="x", expand=True, padx=(12, 0))

        # -- by hand
        self.label(left, "Or choose them by hand", "head").pack(anchor="w", pady=(14, 2))
        grid = self.frame(left)
        grid.pack(fill="x")
        grid.columnconfigure(2, weight=1)
        self.swatches, self.hex_labels = {}, {}
        for r, (key, name, what) in enumerate(SEED_LABELS):
            edge = tk.Frame(grid, bg=self.c["line"])     # a line round the swatch, so a dark colour still shows
            edge.grid(row=r, column=0, pady=3)
            b = tk.Button(edge, width=5, relief="flat", bd=0, cursor="hand2", highlightthickness=0, takefocus=1,
                          command=lambda k=key: self.pick_colour(k))
            b.pack(padx=1, pady=1, ipady=1)
            b.bind("<FocusIn>", lambda e, f=edge: f.configure(bg=self.c["accentHi"]))
            b.bind("<FocusOut>", lambda e, f=edge: f.configure(bg=self.c["line"]))
            self.swatches[key] = b
            self.hex_labels[key] = tk.Label(grid, text="", width=8, bg=self.c["bg"], fg=self.c["text"],
                                            font=("Cascadia Mono", 9), anchor="w")
            self.hex_labels[key].grid(row=r, column=1, padx=(10, 6))
            lab = tk.Label(grid, text=f"{name}: {what}", bg=self.c["bg"], fg=self.c["text"], font=(ui_kit.FONT, 10),
                           anchor="w", justify="left")
            lab.grid(row=r, column=2, sticky="ew")

        # -- the preview
        self.label(right, "Preview", "head").pack(anchor="w")
        self.mock = tk.Canvas(right, width=MOCK[0], height=MOCK[1], highlightthickness=1,
                              highlightbackground=self.c["line"], bg=self.c["panel"], borderwidth=0)
        self.mock.pack(pady=(4, 8))
        self.notes_head = self.label(right, "", "head")
        self.notes_head.pack(anchor="w", fill="x")
        self.notes = self.label(right, "", "dim", wraplength=MOCK[0] - 6)
        self.notes.pack(anchor="w", fill="x")
        return f

    # ---------------------------------------- page 3: backdrop
    def _page_backdrop(self):
        f = self.frame(self.body)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        scroll = ui_kit.ScrollFrame(f, self.c["bg"])
        scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left = scroll.body
        right = self.frame(f)
        right.grid(row=0, column=1, sticky="n")

        self.kind_radios = {}
        for value, text in KINDS:
            rb = ttk.Radiobutton(left, text=text, value=value, variable=self.kind, command=self.kind_changed)
            rb.pack(anchor="w")
            self.kind_radios[value] = rb
        self.painter_note = self.label(left, NEEDS_PAINTER, "hint", wrap=True)
        self.painter_note.pack(fill="x", padx=(24, 0))

        self.detail = self.frame(left)
        self.detail.pack(fill="x", pady=(12, 0))
        # -- my own video
        self.video_box = self.frame(self.detail)
        row = self.frame(self.video_box)
        row.pack(fill="x")
        ttk.Button(row, text="Choose a video…", command=self.choose_video).pack(side="left")
        self.video_note = self.label(row, "No video chosen yet.", "dim", wrap=True)
        self.video_note.pack(side="left", fill="x", expand=True, padx=(12, 0))
        self.label(self.video_box, "It is fitted to 2560 \u00d7 1440 and plays round and round, without sound. A short "
                                   "clip whose end matches its start loops best.", "hint", wrap=True).pack(fill="x", pady=(6, 0))
        # -- my own picture (with or without motion)
        self.picture_box = self.frame(self.detail)
        row = self.frame(self.picture_box)
        row.pack(fill="x")
        ttk.Button(row, text="Choose a picture…", command=self.choose_picture).pack(side="left")
        self.picture_note = self.label(row, "No picture chosen yet.", "dim", wrap=True)
        self.picture_note.pack(side="left", fill="x", expand=True, padx=(12, 0))
        self.label(self.picture_box, "It is fitted to 2560 \u00d7 1440, trimming the edges if its shape is different.",
                   "hint", wrap=True).pack(fill="x", pady=(6, 0))
        # -- painted by the AI
        self.ai_box = self.frame(self.detail)
        self.label(self.ai_box, "What should the AI paint?", "head").pack(anchor="w")
        self.prompt = self.text(self.ai_box, height=6, width=40)
        self.prompt.pack(fill="x", pady=(4, 0))
        ui_kit.text_tab_moves_on(self.prompt)
        row = self.frame(self.ai_box)
        row.pack(fill="x", pady=(6, 0))
        self.paint_btn = ttk.Button(row, text="Paint it", command=self.paint_picture)
        self.paint_btn.pack(side="left")
        self.reprompt_btn = ttk.Button(row, text="Write it again from the description", command=lambda: self.fill_prompt(True))
        self.reprompt_btn.pack(side="left", padx=(10, 0))
        self.paint_bar = ttk.Progressbar(self.ai_box, mode="indeterminate", length=200)
        self.cost_note = self.label(self.ai_box, "", "hint", wrap=True)
        self.cost_note.pack(fill="x", pady=(6, 0))
        self.paint_status = self.label(self.ai_box, "", "dim", wrap=True)
        self.paint_status.pack(fill="x", pady=(3, 0))
        self.ai_motion_cb = ttk.Checkbutton(self.ai_box, text="Add gentle motion to the painted picture",
                                            variable=self.ai_motion, command=self.kind_changed)
        self.ai_motion_cb.pack(anchor="w", pady=(6, 0))
        # -- gentle motion
        self.motion_box = self.frame(left)
        self.label(self.motion_box, "Gentle motion", "head").pack(anchor="w")
        self.label(self.motion_box, "Tick one or more. The movement loops without a visible join.", "hint",
                   wrap=True).pack(fill="x")
        grid = self.frame(self.motion_box)
        grid.pack(fill="x", pady=(4, 0))
        for i, (effect, text) in enumerate(EFFECT_LABELS):
            ttk.Checkbutton(grid, text=text, variable=self.effects[effect], command=self.motion_changed).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, 22))
        row = self.frame(self.motion_box)
        row.pack(fill="x", pady=(8, 0))
        self.label(row, "Strength", "text").pack(side="left")
        self.label(row, "subtle", "hint").pack(side="left", padx=(12, 6))
        self.strength_scale = ttk.Scale(row, from_=0.1, to=1.0, variable=self.strength, length=170,
                                        command=lambda v: self.motion_changed())
        self.strength_scale.pack(side="left")
        self.label(row, "strong", "hint").pack(side="left", padx=(6, 0))
        row = self.frame(self.motion_box)
        row.pack(fill="x", pady=(8, 0))
        self.label(row, "The loop lasts", "text").pack(side="left")
        self.seconds_box = ttk.Spinbox(row, from_=4, to=60, increment=2, textvariable=self.seconds, width=4,
                                       command=self.motion_changed)
        self.seconds_box.pack(side="left", padx=8)
        self.label(row, "seconds (longer takes longer to build)", "text").pack(side="left")
        # -- ffmpeg
        self.ffmpeg_box = self.frame(left)
        self.ffmpeg_note = self.label(self.ffmpeg_box, "", "warn", wrap=True)
        self.ffmpeg_note.pack(fill="x")
        self.ffmpeg_btn = ttk.Button(self.ffmpeg_box, text="Check again", command=self.ffmpeg_clicked)
        self.ffmpeg_btn.pack(anchor="w", pady=(6, 0))

        # -- the preview
        self.label(right, "Preview", "head").pack(anchor="w")
        self.shot = tk.Canvas(right, width=PREVIEW[0], height=PREVIEW[1], highlightthickness=1,
                              highlightbackground=self.c["line"], bg=self.c["panel"], borderwidth=0)
        self.shot.pack(pady=(4, 6))
        self.shot_note = self.label(right, "", "hint", wraplength=PREVIEW[0] - 6)
        self.shot_note.pack(anchor="w", fill="x")
        row = self.frame(right)
        row.pack(fill="x", pady=(8, 0))
        self.play_btn = ttk.Button(row, text="Play preview", command=self.toggle_play)
        self.play_btn.pack(side="left")
        self.use_colours_btn = ttk.Button(row, text="Use the picture's colours", command=self.use_picture_colours)
        self.use_colours_btn.pack(side="left", padx=(10, 0))
        self.use_colours_note = self.label(right, "", "dim", wraplength=PREVIEW[0] - 6)
        self.use_colours_note.pack(anchor="w", fill="x", pady=(6, 0))
        return f

    # ---------------------------------------- page 4: build
    def _page_build(self):
        f = self.frame(self.body)
        top = self.frame(f, card=True, padx=14, pady=12)
        top.pack(fill="x", pady=(4, 0))
        top.columnconfigure(1, weight=1)
        self.sum_labels = {}
        for r, key in enumerate(("Name", "Colours", "Backdrop")):
            self.label(top, key, "dim").grid(row=r, column=0, sticky="nw", padx=(0, 16), pady=3)
            if key == "Colours":
                self.sum_swatches = tk.Canvas(top, width=5 * 30, height=22, bg=self.c["panel"], highlightthickness=0)
                self.sum_swatches.grid(row=r, column=1, sticky="w", pady=3)
            else:
                lab = self.label(top, "", "text", wrap=True)
                lab.grid(row=r, column=1, sticky="ew", pady=3)
                self.sum_labels[key] = lab
        self.build_hint = self.label(f, "", "dim", wrap=True)
        self.build_hint.pack(fill="x", pady=(10, 8))
        self.progress = ttk.Progressbar(f, mode="determinate", maximum=100)
        self.progress.pack(fill="x")
        self.step_label = self.label(f, "", "text", wrap=True)
        self.step_label.pack(fill="x", pady=(6, 6))
        self.log = tk.Text(f, height=10, font=("Cascadia Mono", 9), wrap="word", relief="flat", borderwidth=8,
                           bg=self.c["panel"], fg=self.c["text"], insertbackground=self.c["text"], state="disabled",
                           takefocus=0)
        self.log.pack(fill="both", expand=True)
        return f

    def show(self, focus=None):
        """On the screen, with the keyboard in the first box to fill in (or on the Build button)."""
        first = self.next_btn if self.page else self.desc if self.editing else self.name_entry
        return super().show(focus or first)

    # -------------------------------------------------- moving between the steps
    def go(self, i):
        i = max(0, min(len(self.pages) - 1, i))
        if self.pages[self.page].winfo_manager():
            self.pages[self.page].pack_forget()
        if i != 2:
            self.stop_play()
        self.page = i
        key, title, hint = self.PAGES[i]
        self.step_title.configure(text=f"Step {i + 1} of {len(self.PAGES)}: {title}")
        self.step_hint.configure(text=hint)
        self.pages[i].pack(fill="both", expand=True)
        self.say(self.status, "")
        self.back_btn.state(["!disabled"] if i > 0 and not self.building else ["disabled"])
        self.next_btn.configure(text="Next")
        self.next_btn.state(["!disabled"])
        getattr(self, "_enter_" + key)()

    def back_clicked(self):
        if self.page > 0 and not self.building:
            self.go(self.page - 1)

    def next_clicked(self):
        if self.building:
            return
        key = self.PAGES[self.page][0]
        if key == "build":
            self.close() if self.built else self.start_build()
            return
        problem = getattr(self, "_check_" + key)()
        if problem:
            self.say(self.status, problem, "warn")
            return
        self.go(self.page + 1)

    # ---------------------------------------- name
    def _enter_name(self):
        if self.editing:
            self.name_entry.state(["disabled"])
            self.name_hint.configure(text="An imported theme keeps its name." if self.fresh
                                     else "The name of a theme you have already made cannot be changed.")
            self.desc.focus_set()
        else:
            self.name_entry.focus_set()

    def description(self):
        return " ".join(self.desc.get("1.0", "end").split())

    def _check_name(self):
        m = self.maker
        try:
            name = m.clean_name(self.name.get())
            if not self.editing:
                m._check_free(name, m.slug_for(name), self.created_slug == m.slug_for(name))
        except m.ThemeError as e:
            return str(e)
        self.name.set(name)
        return None

    # ---------------------------------------- colours
    def _enter_colours(self):
        self.refresh_ai_state()
        self.redraw_mock()

    def _check_colours(self):
        return "Wait for the AI's answer first." if self.ai_busy else None

    def set_seeds(self, seeds, source=None):
        """Takes new seed colours: the swatches show them as chosen, the preview shows the corrected palette."""
        m = self.maker
        self.seeds = m.clean_seeds({k: seeds.get(k) for k in m.SEED_NAMES})
        self.palette = m.expand(self.seeds)
        if source is not None:
            self.colours_from = source
        for key, btn in self.swatches.items():
            btn.configure(bg=self.seeds[key], activebackground=self.seeds[key])
            self.hex_labels[key].configure(text=self.seeds[key])
        self.redraw_mock()
        notes = list(self.palette.notes)
        if notes:
            self.notes_head.configure(text="Corrected so that everything is readable")
            self.notes.configure(text="\n".join("\u2022 " + n for n in notes))
        else:
            self.notes_head.configure(text="Nothing needed correcting")
            self.notes.configure(text="Every text and button in this theme is easy to read as it is.")

    def redraw_mock(self):
        self.mock_photo = None
        pic = self.current_picture() if self.kind.get() != "video" else self.video_thumb
        if pic and os.path.isfile(pic):
            try:
                with Image.open(pic) as im:
                    self.mock_photo = ImageTk.PhotoImage(ImageOps.fit(im.convert("RGB"), MOCK, Image.BILINEAR), master=self.win)
            except Exception:  # noqa: BLE001
                self.mock_photo = None
        draw_mock(self.mock, self.palette, MOCK, self.mock_photo)

    def pick_colour(self, key):
        name = next(n for k, n, _w in SEED_LABELS if k == key)
        got = self.ask_colour(color=self.seeds[key], title=f"{name} colour", parent=self.win)
        if got and got[1]:
            self.set_seeds(dict(self.seeds, **{key: got[1]}), "chosen by hand")

    def colours_from_picture(self, path=None):
        m = self.maker
        path = path or self.ask_open(parent=self.win, title="Choose a picture",
                                     filetypes=[("Pictures", " ".join("*" + t for t in m.PICTURE_TYPES)), ("All files", "*.*")])
        if not path:
            return
        self.say(self.from_pic_note, "Looking at the picture…")

        def done(seeds):
            self.set_seeds(seeds, f"taken from {os.path.basename(path)}")
            self.tags = seeds.get("tags") or self.tags
            also = ""
            if not self.picture_path and os.path.splitext(path)[1].lower() in m.PICTURE_TYPES:
                self.set_picture(path)
                also = " It is also set as the backdrop picture; you can change that on the next step."
            self.say(self.from_pic_note, f"Colours taken from {os.path.basename(path)}.{also}", "ok")
        self.run(lambda: m.seeds_from_picture(path), done,
                 lambda e: self.say(self.from_pic_note, str(e) if isinstance(e, m.ThemeError) else f"Something went wrong: {e}", "warn"))

    # -- the AI
    def refresh_ai_state(self):
        """Says who will answer, or why the AI cannot be asked yet; for Ollama, looks whether it is running."""
        ready, name, why = engine_state(self.ai, self.settings)
        self.ai_name = name
        choose = f"Choose the AI in {SETTINGS_PLACE}."
        self._set_ai_ready(ready, f"Will be answered by {name}. {choose}" if ready else f"{why} {choose}")
        try:
            is_ollama = self.settings.engine == "ollama"
        except Exception:  # noqa: BLE001
            is_ollama = False
        if ready and is_ollama:
            self._set_ai_ready(False, "Looking for Ollama on this PC…")
            address = None
            try:
                address = self.settings.get_address("ollama") or None
            except Exception:  # noqa: BLE001
                pass

            def done(running):
                if self.settings.engine != "ollama":
                    return
                if running:
                    self._set_ai_ready(True, f"Will be answered by Ollama. {choose}")
                else:
                    self._set_ai_ready(False, "Ollama isn't running on this PC, so the AI cannot be asked. Start "
                                              f"Ollama, or choose another AI in {SETTINGS_PLACE}.")
            self.run(lambda: bool(self.ai.ollama_running(address)), done, lambda e: done(False))

    def _set_ai_ready(self, ready, words):
        self.ai_ok = ready
        self.ai_who.configure(text=words, fg=self.c["dim"])
        self.ai_text.configure(state="normal" if ready else "disabled",
                               fg=self.c["text"] if ready else self.c["dim"])
        self.ask_btn.state(["!disabled"] if ready and not self.ai_busy else ["disabled"])
        self._ai_hint()

    def _ai_hint(self):
        if self.ai_result:
            self.ai_prompt_hint.configure(text="Ask for a change, such as \u201ca bit darker\u201d or \u201cwarmer "
                                               "highlights\u201d, or press Start again for a new idea.")
            if not self.afresh_btn.winfo_manager():
                self.afresh_btn.pack(side="left", padx=(10, 0))
        else:
            self.ai_prompt_hint.configure(text="Say what the theme should look like, such as \u201ca thunderstorm in "
                                               "dark blues with lightning-yellow highlights\u201d, then press Ask.")
            if self.afresh_btn.winfo_manager():
                self.afresh_btn.pack_forget()

    def ai_start_again(self):
        self.ai_result = None
        self.ai_text.delete("1.0", "end")
        self.say(self.ai_status, "")
        self._ai_hint()

    def ask_ai(self):
        if self.ai_busy or not self.ai_ok:
            return
        m = self.maker
        request = " ".join(self.ai_text.get("1.0", "end").split())
        if not request:
            self.say(self.ai_status, "Type what the theme should look like first.", "warn")
            return
        previous = None
        if self.ai_result:               # a follow-up: the AI changes only what is asked, from the colours as they are now
            previous = dict(self.ai_result, **self.seeds)
            previous["description"] = self.description() or self.ai_result.get("description", "")
        name = self.ai_name
        self.ai_busy = True
        self.ask_btn.state(["disabled"])
        self.say(self.ai_status, f"Asking {name}…")

        def done(result):
            self.ai_busy = False
            self.ai_result = result
            self.tags = result.get("tags") or self.tags
            if result.get("description") and (not self.description() or previous):
                self.desc.delete("1.0", "end")
                self.desc.insert("1.0", result["description"])
            self.set_seeds(result, "proposed by the AI")
            words = result.get("summary") or "The colours have been chosen."
            if result.get("notes"):
                words += " " + " ".join(result["notes"])
            self.say(self.ai_status, words, "text")
            self.ai_text.delete("1.0", "end")
            self._set_ai_ready(True, f"Answered by {name}. Choose the AI in {SETTINGS_PLACE}.")

        def failed(e):
            self.ai_busy = False
            self.ask_btn.state(["!disabled"] if self.ai_ok else ["disabled"])
            self.say(self.ai_status, ai_problem(self.ai, e), "warn")
        self.run(lambda: m.seeds_from_ai(request, None, previous, self.settings), done, failed)

    def open_ai_settings(self):
        import ai_settings_ui

        def closed():
            if self.closed:
                return
            if not ui_kit.QUIET:
                try:
                    self.win.grab_set()
                except tk.TclError:
                    pass
            self.refresh_ai_state()
            self.refresh_painter()
        self.settings_window = ai_settings_ui.AiSettingsWindow(self.win, self.c, self.settings, self.ai, on_close=closed)
        self.settings_window.show()
        return self.settings_window

    # ---------------------------------------- backdrop
    def _enter_backdrop(self):
        self.refresh_painter()
        self.refresh_ffmpeg()
        self.fill_prompt(False)
        self.kind_changed()

    def refresh_painter(self):
        """A picture painted by AI is offered only when the chosen engine is OpenAI or Google Gemini."""
        try:
            can = bool(self.ai.supports_images(settings=self.settings))
        except Exception:  # noqa: BLE001
            can = False
        self.can_paint = can
        self.kind_radios["ai"].state(["!disabled"] if can else ["disabled"])
        if can:
            if self.painter_note.winfo_manager():
                self.painter_note.pack_forget()
            cfg = self.settings.config()
            size = self.ai.picture_request_size(cfg.service, *self.maker.SIZE)
            self.cost_note.configure(text=f"Painted by {cfg.provider.name} ({cfg.image_model}), asked for "
                                          f"{size.replace('x', ' × ')}. Each picture, and each Paint again, is paid "
                                          f"for from your account with {cfg.provider.name}.")
        else:
            if not self.painter_note.winfo_manager():
                self.painter_note.pack(fill="x", padx=(24, 0), after=self.kind_radios["ai"])
            if self.kind.get() == "ai":                  # the engine was changed: a picture already painted is kept
                self.kind.set("motion" if self.ai_motion.get() and self.ai_picture else "picture")
                if self.ai_picture:
                    self.set_picture(self.ai_picture)

    def has_motion(self):
        return self.kind.get() == "motion" or (self.kind.get() == "ai" and self.ai_motion.get())

    def current_picture(self):
        return self.ai_picture if self.kind.get() == "ai" else self.picture_path if self.kind.get() != "video" else ""

    def chosen_effects(self):
        return [e for e in self.maker.EFFECTS if e in self.effects and self.effects[e].get()]

    def loop_seconds(self):
        try:
            return max(4, min(60, int(float(self.seconds.get()))))
        except (tk.TclError, ValueError):
            return 20

    def kind_changed(self):
        kind = self.kind.get()
        for box, on in ((self.video_box, kind == "video"), (self.picture_box, kind in ("picture", "motion")),
                        (self.ai_box, kind == "ai")):
            if on and not box.winfo_manager():
                box.pack(fill="x")
            elif not on and box.winfo_manager():
                box.pack_forget()
        if self.has_motion():
            if not self.motion_box.winfo_manager():
                self.motion_box.pack(fill="x", pady=(14, 0), after=self.detail)
        elif self.motion_box.winfo_manager():
            self.motion_box.pack_forget()
        self.stop_play()
        self.say(self.status, "")
        self.say(self.use_colours_note, "")
        self.use_colours_btn.configure(text="Use the video's colours" if kind == "video" else "Use the picture's colours")
        self.update_backdrop_buttons()
        self.schedule_preview()

    def motion_changed(self):
        self.say(self.status, "")
        self.update_backdrop_buttons()
        if self.player:
            self.stop_play()
            self.toggle_play()
        else:
            self.schedule_preview()

    def update_backdrop_buttons(self):
        pic = self.current_picture()
        can_play = bool(self.has_motion() and pic and self.chosen_effects())
        self.play_btn.state(["!disabled"] if can_play else ["disabled"])
        self.use_colours_btn.state(["!disabled"] if (pic or (self.kind.get() == "video" and self.video_thumb))
                                   else ["disabled"])
        self.paint_btn.configure(text="Paint again" if self.ai_picture else "Paint it")
        self.paint_btn.state(["disabled"] if self.painting else ["!disabled"])

    def choose_video(self, path=None):
        m = self.maker
        path = path or self.ask_open(parent=self.win, title="Choose a video",
                                     filetypes=[("Videos", " ".join("*" + t for t in m.VIDEO_TYPES)), ("All files", "*.*")])
        if not path:
            return
        if os.path.splitext(path)[1].lower() not in m.VIDEO_TYPES:
            self.say(self.video_note, f"That is not a video file Theme Mania can use ({', '.join(m.VIDEO_TYPES)}).", "warn")
            return
        self.video_path = os.path.abspath(path)
        self.video_thumb = ""
        self.say(self.status, "")
        self.say(self.video_note, os.path.basename(path), "text")
        self.update_backdrop_buttons()
        self.schedule_preview()

    def choose_picture(self, path=None):
        m = self.maker
        path = path or self.ask_open(parent=self.win, title="Choose a picture",
                                     filetypes=[("Pictures", " ".join("*" + t for t in m.PICTURE_TYPES)), ("All files", "*.*")])
        if not path:
            return
        if os.path.splitext(path)[1].lower() not in m.PICTURE_TYPES:
            self.say(self.picture_note, f"That is not a picture file Theme Mania can use ({', '.join(m.PICTURE_TYPES)}).", "warn")
            return
        self.set_picture(path)
        self.say(self.status, "")
        self.update_backdrop_buttons()
        self.schedule_preview()

    def set_picture(self, path):
        self.picture_path = os.path.abspath(path)
        words = os.path.basename(path)
        try:
            with Image.open(path) as im:
                w, h = im.size
            words += f" ({w} \u00d7 {h})"
            if w < self.maker.SIZE[0] or h < self.maker.SIZE[1]:
                words += ". It is smaller than 2560 \u00d7 1440, so it will be enlarged and may look a little soft."
        except Exception:  # noqa: BLE001
            pass
        self.say(self.picture_note, words, "text")

    # -- painting
    def fill_prompt(self, force):
        """Writes the wallpaper description from the theme's description and colours, unless the user has typed
        their own (force: write it again whatever is there)."""
        now = self.prompt.get("1.0", "end").strip()
        if force or not now or now == self.auto_prompt:
            self.auto_prompt = wallpaper_prompt(self.description(), self.seeds, self.name.get())
            self.prompt.delete("1.0", "end")
            self.prompt.insert("1.0", self.auto_prompt)

    def paint_picture(self):
        if self.painting or not self.can_paint:
            return
        prompt = " ".join(self.prompt.get("1.0", "end").split())
        if not prompt:
            self.say(self.paint_status, "Say what to paint first.", "warn")
            return
        m, ai = self.maker, self.ai
        name = self.settings.config().provider.name
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            stem = m.slug_for(self.name.get())
        except m.ThemeError:
            stem = "wallpaper"
        dest = os.path.join(self.painted_dir, f"{stem}-{stamp}.png")
        self.painting = True
        self.stop_play()
        self.update_backdrop_buttons()
        self.paint_bar.pack(fill="x", pady=(6, 0), after=self.cost_note)
        self.paint_bar.start(40)
        self.say(self.paint_status, f"{name} is painting. This usually takes between half a minute and two minutes…")

        def work():
            data = ai.make_image(prompt, m.SIZE[0], m.SIZE[1], settings=self.settings)
            return keep_painted(data, dest, m.SIZE)

        def finish():
            self.painting = False
            self.paint_bar.stop()
            self.paint_bar.pack_forget()
            self.update_backdrop_buttons()

        def done(result):
            path, (w, h), enlarged = result
            self.ai_picture = path
            finish()
            words = f"Painted at {w} \u00d7 {h}."
            if enlarged:
                words += " That is smaller than the backdrop, so it was enlarged to 2560 \u00d7 1440 and may look a little soft."
            words += " Not right? Change the words and press Paint again. It is used like a picture of your own" \
                     ", with or without motion."
            self.say(self.paint_status, words, "ok")
            self.say(self.status, "")
            self.schedule_preview()

        def failed(e):
            finish()
            self.say(self.paint_status, ai_problem(ai, e), "warn")
        self.run(work, done, failed)

    # -- ffmpeg
    def refresh_ffmpeg(self):
        self.ffmpeg = self.maker.find_ffmpeg()
        if self.ffmpeg:
            if self.ffmpeg_box.winfo_manager():
                self.ffmpeg_box.pack_forget()
            return
        self.ffmpeg_download = ffmpeg_items(self.theme_files)
        if self.ffmpeg_download:
            mb = sum(i["size"] for i in self.ffmpeg_download) / 1e6
            self.ffmpeg_note.configure(text=NO_FFMPEG + " Theme Mania can download it for you.")
            self.ffmpeg_btn.configure(text=f"Download ffmpeg ({mb:.0f} MB)")
        else:
            self.ffmpeg_note.configure(text=NO_FFMPEG + INSTALL_FFMPEG)
            self.ffmpeg_btn.configure(text="Check again")
        if not self.ffmpeg_box.winfo_manager():
            self.ffmpeg_box.pack(fill="x", pady=(14, 0))

    def ffmpeg_clicked(self):
        if not getattr(self, "ffmpeg_download", None):
            self.refresh_ffmpeg()
            if not self.ffmpeg:
                self.say(self.status, "ffmpeg still was not found.", "warn")
            else:
                self.say(self.status, "ffmpeg was found.", "ok")
                self.schedule_preview()
            return
        self.ffmpeg_btn.state(["disabled"])

        def progress(done, total):
            self.post(self.say, self.status, f"Downloading ffmpeg… {done / 1e6:.0f} of {total / 1e6:.0f} MB")

        def done(exe):
            self.ffmpeg_btn.state(["!disabled"])
            self.say(self.status, "ffmpeg has been downloaded.", "ok")
            self.refresh_ffmpeg()
            self.schedule_preview()

        def failed(e):
            self.ffmpeg_btn.state(["!disabled"])
            self.say(self.status, str(e) if isinstance(e, self.maker.ThemeError)
                     else f"ffmpeg could not be downloaded ({e}). Check the internet connection and try again.", "warn")
        self.run(lambda: ensure_ffmpeg(progress, theme_files=self.theme_files), done, failed)

    # -- the preview
    def _motion(self):
        if self.maker.ENGINE not in sys.path:
            sys.path.insert(0, self.maker.ENGINE)
        import motion
        return motion

    def schedule_preview(self):
        if self._preview_job:
            try:
                self.win.after_cancel(self._preview_job)
            except tk.TclError:
                pass
        self._preview_job = self.win.after(180, self.update_preview)

    def show_picture(self, im, note=None):
        self.photo = ImageTk.PhotoImage(im, master=self.win)
        self.shot.delete("all")
        self.shot.create_image(0, 0, image=self.photo, anchor="nw")
        if note is not None:
            self.shot_note.configure(text=note)

    def show_words(self, words, note=""):
        self.photo = None
        self.shot.delete("all")
        self.shot.create_text(PREVIEW[0] // 2, PREVIEW[1] // 2, text=words, fill=self.c["dim"], font=(ui_kit.FONT, 10),
                              width=PREVIEW[0] - 60, justify="center")
        self.shot_note.configure(text=note)

    def update_preview(self):
        """Shows the backdrop as it stands: the picture, a still of it with the motion, or a frame of the video."""
        self._preview_job = None
        if self.closed or self.player:
            return
        self._preview_gen += 1
        gen = self._preview_gen
        kind = self.kind.get()
        m = self.maker

        def show(result):
            if gen == self._preview_gen and not self.closed and not self.player:
                self.show_picture(*result) if isinstance(result, tuple) else self.show_words(result)
                self.update_backdrop_buttons()

        def failed(e):
            if gen == self._preview_gen and not self.closed:
                self.show_words(f"The preview could not be made ({e}).")

        if kind == "video":
            path, ff = self.video_path, self.ffmpeg
            if not path:
                return self.show_words("Choose a video to see it here.")
            if not ff:
                return self.show_words("The video will show here once ffmpeg is on this PC.")

            def work():
                info = m.probe_video(path)
                if not info:
                    return "That video could not be read."
                res = subprocess.run([ff, "-v", "error", "-ss", f"{info['seconds'] * 0.25:.2f}", "-i", path,
                                      "-frames:v", "1", "-vf",
                                      f"scale={PREVIEW[0]}:{PREVIEW[1]}:force_original_aspect_ratio=increase,"
                                      f"crop={PREVIEW[0]}:{PREVIEW[1]}", "-f", "image2pipe", "-vcodec", "png", "-"],
                                     capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
                im = Image.open(io.BytesIO(res.stdout)).convert("RGB")
                thumb = os.path.join(self.tmp, "video_frame.png")
                im.save(thumb)
                self.video_thumb = thumb
                return im, (f"A frame of {os.path.basename(path)}: {info['width']} \u00d7 {info['height']}, "
                            f"{info['seconds']:.0f} seconds.")
            return self.run(work, show, failed)

        pic = self.current_picture()
        if not pic:
            return self.show_words("Press Paint it to see the picture here." if kind == "ai"
                                   else "Choose a picture to see it here.")
        effects, seconds, strength = self.chosen_effects(), self.loop_seconds(), float(self.strength.get())
        wants_motion = self.has_motion()                 # Tk is read here, never from the worker thread
        moving = wants_motion and effects

        def work():
            if moving:
                mo = self._motion().Motion(pic, effects, seconds, PREVIEW_FPS, PREVIEW, strength)
                names = ", ".join(dict(EFFECT_LABELS)[e].lower() for e in effects)
                return mo.frame(mo.N // 3), f"A still of the picture with {names}. Press Play preview to see it move."
            with Image.open(pic) as im:
                return (ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), PREVIEW, Image.LANCZOS),
                        "Tick an effect to add motion." if wants_motion else "The picture as it will fill the desktop.")
        return self.run(work, show, failed)

    def toggle_play(self):
        if self.player:
            self.stop_play()
            self.schedule_preview()
            return
        pic, effects = self.current_picture(), self.chosen_effects()
        if not (self.has_motion() and pic and effects):
            return
        try:
            motion = self._motion()
        except ImportError as e:
            self.say(self.status, f"The motion effects are not in this version of Theme Mania ({e}).", "warn")
            return
        self._preview_gen += 1
        self.player = Player(motion, pic, effects, self.loop_seconds(), float(self.strength.get()))
        self.play_btn.configure(text="Stop preview")
        self.shot_note.configure(text="Playing the loop at preview size. The finished backdrop is 2560 \u00d7 1440 "
                                      "and smoother.")
        self._play_tick(self.player)

    def _play_tick(self, player):
        if self.closed or self.player is not player:
            return
        if player.error:
            self.stop_play()
            self.show_words(f"The preview could not be played ({player.error}).")
            return
        try:
            self.show_picture(player.frames.get_nowait())
            player.count += 1
        except queue.Empty:
            pass
        self.win.after(1000 // PREVIEW_FPS, self._play_tick, player)

    def stop_play(self):
        if self.player:
            self.player.stop.set()
            self.player = None
            self.play_btn.configure(text="Play preview")

    def use_picture_colours(self):
        m = self.maker
        pic = self.video_thumb if self.kind.get() == "video" else self.current_picture()
        if not pic:
            return
        what = "video" if self.kind.get() == "video" else "picture"

        def done(seeds):
            self.set_seeds(seeds, f"taken from the backdrop {what}")
            self.tags = seeds.get("tags") or self.tags
            self.say(self.use_colours_note, f"The theme's colours now come from this {what}. Press Back to see them, "
                                            f"or to change them.", "ok")
        self.run(lambda: m.seeds_from_picture(pic), done,
                 lambda e: self.say(self.use_colours_note, str(e), "warn"))

    def backdrop(self):
        """The backdrop choice as theme_maker.create_theme takes it. Raises ValueError saying what is missing."""
        kind = self.kind.get()
        if kind == "video":
            if not self.video_path:
                raise ValueError("Choose a video first, or pick another kind of backdrop.")
            return {"video": self.video_path}
        pic = self.current_picture()
        if not pic:
            raise ValueError("Press Paint it first, or pick another kind of backdrop." if kind == "ai"
                             else "Choose a picture first.")
        if not os.path.isfile(pic):
            raise ValueError(f"The picture is no longer there: {pic}")
        if not self.has_motion():
            return {"picture": pic}
        if not self.chosen_effects():
            raise ValueError("Tick at least one kind of motion" + (", or untick \u201cAdd gentle motion\u201d."
                                                                   if kind == "ai" else ", or choose \u201cMy own picture\u201d."))
        return {"picture": pic, "effects": self.chosen_effects(), "seconds": self.loop_seconds(),
                "strength": round(float(self.strength.get()), 2)}

    def _check_backdrop(self):
        if self.painting:
            return "Wait for the picture to be painted first."
        try:
            self.backdrop()
        except ValueError as e:
            return str(e)
        self.refresh_ffmpeg()
        if not self.ffmpeg:
            return "ffmpeg is needed before the theme can be built: see the note above."
        return None

    def describe_backdrop(self):
        try:
            b = self.backdrop()
        except ValueError as e:
            return str(e)
        if "video" in b:
            own = os.path.normcase(os.path.abspath(b["video"])).startswith(os.path.normcase(self.maker.THEMES) + os.sep)
            return (("The theme's own video" if own else f"Your video {os.path.basename(b['video'])}")
                    + ", fitted to 2560 \u00d7 1440 and looped.")
        own = os.path.normcase(os.path.abspath(b["picture"])).startswith(os.path.normcase(self.maker.THEMES) + os.sep)
        what = ("The picture the AI painted" if self.kind.get() == "ai" else "The theme's own picture" if own
                else f"Your picture {os.path.basename(b['picture'])}")
        if not b.get("effects"):
            return what + ", still."
        names = ", ".join(dict(EFFECT_LABELS)[e].lower() for e in b["effects"])
        return f"{what} with gentle motion ({names}) in a {b['seconds']} second loop."

    # ---------------------------------------- build
    def _enter_build(self):
        self.sum_labels["Name"].configure(text=self.name.get() + (f"\n{self.description()}" if self.description() else ""))
        self.sum_labels["Backdrop"].configure(text=self.describe_backdrop())
        cv = self.sum_swatches
        cv.delete("all")
        for i, key in enumerate(self.maker.SEED_NAMES):
            cv.create_rectangle(i * 30, 1, i * 30 + 24, 21, fill=self.palette.seeds[key], outline=self.c["line"])
        slow = self.has_motion() or self.kind.get() == "video"
        self.build_hint.configure(text=(
            "Building makes the window skin, cursor, icons, sounds, app themes and the backdrop video. "
            + ("A backdrop with motion or from a video takes the longest: allow several minutes. " if slow
               else "It takes a few minutes. ")
            + "You can keep using the PC meanwhile. Nothing on this PC changes until you choose Apply in the main window."))
        self.next_btn.configure(text="Build again" if self.build_tried else "Build theme")
        if self.fresh and not self.build_tried:
            self.say(self.step_label, "This theme has been imported. Press Build theme to make it ready to apply; "
                                      "press Back first if you want to change anything.", "text")
        self.next_btn.focus_set()

    def log_line(self, line):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def start_build(self):
        if self.building:
            return
        m = self.maker
        problem = self._check_name() or self._check_backdrop()
        if problem:
            self.say(self.status, problem, "warn")
            return
        name, seeds, backdrop = self.name.get(), dict(self.seeds), self.backdrop()
        description, tags = self.description(), self.tags
        replace = bool(self.editing) or bool(self.created_slug)
        if self.created_slug and self.created_slug != m.slug_for(name):      # renamed after a build that failed
            try:
                m.delete_theme(self.created_slug)
            except Exception:  # noqa: BLE001
                pass
            self.created_slug, replace = None, False
        self.building = True
        self.build_tried = True
        self.cancel_build = threading.Event()
        self.back_btn.state(["disabled"])
        self.next_btn.state(["disabled"])
        self.cancel_btn.configure(text="Stop")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.progress.configure(value=0)
        self.say(self.status, "")
        self.say(self.step_label, "Writing the theme…", "text")

        def created(slug):
            if not self.editing:
                self.created_slug = slug

        def progress(done, total, text):
            self.post(self._build_progress, done, total, text)

        def work():
            slug = m.create_theme(name, seeds, backdrop, description, tags=tags, replace=replace)
            self.post(created, slug)
            return slug, m.build_theme(slug, progress, lambda line: self.post(self.log_line, line),
                                       cancel=self.cancel_build)
        self.run(work, self._build_done, self._build_failed)

    def _build_progress(self, done, total, text):
        self.progress.configure(value=100 * done / max(1, total))
        self.say(self.step_label, text if done >= total else f"Step {done + 1} of {total}: {text}…", "text")

    def _build_over(self):
        self.building = False
        self.cancel_btn.configure(text="Cancel")
        self.cancel_btn.state(["!disabled"])
        self.next_btn.state(["!disabled"])
        if self._close_when_stopped:
            self.win.after(10, self.close)

    def _build_done(self, value):
        slug, result = value
        self._build_over()
        self.built_slug = slug
        missing = [f for f in result.get("missing", [])]
        essential = [f for f in missing if f.endswith(".wba") or f == "theme.json"]
        if essential:
            self.back_btn.state(["!disabled"])
            self.next_btn.configure(text="Build again")
            self.say(self.step_label, "The build ended, but the window skin was not made, so the theme cannot be "
                                      "applied. The details are in the log below.", "warn")
            return
        self.built = True
        self.created_slug = None             # it is a finished theme now: closing keeps it
        self.fresh = False
        self.next_btn.configure(text="Close")
        self.cancel_btn.state(["disabled"])
        self.back_btn.state(["disabled"])        # to change it now, use Edit… in the main window
        name = self.name.get()
        words = (f"\u2713 {name} is built. Close this window and it is selected in the theme list, ready for Apply. "
                 "Nothing on this PC has been changed yet.")
        if missing:
            words += " Some parts were not made (" + ", ".join(os.path.basename(f) for f in missing) + "); see the log."
        if result.get("contrast_ok") is False:
            words += " The readability check found something to look at; see the end of the log."
        self.say(self.step_label, words, "ok" if not missing else "warn")
        self.next_btn.focus_set()

    def _build_failed(self, e):
        m = self.maker
        self._build_over()
        self.back_btn.state(["!disabled"])
        self.next_btn.configure(text="Build again")
        if isinstance(e, m.BuildError):
            label = dict(m.STEPS).get(e.step, e.step)
            self.say(self.step_label, f"The build stopped at \u201c{label}\u201d. The details are in the log below. "
                                      "Press Back to change something, or Build again.", "warn")
            self.log_line("")
            self.log_line(f"The '{e.step}' step failed.")
        elif isinstance(e, m.ThemeError):
            self.say(self.step_label, str(e), "warn")
        else:
            self.say(self.step_label, f"Something went wrong: {e}", "warn")
            self.log_line(repr(e))

    # -------------------------------------------------- editing an existing theme
    def _load(self, slug):
        m = self.maker
        t = m.load_theme(slug)
        self.name.set(t.get("name", ""))
        self.desc.insert("1.0", t.get("description", ""))
        self.seeds = m.clean_seeds(t.get("seeds") or {})
        self.tags = t.get("tags")
        b = t.get("backdrop") or {}
        src = os.path.join(m.THEMES, slug, *str(b.get("file", "")).split("/"))
        if b.get("kind") == "video":
            self.kind.set("video")
            if os.path.isfile(src):
                self.video_path = src
                self.say(self.video_note, "The theme's own video", "text")
        else:
            effects = [str(e).partition(":")[0] for e in b.get("effects") or []]
            self.kind.set("motion" if effects else "picture")
            for e in effects:
                if e in self.effects:
                    self.effects[e].set(True)
            try:
                self.strength.set(max(0.1, min(1.0, float(b.get("strength", 0.5)))))
                self.seconds.set(max(4, min(60, int(float(b.get("seconds", 20))))))
            except (TypeError, ValueError):
                pass
            if os.path.isfile(src):
                self.set_picture(src)
                self.say(self.picture_note, "The theme's own picture", "text")

    # -------------------------------------------------- closing
    def cancel_clicked(self):
        """Cancel closes the window; while a build runs it is the Stop button and only stops the build."""
        if self.building:
            self._stop_build(close=False)
        else:
            self.close()

    def _stop_build(self, close):
        self.cancel_build.set()
        self._close_when_stopped = self._close_when_stopped or close
        self.cancel_btn.state(["disabled"])
        self.say(self.step_label, "Stopping the build…", "text")

    def close(self):
        if self.closed:
            return
        if self.building:                        # the X or Escape during a build: stop it, then close
            if self.cancel_build.is_set():
                self._close_when_stopped = True
            elif self.confirm("Theme Mania", "The theme is still being built.\n\nStop the build and close?",
                              parent=self.win):
                self._stop_build(close=True)
            return
        typed = bool(self.name.get().strip() and not self.built and self.page > 0)
        if typed and not self._close_when_stopped and not self.confirm(
                "Theme Mania", "Close the theme creator?\n\nWhat you have chosen so far will not be kept.", parent=self.win):
            return
        self.stop_play()
        leftover = self.created_slug or (self.editing if self.fresh else None)
        if leftover and not self.built:          # a new theme that was never finished: leave nothing half-made behind
            try:
                self.maker.delete_theme(leftover)
            except Exception:  # noqa: BLE001
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)
        super().close()
        if self.built:                           # Retro Mania and System Mania can wear the new theme too
            suite.refresh_in_background(self.maker.LIB)
        if self.built and self.on_built:         # now the main window may repaint itself in the new theme's colours
            self.on_built(self.built_slug)


# ====================================================================== the main window's side
class MainHooks:
    """The theme creator's buttons in the main window (theme_mania.App) and what they do."""

    def __init__(self, app, built_themes):
        import theme_maker
        self.app, self.maker, self.built_themes = app, theme_maker, built_themes
        from tkinter import filedialog, messagebox
        self.dialogs, self.box = filedialog, messagebox
        self.wizard = None
        left = app.left
        self.bar = tk.Frame(left)
        self.bar.pack(anchor="w", fill="x", pady=(10, 0), before=app.credits)
        row1 = tk.Frame(self.bar)
        row1.pack(anchor="w")
        self.create_btn = ttk.Button(row1, text="Create a theme…", command=self.create)
        self.create_btn.pack(side="left")
        self.import_btn = ttk.Button(row1, text="Import…", command=self.import_)
        self.import_btn.pack(side="left", padx=(8, 0))
        self.mine = tk.Frame(self.bar)
        self.mine_label = tk.Label(self.mine, text="This is one of your own themes:", font=(ui_kit.FONT, 9), anchor="w")
        self.mine_label.pack(anchor="w", pady=(8, 3))
        row2 = tk.Frame(self.mine)
        row2.pack(anchor="w")
        self.edit_btn = ttk.Button(row2, text="Edit…", command=self.edit)
        self.edit_btn.pack(side="left")
        self.export_btn = ttk.Button(row2, text="Export…", command=self.export)
        self.export_btn.pack(side="left", padx=(8, 0))
        self.delete_btn = ttk.Button(row2, text="Delete", command=self.delete)
        self.delete_btn.pack(side="left", padx=(8, 0))
        self.settings_btn = ttk.Button(app.top, text="Settings…", command=self.settings)
        self.settings_btn.place(relx=1.0, rely=0.0, anchor="ne")
        app.theme_box.configure(values=self.names())

    # -------------------------------------------------- the theme list
    def is_mine(self, theme):
        return self.maker.is_user_theme(theme.get("slug"))

    def names(self):
        """the names for the theme list: the user's own themes are marked"""
        return [t["name"] + ("  (mine)" if self.is_mine(t) else "") for t in self.app.themes]

    def theme_changed(self):
        """Called at the end of App.paint: keep the extra styles in step, and show Edit, Export and Delete for a
        theme the user made."""
        app = self.app
        ui_kit.restyle(app.style, app.colours)
        if self.is_mine(app.theme):
            if not self.mine.winfo_manager():
                self.mine.pack(anchor="w")
            self.mine_label.configure(fg=app.colours["dim"])
        elif self.mine.winfo_manager():
            self.mine.pack_forget()

    def reload(self, select=None):
        """Reads the built themes again and selects one by slug (or the first)."""
        app = self.app
        themes = self.built_themes()
        if not themes:
            return
        app.themes = themes
        app.theme_box.configure(values=self.names())
        i = next((n for n, t in enumerate(themes) if t["slug"] == select), 0)
        app.select_theme(i)

    def _free(self):
        if self.app.busy:
            self.box.showinfo("Theme Mania", "Wait until the theme has finished being applied.", parent=self.app.root)
            return False
        return True

    # -------------------------------------------------- the buttons
    def settings(self):
        import ai_settings_ui
        return ai_settings_ui.AiSettingsWindow(self.app.root, self.app.colours).show()

    def create(self):
        if self._free():
            self.wizard = CreatorWizard(self.app.root, self.app.colours, on_built=self.reload).show()
            return self.wizard

    def edit(self, start_page=0, fresh=False, slug=None):
        slug = slug or self.app.theme["slug"]
        if not self._free() or not self.maker.is_user_theme(slug):
            return None
        try:
            self.wizard = CreatorWizard(self.app.root, self.app.colours, edit=slug, on_built=self.reload,
                                        fresh=fresh, start_page=start_page).show()
        except self.maker.ThemeError as e:
            self.box.showwarning("Theme Mania", str(e), parent=self.app.root)
            return None
        return self.wizard

    def delete(self):
        t = self.app.theme
        if not self._free() or not self.is_mine(t):
            return
        if not self.box.askyesno("Delete this theme?",
                                 f"Delete {t['name']}?\n\nThe theme and everything built for it are removed from Theme "
                                 "Mania, and this cannot be undone here (Export… first to keep a copy).\n\n"
                                 "Deleting does not undo what is already applied to this PC. If this theme is in use, "
                                 "apply another theme afterwards.", icon="warning", default="no", parent=self.app.root):
            return
        try:
            self.maker.delete_theme(t["slug"])
        except (self.maker.ThemeError, OSError) as e:
            self.box.showwarning("Theme Mania", f"{t['name']} could not be deleted completely:\n\n{e}", parent=self.app.root)
        suite.refresh_in_background(self.maker.LIB)
        self.reload()

    def export(self):
        t = self.app.theme
        if not self.is_mine(t):
            return
        kind = self.maker.EXPORT_TYPE
        out = self.dialogs.asksaveasfilename(parent=self.app.root, title="Export this theme", defaultextension=kind,
                                             initialfile=t["name"] + kind,
                                             filetypes=[("Theme Mania theme", "*" + kind)])
        if not out:
            return
        try:
            self.maker.export_theme(t["slug"], out)
        except (self.maker.ThemeError, OSError) as e:
            self.box.showwarning("Theme Mania", f"{t['name']} could not be exported:\n\n{e}", parent=self.app.root)
            return
        self.box.showinfo("Theme Mania", f"{t['name']} was saved as:\n\n{out}\n\nThe file holds the theme's colours and "
                                         "its picture or video. Import… on another PC with Theme Mania brings it in.",
                          parent=self.app.root)

    def import_(self):
        if not self._free():
            return None
        kind = self.maker.EXPORT_TYPE
        file = self.dialogs.askopenfilename(parent=self.app.root, title="Import a theme",
                                            filetypes=[("Theme Mania theme", "*" + kind), ("All files", "*.*")])
        return self.import_file(file) if file else None

    def import_file(self, file):
        m = self.maker
        try:
            slug = m.import_theme(file)
        except m.ThemeError as e:
            if "already have a theme" not in str(e):
                self.box.showwarning("Theme Mania", str(e), parent=self.app.root)
                return None
            if not self.box.askyesno("Theme Mania", f"{e}\n\nReplace your theme with the one in the file?",
                                     default="no", parent=self.app.root):
                return None
            try:
                slug = m.import_theme(file, replace=True)
            except m.ThemeError as e2:
                self.box.showwarning("Theme Mania", str(e2), parent=self.app.root)
                return None
            return self.edit(start_page=3, slug=slug)        # it replaced one of the user's: keep it whatever happens
        return self.edit(start_page=3, fresh=True, slug=slug)


def attach(app, built_themes):
    """Adds the theme creator to the main window. Returns the MainHooks (kept as app.creator)."""
    return MainHooks(app, built_themes)
