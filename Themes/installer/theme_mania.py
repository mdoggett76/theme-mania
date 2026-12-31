"""Theme Mania: pick a theme, see which apps on this PC can take it, tick the ones you want, Apply.

The window drives Setup-Theme.ps1 (the same script used by hand), so behaviour can't drift between them:
  Setup-Theme.ps1 -Theme <t> -Check            what is installed / ready, as JSON (Refresh)
  Setup-Theme.ps1 -Theme <t> -Only <parts>     the work (Apply), its output streamed into the log

Preview…, Schedule… and the notification-area icon are added by app_features.py; "--tray" (the Startup shortcut)
starts the app there with no window.

Run as a script (python installer/theme_mania.py) or as the packaged ThemeMania.exe. The exe also acts as the
engine's Python ("--run-script file args", "-c code"), so the PC needs no Python of its own.
"""
import ctypes
import json
import os
import queue
import runpy
import subprocess
import sys
import threading
import webbrowser

FROZEN = getattr(sys, "frozen", False)
EXE_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))

# Velopack installs and updates the packaged program. It starts the exe with its own switches after an install, an
# update and before an uninstall: this call answers those and leaves, and does nothing on an ordinary start. It has
# to come before anything else. Uninstalling also removes the library and the Startup shortcut.
if FROZEN:
    try:
        import velopack

        def _before_uninstall(*_):
            try:
                import autostart
                os.remove(autostart.shortcut_path())
            except Exception:  # noqa: BLE001
                pass
            import paths
            paths.remove_library()

        velopack.App().on_before_uninstall_fast_callback(_before_uninstall).run()
    except Exception:  # noqa: BLE001
        pass                                         # a copy that Velopack did not install (the self-test's)


# ------------------------------------------------------------------ engine runner (no Python on the PC)
def run_script_mode(argv):
    """ThemeMania.exe --run-script <script.py> [args...]   or   ThemeMania.exe -c <code> [args]"""
    if argv[0] == "--run-script":
        script = argv[1]
        sys.argv = [script] + argv[2:]
        sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
        runpy.run_path(script, run_name="__main__")
    elif argv[0] == "-c":
        sys.argv = ["-c"] + argv[2:]
        exec(compile(argv[1], "<installer -c>", "exec"), {"__name__": "__main__"})  # noqa: S102


for i, a in enumerate(sys.argv[1:3]):
    if a in ("--run-script", "-c"):
        args = sys.argv[1:]
        if args[0] == "--run-script" and len(args) > 1 and args[1] == "-c":   # Py -c "..." via the setup's Py helper
            args = args[1:]
        try:
            run_script_mode(args)
        except SystemExit as e:
            sys.exit(e.code)
        sys.exit(0)

import tkinter as tk                                                           # noqa: E402
from tkinter import ttk                                                        # noqa: E402

from PIL import Image, ImageTk                                                 # noqa: E402


def version_label():
    """this copy's version as shown in the window: "V2.1.1", or "V2.1" when the last number is 0"""
    try:
        import updater
        v = list(updater.vtuple(updater.load_release(EXE_DIR)["version"]))
    except Exception:  # noqa: BLE001
        return ""
    if v[2] == 0:
        v = v[:2]
    return "V" + ".".join(str(n) for n in v)


def fill_library(lib, version):
    """the installed program after an install or update: copy the library files it ships over the library
    (paths.sync_library), with a small window saying so, since a first fill takes a few seconds"""
    import paths
    win = bar = None
    try:
        import tkinter as tk
        from tkinter import ttk
        win = tk.Tk()
        win.overrideredirect(True)
        win.configure(bg="#0f1c26", highlightthickness=1, highlightbackground="#29424f")
        w, h = 360, 96
        win.geometry(f"{w}x{h}+{(win.winfo_screenwidth() - w) // 2}+{(win.winfo_screenheight() - h) // 2}")
        tk.Label(win, text="Theme Mania", font=("Segoe UI Semibold", 13), bg="#0f1c26", fg="#eef6fb").pack(pady=(14, 0))
        tk.Label(win, text="Getting the themes ready\u2026", font=("Segoe UI", 10), bg="#0f1c26", fg="#8fa9ba").pack()
        bar = ttk.Progressbar(win, length=300, mode="determinate", maximum=100)
        bar.pack(pady=(8, 0))
        win.update()
    except Exception:  # noqa: BLE001
        win = None

    def progress(done, total):
        if win:
            try:
                bar.configure(value=100 * done / max(total, 1))
                win.update()
            except Exception:  # noqa: BLE001
                pass
    try:
        failed = paths.sync_library(EXE_DIR, lib, version, progress)
        if failed:
            print(f"library: {len(failed)} file(s) were in use and are tried again next time: {failed[:5]}", flush=True)
    finally:
        if win:
            try:
                win.destroy()
            except Exception:  # noqa: BLE001
                pass


