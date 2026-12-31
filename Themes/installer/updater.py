"""Start-up splash and update check for Theme Mania.

The splash shows the version and asks Velopack (the tool that installed the program) whether the GitHub repository
named in release.json has a newer release. If it has, Velopack downloads it (only what changed since this version,
when the release offers that), this app closes, Velopack puts the new version in place and opens it again.

No internet, GitHub down, or anything unexpected: the splash says so briefly and the app opens as normal. A copy
that Velopack did not install (run as a script, or the self-test's copy) has nothing to check.

"Skip this update" opens the app straight away; a download that finishes later is put in place by Velopack the
next time the app starts.

Testing without publishing: set THEME_MANIA_UPDATE_URL to a folder or URL that holds a Velopack release feed
(releases.win.json and the packages), as `vpk pack` writes it.

Before 2.1.1 the app updated itself with an Inno Setup program cut into parts (setup.json in each release). Release
2.1.1 still carries one, a bridge that those older copies download and run: it removes the old program, leaves the
library where it is and starts Velopack's Setup (see make_package.py).
"""
import json
import os
import queue
import shutil
import tempfile
import threading
import time

import tkinter as tk
from tkinter import ttk

import assets

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://api.github.com/repos/{repo}/releases/latest"
TEST_URL = os.environ.get("THEME_MANIA_UPDATE_URL", "")
UA = "ThemeMania-updater"
DL_DIR = os.path.join(tempfile.gettempdir(), "ThemeManiaUpdate")


def load_release(exe_dir):
    """release.json sits next to the exe (packaged) or next to this file (run as a script)"""
    for p in (os.path.join(exe_dir, "release.json"), os.path.join(HERE, "release.json")):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    return {"version": "0.0.0", "repo": "", "asset": "ThemeMania-Setup.exe"}


def vtuple(tag):
    """'v1.2.0' -> (1, 2, 0); anything odd in a part counts as 0"""
    parts = []
    for p in tag.strip().lstrip("vV").split("."):
        digits = ""
        for ch in p:
            if not ch.isdigit():
                break
            digits += ch
        parts.append(int(digits) if digits else 0)
    return tuple((parts + [0, 0, 0])[:3])


# ------------------------------------------------------------------ the check, on a worker thread
def check_and_download(rel, post, cancelled, go_ahead):
    """posts ('idle',) | ('current',) | ('error', text) | ('found', version) | ('percent', n) | ('ready', version)
    | ('applying',). After 'ready' it waits for go_ahead (set by the splash) and hands the update to Velopack, which
    waits for this app to close. Everything Velopack does stays on this one thread."""
    try:
        import velopack
        source = TEST_URL or velopack.GithubSource("https://github.com/" + rel["repo"], None, False)
        manager = velopack.UpdateManager(source)
    except Exception:  # noqa: BLE001
        post(("idle",))                                # not a copy Velopack installed
        return
    try:
        info = manager.check_for_updates()
    except Exception:  # noqa: BLE001
        post(("error", "Couldn't reach the update server."))
        return
    if info is None:
        post(("current",))
        return
    version = str(info.TargetFullRelease.Version)
    post(("found", version))
    try:
        manager.download_updates(info, lambda percent: post(("percent", percent)))
    except Exception:  # noqa: BLE001
        post(("error", "The download stopped or didn't match, so it wasn't installed."))
        return
    if cancelled.is_set():
        return                                         # skipped: Velopack applies it at the next start
    post(("ready", version))
    while not go_ahead.wait(0.2):
        if cancelled.is_set():
            return
    try:
        manager.wait_exit_then_apply_updates(info, False, True, None)
    except Exception:  # noqa: BLE001
        post(("error", "Couldn't start the update."))
        return
    post(("applying",))


# ------------------------------------------------------------------ the splash window
ROW_H = 120          # height of one row of pictures; the splash is three rows tall
DRIFT = 28           # pixels a second