def refresh_startup_shortcut():
    """the Startup shortcut names the exe: point it at this one if it names another (the program moved when the
    Setup changed to Velopack)"""
    try:
        import autostart
        if autostart.is_enabled():
            was = autostart.read_shortcut(autostart.shortcut_path())["target"]
            if os.path.normcase(os.path.abspath(was)) != os.path.normcase(os.path.abspath(sys.executable)):
                autostart.set_start_with_windows(True)
    except Exception:  # noqa: BLE001
        pass


def find_library():
    """the folder holding Setup-Theme.ps1, build\\ and themes\\: the library of the installed program (see paths.py),
    else next to the exe, or this repo when run as a script"""
    import paths
    if paths.installed():
        lib = paths.library_dir()
        try:
            import updater
            version = updater.load_release(EXE_DIR)["version"]
            if paths.needs_sync(lib, version):
                fill_library(lib, version)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()
        if os.path.exists(os.path.join(lib, "Setup-Theme.ps1")):
            return lib
    for base in (EXE_DIR, os.path.dirname(EXE_DIR), os.path.join(EXE_DIR, "library")):
        if os.path.exists(os.path.join(base, "Setup-Theme.ps1")):
            return base
    sys.exit("Setup-Theme.ps1 not found next to the installer")


LIB = find_library()
if os.environ.get("THEME_MANIA_TEST_EXIT") == "library":     # packaging tests: fill the library, say where it is, leave
    print(f"library: {LIB}", flush=True)
    sys.exit(0)
# the packaged installer has no backdrop videos or sounds: theme_files.json says which
# published files each item (DeskScapes, Sounds) downloads when applied (see assets.py)
_tf = os.path.join(LIB, "theme_files.json")
THEME_FILES = json.load(open(_tf, encoding="utf-8")) if os.path.exists(_tf) else {}
ESSENTIAL = {"DeskScapes", "Sounds", "Screensaver"}     # can't be applied without their download
# the order the list shows the items in: how Windows looks first, then the programs (Setup-Theme.ps1 -Check gives
# the rows and their labels; an item not named here follows these, in the script's order)
PART_ORDER = ("WindowBlinds", "Accent", "DeskScapes", "LockScreen", "Screensaver", "CursorFX", "Icons", "Fences", "Sounds",
              "Terminal", "Edge", "Chrome", "Firefox", "Opus", "VSCode", "NotepadPP", "Steam", "RetroMania", "SystemMania")
PS = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(LIB, "Setup-Theme.ps1")]
NO_WINDOW = 0x08000000


def art_file(name):
    """a file from the app's art folder (the Mania-series logo and icon): beside the library, or beside this script"""
    for base in (LIB, EXE_DIR, os.path.dirname(os.path.abspath(__file__))):
        p = os.path.join(base, "art", name)
        if os.path.exists(p):
            return p
    return None


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def relaunch_as_admin():
    """folder and drive icons need administrator rights; the setup then runs inside this window's process"""
    params = " ".join(f'"{a}"' for a in (sys.argv[1:] if FROZEN else [os.path.abspath(__file__)] + sys.argv[1:]))
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)


def theme_dir(theme):
    return os.path.join(LIB, "build", theme["slug"])


def files_to_download(theme, part):
    """the theme files this item still has to download (empty when they're here, or when run from the library)"""
    import assets
    return [i for i in THEME_FILES.get(theme["slug"], {}).get(part, []) if not assets.item_present(theme_dir(theme), i)]


def downloads_for(theme, parts):
    """[(file, [the items that need it])] still to download for these items. Two items may use one file (the
    animated backdrop and the screensaver play the same video): it is listed, and downloaded, once."""
    out = {}
    for part in parts:
        for item in files_to_download(theme, part):
            out.setdefault(item["dest"], (item, []))[1].append(part)
    return list(out.values())