def build_rows(lib, out_dir):
    """stitch small snapshots of every theme's backdrop into three strips (splash_row1..3.jpg) for the splash
    background: one picture per theme in each row, a different moment of the backdrop and a different order per row"""
    from PIL import Image
    themes = []
    for slug in sorted(os.listdir(os.path.join(lib, "build"))):
        d = os.path.join(lib, "build", slug, "backdrop")
        stills = sorted(f for f in os.listdir(d) if f.startswith("still_") and f.endswith(".png")) if os.path.isdir(d) else []
        if stills:
            themes.append([os.path.join(d, f) for f in stills])
    if not themes:
        return []
    os.makedirs(out_dir, exist_ok=True)
    tw, n, out = round(ROW_H * 16 / 9), len(themes), []
    for r in range(3):
        strip = Image.new("RGB", (tw * n, ROW_H))
        for k in range(n):
            stills = themes[(k * (2 if r == 1 and n % 2 else 1) + r * (n // 3)) % n]     # each row starts elsewhere
            im = Image.open(stills[min(r, len(stills) - 1) if r < 2 else -1]).convert("RGB")
            strip.paste(im.resize((tw, ROW_H), Image.LANCZOS), (k * tw, 0))
        p = os.path.join(out_dir, f"splash_row{r + 1}.jpg")
        strip.save(p, quality=88)
        out.append(p)
    return out


class _CanvasText:
    """a line of text drawn on the splash canvas (so the pictures show behind it) that takes the few Label calls used"""
    def __init__(self, canvas, x, y, **kw):
        self.c, self.item = canvas, canvas.create_text(x, y, **kw)

    def config(self, text=None, fg=None):
        if text is not None:
            self.c.itemconfigure(self.item, text=text)
        if fg is not None:
            self.c.itemconfigure(self.item, fill=fg)

    def cget(self, key):
        return self.c.itemcget(self.item, key)

    def pack(self, **kw):
        self.c.itemconfigure(self.item, state="normal")

    def pack_forget(self):
        self.c.itemconfigure(self.item, state="hidden")


class Splash:
    BG, FG, DIM, ACCENT = "#0f1c26", "#eef6fb", "#8fa9ba", "#3fb6e0"

    def __init__(self, root, exe_dir, check, logo=None, rows=None, wordmark=None):
        self.root, self.exe_dir = root, exe_dir
        self.rel = load_release(exe_dir)
        self.go = True                                # False once an update is being installed
        self.q = queue.Queue()
        self.cancelled = threading.Event()
        self.go_ahead = threading.Event()             # set when the downloaded update may be put in place
        self.started = time.monotonic()

        w = self.win = tk.Toplevel(root, bg=self.BG, highlightthickness=1, highlightbackground="#29424f")
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        W, H = self.W, self.H = 640, 3 * ROW_H
        w.geometry(f"{W}x{H}+{(w.winfo_screenwidth() - W) // 2}+{(w.winfo_screenheight() - H) // 2}")
        c = self.canvas = tk.Canvas(w, width=W, height=H, bg=self.BG, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        self.keep = []                                # PhotoImages must stay referenced
        self.strips = []                              # (two canvas items, strip width, direction) per row
        try:
            from PIL import Image, ImageDraw, ImageTk
            # background: three rows of small theme-backdrop pictures; rows 1 and 3 drift left, row 2 drifts right
            for i, path in enumerate(rows or []):
                im = Image.open(path).convert("RGB")
                ph = ImageTk.PhotoImage(im)
                self.keep.append(ph)
                items = [c.create_image(k * im.width, i * ROW_H, image=ph, anchor="nw") for k in range(1 + -(-W // im.width))]
                self.strips.append((items, im.width, 1 if i % 2 else -1))
            # a dark see-through panel so the words stay readable over the pictures
            PW, PH = 330, H - 40
            panel = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
            ImageDraw.Draw(panel).rounded_rectangle((0, 0, PW - 1, PH - 1), 18, fill=(10, 18, 26, 215), outline=(60, 90, 108, 255))
            ph = ImageTk.PhotoImage(panel)
            self.keep.append(ph)
            c.create_image(W // 2, H // 2, image=ph)
            if logo and os.path.exists(logo):
                ph = ImageTk.PhotoImage(Image.open(logo).convert("RGBA").resize((96, 96), Image.LANCZOS))
                self.keep.append(ph)
                c.create_image(W // 2, 86, image=ph)
        except Exception:  # noqa: BLE001
            pass                                      # no pictures: the plain dark window still works
        try:                                          # the green-to-red wordmark; plain text if it can't be loaded
            from PIL import Image, ImageTk
            im = Image.open(wordmark).convert("RGBA")
            im = im.resize((250, round(im.height * 250 / im.width)), Image.LANCZOS)
            ph = ImageTk.PhotoImage(im)
            self.keep.append(ph)
            c.create_image(W // 2, 162, image=ph)
        except Exception:  # noqa: BLE001
            c.create_text(W // 2, 162, text="Theme Mania", font=("Segoe UI Semibold", 18), fill=self.FG)
        c.create_text(W // 2, 190, text=f"Version {self.rel['version']}", font=("Segoe UI", 10), fill=self.DIM)
        self.status = _CanvasText(c, W // 2, 228, text="Checking for updates\u2026" if check else "Starting\u2026",
                                  font=("Segoe UI", 10), fill=self.FG, width=300, justify="center")
        st = ttk.Style(w)
        st.theme_use("clam")
        st.configure("Splash.Horizontal.TProgressbar", troughcolor="#1d3341", background=self.ACCENT,
                     bordercolor=self.BG, lightcolor=self.ACCENT, darkcolor=self.ACCENT)
        self.bar = ttk.Progressbar(w, style="Splash.Horizontal.TProgressbar", length=280, mode="indeterminate")
        c.create_window(W // 2, 262, window=self.bar)
        self.bar.start(12)
        self.skip = _CanvasText(c, W // 2, 292, text="Skip this update", font=("Segoe UI", 9, "underline"),
                                fill=self.DIM, state="hidden")
        c.tag_bind(self.skip.item, "<Button-1>", lambda e: self.finish(skip=True))
        c.tag_bind(self.skip.item, "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind(self.skip.item, "<Leave>", lambda e: c.config(cursor=""))
        if self.strips:
            self.drift()

        if check and self.rel.get("repo"):
            threading.Thread(target=check_and_download, args=(self.rel, self.q.put, self.cancelled, self.go_ahead),
                             daemon=True).start()
        else:
            self.q.put(("idle",))
        root.after(100, self.pump)

    def drift(self):
        """slide the picture rows: each strip is drawn end to end and wraps, so the movement never jumps"""
        try:
            t = time.monotonic() - self.started
            for items, sw, d in self.strips:
                off = (t * DRIFT) % sw
                x0 = -off if d < 0 else off - sw
                for k, it in enumerate(items):
                    self.canvas.coords(it, round(x0) + k * sw, self.canvas.coords(it)[1])
            self.root.after(30, self.drift)
        except tk.TclError:
            pass                                      # the splash has closed

    def later(self, ms, fn):
        """keep the splash up long enough to read: at least 1.2 s from opening, plus `ms`"""
        wait = max(0, int(1200 - (time.monotonic() - self.started) * 1000)) + ms
        self.root.after(wait, fn)

    def pump(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "idle":
                    self.later(0, self.finish)
                    return
                if kind == "current":
                    self.status.config(text="You have the latest version.")
                    self.later(500, self.finish)
                    return
                if kind == "error":
                    self.status.config(text=msg[1] + " Opening anyway\u2026", fg=self.DIM)
                    self.later(1600, self.finish)
                    return
                if kind == "found":
                    self.status.config(text=f"Downloading version {msg[1]}\u2026")
                    self.bar.stop()
                    self.bar.config(mode="determinate", value=0, maximum=100)
                    self.skip.pack(pady=(10, 0))
                elif kind == "percent":
                    self.bar.config(value=msg[1])
                    self.status.config(text=self.status.cget("text").split("\u2026")[0] + f"\u2026  {int(msg[1])}%")
                elif kind == "ready":
                    self.install(msg[1])
                elif kind == "applying":               # Velopack is waiting for this app to close
                    self.go = False
                    self.root.after(600, self.finish)
                    return
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def install(self, version):
        self.skip.pack_forget()
        self.bar.config(value=100)
        self.status.config(text=f"Installing version {version}\u2026\nTheme Mania will reopen when it's done.")
        self.win.update()
        self.go_ahead.set()                           # the worker hands the update to Velopack, then posts 'applying'

    def finish(self, skip=False):
        if skip:
            self.cancelled.set()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.root.quit()


def startup(root, exe_dir, check, logo=None, rows=None, wordmark=None):
    """show the splash on a withdrawn root; returns False when an update is being installed (so: close the app)"""
    root.withdraw()
    sp = Splash(root, exe_dir, check, logo, rows, wordmark)
    root.mainloop()
    return sp.go


def clean_old_downloads():
    """a Setup that an earlier version downloaded to update itself is no longer needed"""
    shutil.rmtree(DL_DIR, ignore_errors=True)
    shutil.rmtree(os.path.join(tempfile.gettempdir(), "ThemeInstallerUpdate"), ignore_errors=True)    # its name before 1.2