def app_logo():
    """the splash logo when run as a script: Aqua's coral emblem tile, the same picture as the exe's icon"""
    for slug in ("aqua", "reactor"):
        p = os.path.join(LIB, "build", slug, "artwork", "200", "start", "logo_128.png")
        if os.path.exists(p):
            return p
    return None


def built_themes():
    out = []
    bdir = os.path.join(LIB, "build")
    for slug in sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []:
        f = os.path.join(bdir, slug, "theme.json")
        if os.path.exists(f):
            t = json.load(open(f, encoding="utf-8"))
            if os.path.exists(os.path.join(bdir, slug, f"{t['name']}.wba")) or os.environ.get("THEME_MANIA_ALL") == "1":
                out.append(t)
    return out


def hexc(c):
    return "#%02x%02x%02x" % tuple(c[:3])


def theme_env():
    env = dict(os.environ)
    if FROZEN:
        env["THEME_PYTHON"] = sys.executable
    return env


# ------------------------------------------------------------------ the window
class App:
    def __init__(self, root):
        self.root = root
        self.themes = built_themes()
        if not self.themes:
            raise SystemExit("No built themes found in " + os.path.join(LIB, "build"))
        self.q = queue.Queue()
        self.vars = {}
        self.busy = False
        root.title("Theme Mania")
        root.geometry("1000x900")                   # taller, so the PowerShell log has room (15 Dec 2026)
        root.minsize(900, 680)
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.build_ui()
        self.select_theme(0)
        root.after(100, self.pump)

    # -------------------------------------------------- layout
    def build_ui(self):
        r = self.root
        self.top = tk.Frame(r)
        self.top.pack(fill="x", padx=18, pady=(16, 8))
        self.title = tk.Label(self.top, text="Theme Mania", font=("Segoe UI Semibold", 20))
        logo = art_file("logo.png")                 # the Mania-series wordmark (27 Dec 2026); the text is the fallback
        if logo:
            try:
                im = Image.open(logo).convert("RGBA")
                h = 40
                im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS)
                self.logo_photo = ImageTk.PhotoImage(im)
                self.title.configure(image=self.logo_photo, text="", bd=0)
            except Exception:  # noqa: BLE001
                pass
        self.title.pack(anchor="w", pady=(0, 4))
        self.subtitle = tk.Label(self.top, text="Choose a theme, tick the apps to theme, then Apply.", font=("Segoe UI", 10))
        self.subtitle.pack(anchor="w")

        mid = tk.Frame(r)
        mid.pack(fill="x", padx=18)
        self.mid = mid
        left = tk.Frame(mid)
        left.pack(side="left", anchor="n")
        self.left = left
        tk.Label(left, text="Theme", font=("Segoe UI Semibold", 10)).pack(anchor="w")
        self.theme_box = ttk.Combobox(left, state="readonly", width=28, values=[t["name"] for t in self.themes])
        self.theme_box.pack(anchor="w", pady=(2, 10))
        self.theme_box.bind("<<ComboboxSelected>>", lambda e: self.select_theme(self.theme_box.current()))
        self.preview = tk.Label(left)
        self.preview.pack(anchor="w")
        self.credits = tk.Frame(left)                       # filled for themes that use others' work (CC BY credits)
        self.credits.pack(anchor="w", fill="x", pady=(10, 0))

        right = tk.Frame(mid)
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        self.right = right
        hdr = tk.Frame(right)
        hdr.pack(fill="x")
        self.hdr = hdr
        tk.Label(hdr, text="Apps on this PC", font=("Segoe UI Semibold", 10)).pack(side="left")
        self.refresh_btn = ttk.Button(hdr, text="Refresh", command=self.refresh)
        self.refresh_btn.pack(side="right")
        import ui_kit                               # the list scrolls when the window is too short for all the items
        self.rows_scroll = ui_kit.ScrollFrame(right, r.cget("bg"))
        self.rows_scroll.pack(fill="x", pady=(6, 0))
        self.rows_frame = self.rows_scroll.body
        r.bind("<Configure>", lambda e: e.widget is r and r.after_idle(self.fit_rows), add="+")

        bottom = tk.Frame(r)
        bottom.pack(fill="both", expand=True, padx=18, pady=(10, 16))
        self.bottom = bottom
        bar = tk.Frame(bottom)
        bar.pack(fill="x")
        self.bar = bar
        self.status = tk.Label(bar, text="", font=("Segoe UI", 10))
        self.status.pack(side="left")
        self.apply_btn = ttk.Button(bar, text="Apply", command=self.apply)
        self.apply_btn.pack(side="right")
        # the version, small and dim in the bottom right corner (as Retro Mania and System Mania show theirs)
        # it sits in the window's bottom margin, so it takes no room from the log
        self.version = tk.Label(r, text=version_label(), font=("Segoe UI", 8))
        self.version.place(relx=1.0, rely=1.0, anchor="se", x=-18, y=-1)
        self.log = tk.Text(bottom, height=20, font=("Cascadia Mono", 9), wrap="word", relief="flat", borderwidth=8)
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        # the theme creator (creator_ui.py): Create a theme…, Import…, Settings…, and Edit, Export and Delete for
        # the user's own themes, which the theme list marks "(mine)"
        self.creator = None
        try:
            import creator_ui
            self.creator = creator_ui.attach(self, built_themes)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()                    # the rest of the app works without it
        # Preview…, Schedule… and the notification-area icon (app_features.py)
        self.features = None
        try:
            import app_features
            self.features = app_features.attach(self, sys.modules[__name__])
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()

    def paint(self, t):
        ui = t["ui"]
        bg, panel, raised, line = hexc(ui["bg"]), hexc(ui["panel"]), hexc(ui["raised"]), hexc(ui["line"])
        acc, acch, text, dim = hexc(ui["accent"]), hexc(ui["accentHi"]), hexc(ui["text"]), hexc(ui["dim"])
        self.colours = dict(bg=bg, panel=panel, raised=raised, line=line, accent=acc, accentHi=acch, text=text, dim=dim,
                            warn=hexc(ui["warn"]), alert=hexc(ui["alert"]))
        for w in (self.root, self.top, self.mid, self.left, self.right, self.hdr, self.rows_frame, self.bottom, self.bar,
                  self.credits):
            w.configure(bg=bg)
        for w in self.root.winfo_children():
            self._recolour(w, bg, text)
        self.title.configure(fg=acch)
        self.subtitle.configure(fg=dim)
        self.version.configure(fg=dim)
        self.log.configure(bg=panel, fg=text, insertbackground=text)
        self.rows_scroll.canvas.configure(bg=bg)
        st = self.style
        st.configure("TButton", background=raised, foreground=text, bordercolor=line, focuscolor=acc, padding=(14, 6))
        st.map("TButton", background=[("active", acc), ("disabled", panel)], foreground=[("active", bg), ("disabled", dim)])
        st.configure("TCombobox", fieldbackground=panel, background=raised, foreground=text, arrowcolor=acch)
        st.map("TCombobox", fieldbackground=[("readonly", panel)], foreground=[("readonly", text)])
        st.configure("TCheckbutton", background=bg, foreground=text, indicatorbackground=panel, indicatorforeground=acch)
        st.map("TCheckbutton", background=[("active", bg)], foreground=[("disabled", dim)],
               indicatorbackground=[("disabled", bg), ("selected", acc)])
        if self.creator:
            self.creator.theme_changed()
        if self.features:
            self.features.theme_changed()

    def _recolour(self, w, bg, fg):
        if isinstance(w, (tk.Frame, tk.Label)):
            w.configure(bg=bg)
            if isinstance(w, tk.Label) and w not in (self.title, self.subtitle):
                w.configure(fg=fg)
        for c in w.winfo_children():
            self._recolour(c, bg, fg)

    # -------------------------------------------------- theme + checks
    def select_theme(self, i):
        self.theme = self.themes[i]
        self.theme_box.current(i)
        self.paint(self.theme)
        still = os.path.join(self.theme["build"] if os.path.isdir(self.theme["build"]) else
                             os.path.join(LIB, "build", self.theme["slug"]), "backdrop")
        img = None
        bdir = os.path.join(LIB, "build", self.theme["slug"], "backdrop")
        stills = sorted(f for f in os.listdir(bdir) if f.startswith("still_")) if os.path.isdir(bdir) else []
        for f in ["still_0300.png", "still_0225.png", "still_0000.png"] + stills:
            p = os.path.join(bdir, f)
            if os.path.exists(p):
                img = Image.open(p).convert("RGB")
                break
        if img:
            img.thumbnail((300, 170))
            self.photo = ImageTk.PhotoImage(img)
            self.preview.configure(image=self.photo, bd=0)
        else:
            self.photo = None
            self.preview.configure(image="", text="(backdrop preview not built yet)", fg=self.colours["dim"])
        self.show_credits(self.theme.get("credits") or {})
        self.refresh()

    def show_credits(self, cr):
        """CC BY requires the creators to be credited where the theme is offered: list them under the preview."""
        for w in self.credits.winfo_children():
            w.destroy()
        items = cr.get("items") or []
        if not items:
            self.credits.configure(height=1)         # an emptied frame keeps its old height unless told otherwise,
            return                                   # which left a gap as tall as the last theme's credits
        c = self.colours
        tk.Label(self.credits, text="Credits", font=("Segoe UI Semibold", 10), bg=c["bg"], fg=c["text"]).pack(anchor="w")
        tk.Label(self.credits, text=cr.get("note", ""), font=("Segoe UI", 8), bg=c["bg"], fg=c["dim"], wraplength=300,
                 justify="left").pack(anchor="w", pady=(0, 4))
        for it in items:
            lab = tk.Label(self.credits, text=f"{it['what']}: \u201c{it['title']}\u201d by {it['author']}", cursor="hand2",
                           font=("Segoe UI", 8, "underline"), bg=c["bg"], fg=c["accentHi"], wraplength=300, justify="left")
            lab.pack(anchor="w")
            lab.bind("<Button-1>", lambda e, u=it["url"]: webbrowser.open(u))
        if cr.get("licenceUrl"):
            lic = tk.Label(self.credits, text="Licence: CC BY 4.0", cursor="hand2", font=("Segoe UI", 8, "underline"),
                           bg=c["bg"], fg=c["dim"])
            lic.pack(anchor="w", pady=(4, 0))
            lic.bind("<Button-1>", lambda e, u=cr["licenceUrl"]: webbrowser.open(u))

    def refresh(self):
        if self.busy:
            return
        self.status.configure(text="Checking this PC...", fg=self.colours["dim"])
        self.refresh_btn.state(["disabled"])
        slug = self.theme["slug"]

        def work():
            try:
                extra = os.environ.get("THEME_CHECK_ARGS", "").split()          # testing: e.g. -RetroManiaLibrary X:\none
                out = subprocess.run(PS + ["-Theme", slug, "-Check"] + extra, capture_output=True, text=True, env=theme_env(), stdin=subprocess.DEVNULL,
                                     creationflags=NO_WINDOW, timeout=120).stdout
                self.q.put(("rows", json.loads(out[out.index("{"):])))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", f"Couldn't check this PC: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def show_rows(self, data):
        for w in self.rows_frame.winfo_children():
            w.destroy()
        c = self.colours
        old = {k: v.get() for k, v in self.vars.items()}
        self.vars = {}
        place = {name: n for n, name in enumerate(PART_ORDER)}
        rows = sorted(data["parts"], key=lambda p: place.get(p["part"], len(place)))      # (a stable sort)
        self.part_labels = {p["part"]: p["label"] for p in rows}
        for i, p in enumerate(rows):
            row = tk.Frame(self.rows_frame, bg=c["bg"])
            row.pack(fill="x", pady=2)
            v = tk.BooleanVar(value=old.get(p["part"], True) if p["ready"] else False)
            cb = ttk.Checkbutton(row, text=p["label"], variable=v, width=34)
            cb.pack(side="left")
            if not p["ready"]:
                cb.state(["disabled"])
            if p["ready"]:
                state, colour = "Installed", c["accentHi"]
            elif p["installed"]:
                state, colour = "Not ready", c["warn"]
            else:
                state, colour = "Not installed", c["dim"]
            tk.Label(row, text=state, width=13, anchor="w", font=("Segoe UI Semibold", 10), bg=c["bg"], fg=colour).pack(side="left")
            todo = files_to_download(self.theme, p["part"]) if p["ready"] else []
            if todo:
                dl = f"downloads {sum(i['size'] for i in todo) / 1e6:.0f} MB"
                p = dict(p, note=f"{p['note']}; {dl}" if p["note"] else dl[0].upper() + dl[1:])
            own = None                               # app_features.py may put its own note on a row (Windows Terminal:
            if self.features:                        # "The coloured prompt line needs one setting: see how")
                try:
                    own = self.features.row_note(row, p)
                except Exception:  # noqa: BLE001
                    import traceback
                    traceback.print_exc()
            if own is None:
                note = tk.Label(row, text=p["note"], anchor="w", justify="left", font=("Segoe UI", 9), bg=c["bg"],
                                fg=c["warn"] if (p["installed"] and not p["ready"]) else c["dim"])
                note.pack(side="left", fill="x", expand=True)
                if p["note"]:
                    import ui_kit
                    ui_kit.wrap_to_width(note)       # a long note goes onto a second line, not off the edge
            self.vars[p["part"]] = v
        n = sum(1 for p in data["parts"] if p["ready"])
        self.status.configure(text=f"{n} of {len(data['parts'])} items can take {data['name']}.", fg=c["dim"])
        self.refresh_btn.state(["!disabled"])
        self.root.update_idletasks()                 # so the rows' new height is known
        self.fit_rows()

    def fit_rows(self):
        """The list is as tall as its rows, up to the room the window has: beyond that it scrolls."""
        try:
            need = self.rows_frame.winfo_reqheight()
            tall = self.root.winfo_height()
            room = max(150, (tall if tall > 1 else 900) - 350)       # the rest: heading, status line, log, options
            want = max(1, min(need, room))
            if int(self.rows_scroll.canvas.cget("height")) != want:
                self.rows_scroll.canvas.configure(height=want)
        except tk.TclError:
            pass

    def apply_command(self, theme, parts, close_apps=False):
        """The Setup-Theme.ps1 command line for an Apply (the option from app_features.py: -Monitors)."""
        cmd = PS + ["-Theme", theme["slug"], "-NoElevate", "-Only", ",".join(parts)]
        if self.features:
            cmd += self.features.apply_args()
        return cmd + (["-CloseApps"] if close_apps else [])

    # -------------------------------------------------- apply
    def apply(self, theme=None, parts=None, quiet=False):
        """The Apply button. The notification-area icon and the schedule (app_features.py) call it too, with the
        theme and parts to apply and quiet=True: then nobody is asked anything and no dialog is shown at the end.
        Returns True when the work has started."""
        theme = theme or self.theme
        if parts is None:
            parts = [k for k, v in self.vars.items() if v.get()]
        if not parts or self.busy:
            return False
        self.busy = True
        self.applying = dict(theme=theme, parts=list(parts), quiet=quiet)
        self.apply_btn.state(["disabled"])
        self.refresh_btn.state(["disabled"])
        self.log.delete("1.0", "end")
        self.status.configure(text=f"Applying {theme['name']}... (Explorer may restart)", fg=self.colours["accentHi"])
        cmd = self.apply_command(theme, parts)
        try:                                         # stdin must be given: the window has no console to inherit one from
            tasks = subprocess.run(["tasklist", "/nh"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                   creationflags=NO_WINDOW).stdout.lower()
        except OSError:
            tasks = ""
        # a background service of the same name (System Mania's, in the Services session) is not an open app
        tasks = "\n".join(line for line in tasks.splitlines() if " services " not in line)
        open_apps = [name for part, exes, name in (("Steam", ("steam.exe",), "Steam"),
                                                   ("RetroMania", ("retromania.exe",), "Retro Mania"),
                                                   ("SystemMania", ("systemmania.exe",), "System Mania"),
                                                   ("Edge", ("msedge.exe",), "Edge"))
                     if part in parts and any(e in tasks for e in exes)]
        if open_apps and not quiet:                      # quietly: an open app is left alone and its part skipped
            from tkinter import messagebox
            if messagebox.askyesno("Close apps?", f"{', '.join(open_apps)} {'is' if len(open_apps) == 1 else 'are'} open and "
                                   "must close while the theme is put in place. Each restarts by itself afterwards.\n\n"
                                   "If a game or download is running in Steam, a game in Retro Mania, or a scan or test in System Mania, "
                                   "choose No.\n\nClose them now?"):
                cmd.append("-CloseApps")

        self.missed = []                                 # theme files that couldn't be downloaded this run

        def work():
            import assets
            import updater
            repo = updater.load_release(EXE_DIR)["repo"]
            only = list(parts)
            todo = downloads_for(theme, parts)           # a file two items share is here, and downloaded, once
            for n, (item, users) in enumerate(todo, 1):
                what = {"backdrop": "backdrop video", "sounds": "sounds"}.get(item.get("what"), os.path.basename(item["dest"]))
                label = f"{theme['name']} {what}" + (f" ({n} of {len(todo)})" if len(todo) > 1 else "")
                self.q.put(("log", f"Downloading {label}, {item['size'] / 1e6:.0f} MB...\n"))
                try:
                    assets.install_item(repo, theme_dir(theme), item,
                                        lambda d, t: self.q.put(("status", f"Downloading {label}... "
                                                                           f"{d / 1e6:.0f} of {t / 1e6:.0f} MB")))
                    self.q.put(("log", "  downloaded and checked.\n"))
                except Exception as e:  # noqa: BLE001
                    print(f"download failed: {theme['name']} {what}: {e!r}", flush=True)     # into ThemeMania.log
                    self.q.put(("log", f"  couldn't download it ({e}). Check the internet connection and Apply again.\n"))
                    self.missed.append(f"{what} ({'not applied' if set(users) & ESSENTIAL else 'the rest of the item was applied'})")
                    for part in users:
                        if part in ESSENTIAL and part in only:
                            only.remove(part)
            if todo:
                self.q.put(("log", "\n"))
                if not only:
                    self.q.put(("done", 1))
                    return
                self.q.put(("status", f"Applying {theme['name']}... (Explorer may restart)"))
            run = cmd[:cmd.index("-Only") + 1] + [",".join(only)] + cmd[cmd.index("-Only") + 2:]
            try:
                p = subprocess.Popen(run, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     env=theme_env(),
                                     creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
                for line in p.stdout:
                    self.q.put(("log", line))
                p.wait()
                self.q.put(("done", p.returncode))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", str(e)))
                self.q.put(("done", 1))
        threading.Thread(target=work, daemon=True).start()
        return True

    def finished_dialog(self, ok):
        """When a run ends, say so in a window with an OK button: the result of each part and anything left to do
        (result_ui.py: the steps to finish by hand can be read, selected and copied there)."""
        name = (getattr(self, "applying", None) or {}).get("theme", self.theme)["name"]
        try:
            import result_ui
            outcome = result_ui.read_log(self.log.get("1.0", "end"))
            self.result_window = result_ui.ResultWindow(self.root, self.colours, name, outcome, ok, getattr(self, "missed", []),
                                                        getattr(self, "part_labels", {})).show()
            return
        except Exception:  # noqa: BLE001  (never lose the news of how it ended: the plain dialog below)
            import traceback
            traceback.print_exc()
        import re
        from tkinter import messagebox
        lines = self.log.get("1.0", "end").splitlines()
        failed = [l.split()[0] for l in lines if re.match(r"^\S+\s+FAILED\b", l)]
        try:
            i = lines.index("Still to do by hand:")
            todo = [l.strip() for l in lines[i + 1:] if re.match(r"^\s+\d+\. ", l)]
        except ValueError:
            todo = []
        name = (getattr(self, "applying", None) or {}).get("theme", self.theme)["name"]
        missed = getattr(self, "missed", [])
        if ok and not failed and not missed:
            msg = f"{name} has been applied."
        else:
            msg = f"{name} finished with problems." + (f"\n\nFailed: {', '.join(failed)}" if failed else "")
            if missed:
                msg += ("\n\nCouldn't download: " + "; ".join(missed) +
                        ".\nCheck the internet connection, then tick just those items and Apply again.")
            ok = False
        if todo:
            msg += "\n\nStill to do by hand:\n" + "\n".join(todo)
        msg += "\n\nThe full details are in the log."
        (messagebox.showinfo if ok and not failed else messagebox.showwarning)("Theme Mania", msg, parent=self.root)

    def pump(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "rows":
                    self.show_rows(val)
                elif kind == "log":
                    self.log.insert("end", val)
                    self.log.see("end")
                elif kind == "status":
                    self.status.configure(text=val, fg=self.colours["accentHi"])
                elif kind == "error":
                    self.status.configure(text=val, fg=self.colours["alert"])
                    self.refresh_btn.state(["!disabled"])
                elif kind == "done":
                    self.busy = False
                    self.apply_btn.state(["!disabled"])
                    ok = val == 0 and not getattr(self, "missed", [])
                    self.status.configure(text=("Done - see the log for the clicks left to do." if ok else
                                                "Finished with problems - see the log."),
                                          fg=self.colours["accentHi"] if ok else self.colours["alert"])
                    self.refresh()
                    job = getattr(self, "applying", None) or {}
                    if self.features:                # remembers the theme and parts; the icon's toast for a quiet one
                        try:
                            self.features.apply_done(job, ok)
                        except Exception:  # noqa: BLE001
                            import traceback
                            traceback.print_exc()
                    if not job.get("quiet"):
                        self.finished_dialog(ok)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)


def main():
    if FROZEN:                                       # the exe is a console program (so it can run engine scripts);
        try:                                         # as the window, drop the console straight away
            ctypes.windll.kernel32.FreeConsole()
        except Exception:  # noqa: BLE001
            pass
        # with no console, writing to stdout/stderr fails, and an error report that can't be written closes the app:
        # send them to a log file instead: in the data folder for the installed program, else next to the exe
        try:
            import paths
            logf = open(os.path.join(paths.log_dir(), "ThemeMania.log"), "a", encoding="utf-8", buffering=1)
        except OSError:
            logf = open(os.devnull, "w")
        sys.stdout = sys.stderr = logf
    # --tray (the Startup shortcut): start in the notification area, with no splash and without asking for
    # administrator rights at every sign-in. A copy already in the notification area is asked to show its window.
    in_tray = "--tray" in sys.argv
    try:
        import tray
        if tray.is_running() if in_tray else tray.signal_running():
            return
    except Exception:  # noqa: BLE001
        pass
    wants_admin = not is_admin() and "--no-admin" not in sys.argv
    if wants_admin and not in_tray:
        relaunch_as_admin()
        return
    root = tk.Tk()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    try:
        root.iconbitmap(art_file("icon.ico") or sys.executable)      # the TM icon; the exe carries it too
    except Exception:  # noqa: BLE001
        pass
    def report(exc, val, tb):                        # an unexpected error: log it and say so, never just vanish
        import traceback
        from tkinter import messagebox
        traceback.print_exception(exc, val, tb)
        import paths
        messagebox.showerror("Theme Mania", f"Something went wrong:\n\n{val}\n\nDetails are in ThemeMania.log "
                             f"in {paths.log_dir()}.")
    root.report_callback_exception = report
    # splash: version number and the update check (only for the installed exe, not when run from the library)
    import updater
    check = FROZEN and "--no-update" not in sys.argv
    logo = art_file("icon_256.png") or (os.path.join(EXE_DIR, "splash.png") if FROZEN else app_logo())
    rows = [art_file(f"splash_row{i}.jpg") for i in (1, 2, 3)]      # made by make_package.py for the installed app
    if not all(rows):
        rows = []
        if not FROZEN:                               # run from the library: make them from the built themes
            try:
                import tempfile
                rows = updater.build_rows(LIB, os.path.join(tempfile.gettempdir(), "ThemeManiaSplash"))
            except Exception:  # noqa: BLE001
                rows = []
    if in_tray:
        root.withdraw()
    else:
        if not updater.startup(root, EXE_DIR, check, logo, rows, art_file("logo.png")):
            root.destroy()                           # an update is installing; Velopack reopens the new version
            return
        if check:
            updater.clean_old_downloads()
        root.deiconify()
    if FROZEN:                                       # a Startup shortcut that points at an earlier program folder
        threading.Thread(target=refresh_startup_shortcut, daemon=True).start()
    import suite                                     # the other Mania programs read Theme Mania's themes
    suite.refresh_in_background(LIB, updater.load_release(EXE_DIR)["version"] if FROZEN else None)
    app = App(root)
    if app.features:
        app.features.start(tray_only=in_tray, elevate=in_tray and wants_admin)
    root.mainloop()


if __name__ == "__main__":
    main()
