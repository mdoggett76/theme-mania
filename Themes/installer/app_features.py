"""What the main window gains from Preview, the notification-area icon and the schedule.

    attach(app, tm)      adds Preview…, Schedule… and the two notification-area options to theme_mania.App and
                         returns the Features that serve them (kept as app.features). Nothing starts by itself.
    Features.start(tray_only=False)     called by theme_mania.main: shows the icon when it is wanted, takes over
                         the window's close button, and starts the schedule's half-minute look at the clock

The parts are elsewhere: preview_ui.py and schedule_ui.py (the windows), tray.py (the icon), schedule.py (the
rules), app_settings.py (what is remembered), autostart.py (the Startup shortcut), rgb_gamesense.py (SteelSeries
lighting through SteelSeries GG) and rgb_logitech.py (Logitech lighting through Logitech G HUB).

"Match device lighting to the theme" (shown when SteelSeries GG or Logitech G HUB is there) lights the devices of
every make that is there (RGB_BACKENDS) in the colours of the theme last applied, not the one merely selected in
the list: at start, and after every Apply that works. The lights follow the theme only while the app runs; Exit
and unticking give the user's own lighting back. Everything asked of the lighting modules goes from one worker
thread, in order, so the window never waits for it. The status beside the box names each make: "SteelSeries: on.
Logitech: waiting for G HUB." The setting is still stored as match_lighting.

A theme chosen from the icon's menu, or by the schedule, is applied by the same App.apply as the Apply button,
"quietly": the parts are the ones ticked the last time Apply was pressed (of those that are ready now), nobody
is asked anything, an open Steam, Edge, Retro Mania or System Mania is left alone (Setup-Theme.ps1 skips its part), and the
result is a toast from the icon and a line in theme_changes.log. Only one theme is ever being applied: a second
request while one runs is refused, and the schedule looks again later. The same goes while one of the app's own
windows is open (the theme creator may be building a theme), and the schedule also waits while a full-screen
application has the screen.

Tk is touched only on the Tk thread. The icon's thread hands its clicks over through a queue (Features.post).
"""
import datetime as dt
import importlib
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

import app_settings
import autostart
import schedule as rules
import ui_kit

TICK_MS = 30_000                     # how often the schedule looks at the clock
POSTPONE = dt.timedelta(minutes=3)   # a full-screen application has the screen: look again after this
RETRY = dt.timedelta(minutes=10)     # a scheduled change failed: try again after this, up to TRIES times
TRIES = 3
NEEDS_ADMIN = ("Icons",)             # Setup-Theme.ps1: folder and drive icons need administrator rights
# The makes of lighting: (the name shown, the module, the program of theirs that it works through). Each module
# has available(), apply(slug) -> a Keeper with .state, and stop(); installed() and remove() where they apply.
RGB_BACKENDS = (("SteelSeries", "rgb_gamesense", "SteelSeries GG"),
                ("Logitech", "rgb_logitech", "G HUB"))
# What is said of one make, by its Keeper's state ({app}: its program), and whether that is a warning.
RGB_WORDS = {
    "starting": ("starting…", "dim"),
    "on": ("on", "dim"),
    "waiting": ("waiting for {app}", "warn"),
    "refused": ("{app} refused it", "warn"),
    "error": ("could not be started", "warn"),
}
RGB_FOLLOW = "The lights follow the theme only while Theme Mania is running."
RGB_HINTS = {            # what to check, by make, when its lights are on (or were refused) and do not change
    "SteelSeries": "check that SteelSeries GG shows the device",
    "Logitech": "in G HUB, open the device’s LIGHTSYNC settings and turn off “Windows Settings”",
}
RGB_REFUSED = {"SteelSeries": "restart SteelSeries GG, then tick this box again"}
RGB_NO_THEME = "The lights will change the next time a theme is applied."
RGB_ERROR = "That theme's colours could not be read for the lights."


MONITOR_WORDS = (("all", "all screens"), ("primary", "main screen only"))


def display_count():
    """How many screens are connected (the tests stand in for this)."""
    try:
        import ctypes
        return int(ctypes.windll.user32.GetSystemMetrics(80))          # SM_CMONITORS
    except Exception:  # noqa: BLE001
        return 1


def choose_parts(ready, last, admin=True):
    """The parts a quiet change applies: those ticked last time that are ready now (all the ready ones when Apply
    has never been pressed), less any that need administrator rights the app does not have. -> (parts, left out)"""
    parts = [p for p in ready if p in last] if last else list(ready)
    left = [p for p in parts if p in NEEDS_ADMIN and not admin]
    return [p for p in parts if p not in left], left


class Features:
    def __init__(self, app, tm):
        self.app, self.tm = app, tm
        self.settings = app_settings.AppSettings()
        self.q = queue.Queue()
        self.tray = None
        self.tray_class = None                           # the tests give the icon's window another class name
        self.pending = None                              # the slug of a quiet change being got ready
        self.done = None                                 # the theme the schedule last dealt with
        self.retry_at = None
        self.failures = 0
        self.postponed_for = None
        self.started = False
        self.elevate = False                             # main() sets it: opening the window restarts as administrator
        self.told_hidden = False
        self.window = None                               # the Preview or Schedule window that is open
        self.prompt_link = None                          # the note on the Windows Terminal row, when there is one
        self.screen_busy = self._screen_busy
        self.now = dt.datetime.now
        from tkinter import messagebox
        self.box = messagebox
        self.rgbs = {}                                   # make -> its lighting module, where it can be loaded
        self.rgb_apps = {name: app_name for name, _module, app_name in RGB_BACKENDS}
        self.rgb_keepers = {}                            # make -> the Keeper its apply() gave
        self.rgb_states = {}                             # make -> "starting", "absent", "error" or "stopped"
        self.rgb_state = "stopped"                       # the whole: "on", "stopped", "no theme" or "error"
        self.rgb_jobs = queue.Queue()
        self.rgb_worker = None
        for name, module, _app in RGB_BACKENDS:
            try:
                self.rgbs[name] = importlib.import_module(module)
            except Exception:  # noqa: BLE001
                pass
        self._build_ui()

    # -------------------------------------------------- the main window's new controls
    def _build_ui(self):
        app = self.app
        first = getattr(getattr(app, "creator", None), "create_btn", None)
        if first is not None:                            # beside Create a theme… and Import…, under the picture
            self.preview_btn = ttk.Button(first.master, text="Preview…", command=self.preview)
            self.preview_btn.pack(side="left", padx=(0, 8), before=first)
        else:
            row = tk.Frame(app.left)
            row.pack(anchor="w", fill="x", pady=(10, 0), before=app.credits)
            self.preview_btn = ttk.Button(row, text="Preview…", command=self.preview)
            self.preview_btn.pack(side="left")
        self.schedule_btn = ttk.Button(app.top, text="Schedule…", command=self.schedule)
        other = getattr(getattr(app, "creator", None), "settings_btn", None)
        app.root.update_idletasks()
        self.schedule_btn.place(relx=1.0, rely=0.0, anchor="ne", x=-(other.winfo_reqwidth() + 8) if other else 0)
        self.options = tk.Frame(app.bottom)
        self.options.pack(side="bottom", fill="x", pady=(8, 0), before=app.log)
        self.keep_var = tk.BooleanVar(value=self.settings.keep_in_tray)
        self.keep_box = ttk.Checkbutton(self.options, text="Keep Theme Mania in the notification area when closed",
                                        variable=self.keep_var, command=self.keep_changed)
        self.keep_box.pack(side="left")
        try:
            starts = autostart.is_enabled()
        except OSError:
            starts = False
        self.autostart_var = tk.BooleanVar(value=starts)
        self.autostart_box = ttk.Checkbutton(self.options, text="Start with Windows (in the notification area)",
                                             variable=self.autostart_var, command=self.autostart_changed)
        self.autostart_box.pack(side="left", padx=(24, 0))
        # which screens get the backdrop: only asked where there is more than one
        self.monitors_var = tk.StringVar(value=dict(MONITOR_WORDS)[self.settings.monitors])
        self.monitors_box = self.monitors_label = None
        if display_count() > 1:
            self.monitors_box = ttk.Combobox(app.hdr, textvariable=self.monitors_var, state="readonly", width=17,
                                             values=[words for _k, words in MONITOR_WORDS])
            self.monitors_box.pack(side="right", padx=(0, 14))
            self.monitors_box.bind("<<ComboboxSelected>>", lambda e: self.monitors_changed())
            self.monitors_label = tk.Label(app.hdr, text="Backdrop on:", font=(ui_kit.FONT, 10))
            self.monitors_label.pack(side="right", padx=(0, 8))
        # device lighting: only where SteelSeries GG or G HUB is (or the option was switched on before)
        self.rgb_var = tk.BooleanVar(value=self.settings.match_lighting)
        self.rgb_row = self.rgb_box = self.rgb_label = None
        there = bool(self.rgbs) and (self.rgb_var.get() or any(self._rgb_ask(m, "available") for m in self.rgbs.values()))
        if there:
            self.rgb_row = tk.Frame(app.bottom)
            self.rgb_row.pack(side="bottom", fill="x", pady=(6, 0), before=app.log)
            self.rgb_box = ttk.Checkbutton(self.rgb_row, text="Match device lighting to the theme",
                                           variable=self.rgb_var, command=self.rgb_changed)
            self.rgb_box.pack(side="left")
            self.rgb_label = tk.Label(self.rgb_row, text="", font=(ui_kit.FONT, 9), anchor="w", justify="left")
            self.rgb_label.pack(side="left", fill="x", expand=True, padx=(14, 0))
            ui_kit.wrap_to_width(self.rgb_label)

    def row_note(self, row, p):
        """Called by App.show_rows for each row of the list: a note of our own in place of the row's usual one, or
        None. Windows Terminal, where PowerShell's execution policy would leave the coloured prompt line out
        (Setup-Theme.ps1 -Check: promptBlocked): a link to the explanation (prompt_ui.py), before anything is applied."""
        blocked = p.get("promptBlocked") if p.get("part") == "Terminal" and p.get("ready") else ""
        if not blocked:
            if p.get("part") == "Terminal":
                self.prompt_link = None
            return None
        import prompt_ui
        c = self.app.colours
        words = prompt_ui.ROW_NOTE + (f" ({p['note']})" if p.get("note") else "")
        link = tk.Label(row, text=words, anchor="w", justify="left", cursor="hand2", font=(ui_kit.FONT, 9, "underline"),
                        bg=c["bg"], fg=c["warn"])
        link.pack(side="left", fill="x", expand=True)
        ui_kit.wrap_to_width(link)
        link.bind("<Button-1>", lambda e: self.prompt_help(blocked))
        self.prompt_link, self.prompt_blocked = link, blocked
        return link

    def prompt_help(self, blocked):
        import prompt_ui
        self.window = prompt_ui.PromptHelpWindow(self.app.root, self.app.colours, blocked).show()
        return self.window

    def monitors_changed(self):
        which = next((k for k, words in MONITOR_WORDS if words == self.monitors_var.get()), "all")
        self.settings.monitors = which

    def apply_args(self):
        """Extra Setup-Theme.ps1 arguments for every Apply (main window, notification area, schedule)."""
        return ["-Monitors", "primary"] if self.settings.monitors == "primary" else []

    def theme_changed(self):
        """Called at the end of App.paint (the frames and labels are recoloured by App.paint itself)."""
        self.rgb_refresh()

    # -------------------------------------------------- device lighting (SteelSeries, Logitech)
    @staticmethod
    def _rgb_ask(module, question):
        """module.available() or module.installed(), False when it has no such question or cannot say."""
        try:
            return bool(getattr(module, question)())
        except Exception:  # noqa: BLE001
            return False

    def _rgb_there(self, module):
        """Is this make to be lit: its program is installed (it may be closed: the Keeper waits) or answering."""
        return self._rgb_ask(module, "installed") or self._rgb_ask(module, "available")

    def _rgb_do(self, fn):
        """Runs fn() on the one lighting thread, after whatever is already waiting (never on the Tk thread)."""
        self.rgb_jobs.put(fn)
        if not (self.rgb_worker and self.rgb_worker.is_alive()):
            def work():
                while True:
                    try:
                        job = self.rgb_jobs.get(timeout=30)
                    except queue.Empty:
                        return
                    try:
                        job()
                    except Exception as e:  # noqa: BLE001
                        self.rgb_state = "error"
                        print(f"lighting: {e!r}", flush=True)
                    finally:
                        self.rgb_jobs.task_done()
            self.rgb_worker = threading.Thread(target=work, name="rgb-jobs", daemon=True)
            self.rgb_worker.start()

    def rgb_apply(self):
        """Lights the devices in the colours of the theme last applied (when the option is on)."""
        if not (self.rgbs and self.settings.match_lighting):
            return
        slug = self.settings.current_theme
        if not slug:
            self.rgb_state = "no theme"
            return

        def job():
            self.rgb_state = "on"
            for name, module in self.rgbs.items():       # each make by itself: one failing does not stop the next
                if not self._rgb_there(module):
                    self.rgb_states[name] = "absent"
                    continue
                self.rgb_states[name] = "starting"
                try:
                    self.rgb_keepers[name] = module.apply(slug)
                except ValueError as e:                  # the theme's colours could not be read
                    self.rgb_state = "error"
                    print(f"lighting ({name}): {e!r}", flush=True)
                except Exception as e:  # noqa: BLE001
                    self.rgb_states[name] = "error"
                    print(f"lighting ({name}): {e!r}", flush=True)
        self._rgb_do(job)

    def rgb_stop(self, remove=False):
        if not self.rgbs:
            return

        def job():
            self.rgb_state = "stopped"
            for name, module in self.rgbs.items():
                self.rgb_keepers.pop(name, None)
                self.rgb_states[name] = "stopped"
                try:
                    module.stop()
                    if remove and hasattr(module, "remove"):     # SteelSeries: leave GG's list of apps as well
                        module.remove()
                except Exception as e:  # noqa: BLE001
                    print(f"lighting ({name}): {e!r}", flush=True)
        self._rgb_do(job)

    def rgb_changed(self):
        on = self.rgb_var.get()
        self.settings.match_lighting = on
        if on:
            self.rgb_apply()
        else:
            self.rgb_stop(remove=True)
        self.rgb_refresh()

    def rgb_words(self):
        """(the status line, "dim" or "warn"): each make that is there by name, then what the user should know."""
        if not self.settings.match_lighting or self.rgb_state == "stopped":
            return "", "dim"
        if self.rgb_state == "no theme":
            return RGB_NO_THEME, "dim"
        if self.rgb_state == "error":
            return RGB_ERROR, "warn"
        said, hints, kind, on = [], [], "dim", False
        for name in self.rgbs:
            state = self.rgb_states.get(name)
            if state == "starting":                      # apply() was called: the Keeper knows the rest
                state = getattr(self.rgb_keepers.get(name), "state", None) or state
            if state not in RGB_WORDS:                   # absent or stopped: nothing to say of it
                continue
            words, this = RGB_WORDS[state]
            words = words.format(app=self.rgb_apps.get(name, name))
            if state == "refused" and name in RGB_REFUSED:
                words += f" ({RGB_REFUSED[name]})"
            elif state in ("on", "refused") and name in RGB_HINTS:
                hints.append(RGB_HINTS[name])
            said.append(f"{name}: {words}.")
            on = on or state == "on"
            kind = "warn" if this == "warn" else kind
        if on:
            said.append(RGB_FOLLOW)
        if hints:
            said.append(("If they do not change: " if on else "To allow it: ") + "; ".join(hints) + ".")
        return " ".join(said), kind

    def rgb_refresh(self):
        if self.rgb_label is None:
            return
        try:
            words, kind = self.rgb_words()
            c = self.app.colours
            self.rgb_label.configure(text=words, fg=c["warn"] if kind == "warn" else c["dim"])
        except (tk.TclError, AttributeError):
            pass

    def _rgb_loop(self):
        self.rgb_refresh()
        try:
            self.app.root.after(2000, self._rgb_loop)
        except tk.TclError:
            pass

    # -------------------------------------------------- starting, hiding, showing, leaving
    def start(self, tray_only=False, elevate=False):
        self.started = True
        self.elevate = elevate
        root = self.app.root
        root.protocol("WM_DELETE_WINDOW", self.window_closed)
        if tray_only or self.settings.keep_in_tray:
            self.ensure_tray()
        if tray_only:
            root.withdraw()
        self._pump()
        self.rgb_apply()                                 # the lights, in the colours of the theme last applied
        if self.rgb_label is not None:
            self._rgb_loop()
        root.after(3000, self._tick_loop)                # soon after starting: catch up with the schedule

    def _pump(self):
        try:
            while True:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        try:
            self.app.root.after(150, self._pump)
        except tk.TclError:
            pass

    def post(self, fn, *args):
        """From another thread: call fn(*args) on the Tk thread."""
        self.q.put((fn, args))

    def pump_now(self):
        """(for the tests, which have no start(): hand over whatever is waiting)"""
        try:
            while True:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass

    def window_closed(self):
        if self.settings.keep_in_tray and self.ensure_tray():
            self.app.root.withdraw()
            if not self.told_hidden:
                self.told_hidden = True
                self.tray.balloon("Theme Mania is still running", "Right-click this icon to change theme, open "
                                                                  "Theme Mania or exit.")
        else:
            self.quit()

    def show_window(self):
        if self.elevate:                                 # started with Windows, without administrator rights: the
            self.elevate = False                         # window needs them (folder and drive icons), so start again
            self.stop_tray()
            if self._relaunch():
                self.quit()
                return
            self.ensure_tray()
        root = self.app.root
        root.deiconify()
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass

    def _relaunch(self):
        import ctypes
        args = [a for a in sys.argv[1:] if a != autostart.ARGUMENT]
        if not self.tm.FROZEN:
            args = [os.path.abspath(self.tm.__file__)] + args
        params = " ".join(f'"{a}"' for a in args)
        return ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1) > 32

    def quit(self):
        self.stop_tray()
        if self.rgbs and (self.rgb_keepers or self.rgb_worker):
            try:
                self.app.root.withdraw()                 # gone from the screen at once; then the lights are given
            except tk.TclError:                          # back, which can take a couple of seconds
                pass
            done = threading.Event()
            self.rgb_stop()
            self._rgb_do(done.set)
            done.wait(8)
        try:
            self.app.root.destroy()
        except tk.TclError:
            pass

    # -------------------------------------------------- the notification-area icon
    def ensure_tray(self):
        import tray
        if self.tray and self.tray.running:
            return True
        icon = self.tm.art_file("icon.ico") or (sys.executable if self.tm.FROZEN else None)
        kw = dict(window_class=self.tray_class) if self.tray_class else {}
        self.tray = tray.TrayIcon(icon, self.tip(), self.menu, lambda key: self.post(self.command, key),
                                  lambda: self.post(self.show_window), **kw).start()
        if not self.tray.added:
            print(f"the notification-area icon could not be shown: {self.tray.error}", flush=True)
        return self.tray.added

    def stop_tray(self):
        if self.tray:
            self.tray.stop()
            self.tray = None

    def theme_named(self, slug):
        return next((t for t in self.app.themes if t["slug"] == slug), None)

    def names(self):
        return {t["slug"]: t["name"] for t in self.app.themes}

    def menu(self):
        """The icon's menu (read on the icon's thread: plain values only, no Tk)."""
        current = self.settings.current_theme
        free = not (self.app.busy or self.pending)
        items = [(t["name"], "theme:" + t["slug"], t["slug"] == current, free) for t in list(self.app.themes)]
        items += [None, ("Open Theme Mania", "open", False, True)]
        s = self.settings.schedule
        if s["mode"] != "off":
            items.append(("Pause schedule", "pause", s["paused"], True))
        return items + [None, ("Exit", "exit", False, True)]

    def command(self, key):
        if key.startswith("theme:"):
            self.switch(key[6:], "chosen from the notification area")
        elif key == "open":
            self.show_window()
        elif key == "pause":
            s = self.settings.schedule
            s["paused"] = not s["paused"]
            self.settings.schedule = s
            self.settings.log("schedule paused" if s["paused"] else "schedule resumed", self.now())
            self.update_tip()
        elif key == "exit":
            self.quit()

    def tip(self):
        name = self.names().get(self.settings.current_theme)
        words = "Theme Mania" + (f": {name}" if name else "")
        s = self.settings.schedule
        if s["mode"] != "off":
            words += "\n" + rules.describe(s, self.now(), list(self.names()), self.names())
        return words[:127]

    def update_tip(self):
        if self.tray and self.tray.running:
            self.tray.set_tip(self.tip())

    def tell(self, text, warning=False):
        """A toast from the icon when there is one; the main window's status line as well."""
        if self.tray and self.tray.running:
            self.tray.balloon("Theme Mania", text, warning)
        try:
            c = self.app.colours
            self.app.status.configure(text=text, fg=c["alert"] if warning else c["accentHi"])
        except (tk.TclError, AttributeError):
            pass

    # -------------------------------------------------- changing theme quietly
    def check_parts(self, theme):
        """The parts that are ready for this theme on this PC, by Setup-Theme.ps1 -Check (on a worker thread)."""
        tm = self.tm
        out = subprocess.run(tm.PS + ["-Theme", theme["slug"], "-Check"], capture_output=True, text=True,
                             env=tm.theme_env(), stdin=subprocess.DEVNULL, creationflags=tm.NO_WINDOW, timeout=180).stdout
        return [p["part"] for p in json.loads(out[out.index("{"):])["parts"] if p["ready"]]

    def switch(self, slug, why, scheduled=False):
        """Starts a quiet change to the theme. False (with a toast) when it cannot start."""
        theme = self.theme_named(slug)
        if theme is None:
            self.tell(f"That theme ({slug}) is not installed any more.", True)
            return False
        if self.app.busy or self.pending:
            self.tell("A theme is being applied at the moment. Try again when it has finished.", True)
            return False
        if self.modal_open():                            # the theme creator may be building: not on top of that
            self.tell("Close the window that is open in Theme Mania first, then choose the theme again.", True)
            return False
        self.pending = slug
        job = dict(theme=theme, why=why, scheduled=scheduled)

        def work():
            try:
                ready = self.check_parts(theme)
            except Exception as e:  # noqa: BLE001
                self.post(self._not_started, job, f"this PC could not be checked ({e})")
            else:
                self.post(self._begin, job, ready)
        threading.Thread(target=work, daemon=True).start()
        return True

    def _begin(self, job, ready):
        parts, left = choose_parts(ready, self.settings.last_parts, self.tm.is_admin())
        job["left"] = left
        if not parts:
            return self._not_started(job, "none of the items ticked last time can take it")
        if self.app.busy or not self.app.apply(theme=job["theme"], parts=parts, quiet=True):
            return self._not_started(job, "another theme was being applied")
        self.app.applying.update(feature=job)
        return True

    def _not_started(self, job, reason):
        self.pending = None
        name = job["theme"]["name"]
        self.settings.log(f"{name} was NOT applied ({job['why']}): {reason}", self.now())
        self.tell(f"{name} was not applied: {reason}.", True)
        self._scheduled_result(job, False)
        return False

    def apply_done(self, job, ok):
        """Called by App.pump when any Apply ends. job: App.applying (theme, parts, quiet, and feature for ours)."""
        theme, mine = job.get("theme") or {}, job.get("feature")
        if ok and theme.get("slug"):
            self.settings.current_theme = theme["slug"]
            self.rgb_apply()                             # the lights follow the theme that was applied
        if not job.get("quiet"):
            if job.get("parts"):
                self.settings.last_parts = job["parts"]  # what was ticked: the next quiet change uses the same
            self.update_tip()
            return
        self.pending = None
        name = theme.get("name", "The theme")
        why = mine["why"] if mine else "quietly"
        left = (mine or {}).get("left") or []
        extra = (" Folder and drive icons were left as they were: they need administrator rights (open Theme Mania "
                 "and press Apply to change them)." if left else "")
        steps = []
        try:                                             # steps only the user can do (Chrome takes a theme by hand):
            import result_ui                             # not a failure; noted, and never asked about here
            steps = result_ui.read_log(self.app.log.get("1.0", "end")).steps
        except Exception:  # noqa: BLE001
            pass
        if ok:
            self.settings.log(f"{name} applied ({why}): {', '.join(job.get('parts') or [])}"
                              + (f"; left out: {', '.join(left)}" if left else ""), self.now())
            for n, step in enumerate(steps, 1):
                self.settings.log(f"  to finish by hand {n}: " + " ".join(step.split()), self.now())
            by_hand = ("" if not steps else f" {'One step is' if len(steps) == 1 else f'{len(steps)} steps are'} left "
                       "to do by hand: they are in theme_changes.log, and shown after Apply in Theme Mania.")
            self.tell(f"{name} has been applied." + by_hand + extra)
        else:
            self.settings.log(f"{name} finished with problems ({why}); see the log in Theme Mania", self.now())
            self.tell(f"{name} could not be applied completely. Open Theme Mania to see the log." + extra, True)
        if mine:
            self._scheduled_result(mine, ok)
        self.update_tip()

    # -------------------------------------------------- the schedule
    def _scheduled_result(self, job, ok):
        if not job.get("scheduled"):
            return
        slug = job["theme"]["slug"]
        if ok:
            self.done, self.failures, self.retry_at = slug, 0, None
            return
        self.failures += 1
        if self.failures >= TRIES:                       # give up until the schedule next changes
            self.done, self.failures, self.retry_at = slug, 0, None
            self.settings.log(f"the schedule has stopped trying {job['theme']['name']} until its next change", self.now())
        else:
            self.retry_at = self.now() + RETRY

    def modal_open(self):
        """Is one of the app's own windows open in front of the main one (the theme creator, Settings, Preview)?"""
        try:
            return self.app.root.grab_current() is not None
        except tk.TclError:
            return False

    def _screen_busy(self):
        import tray
        return tray.screen_is_busy()

    def tick(self):
        """One look at the clock: does the schedule want another theme now? Returns what was decided."""
        s = self.settings.schedule
        if s["mode"] == "off":
            return "off"
        now = self.now()
        if self.retry_at and now < self.retry_at:
            return "waiting"
        self.retry_at = None
        p = rules.plan(s, now, [t["slug"] for t in self.app.themes])
        act = rules.decide(p.theme, self.settings.current_theme, self.done, busy=bool(self.app.busy or self.pending or self.modal_open()),
                           full_screen=bool(p.theme and p.theme != self.done and self.screen_busy()), paused=s["paused"])
        if act == "mark":
            self.done = p.theme
        elif act == "postpone":
            self.retry_at = now + POSTPONE
            if self.postponed_for != p.theme:            # one line in the log, not one every three minutes
                self.postponed_for = p.theme
                self.settings.log(f"{self.names().get(p.theme, p.theme)} is due ({p.why}) but a full-screen "
                                  "application is in use: waiting", now)
        elif act == "apply":
            self.postponed_for = None
            self.switch(p.theme, f"schedule, {p.why}", scheduled=True)
        return act

    def _tick_loop(self):
        try:
            self.tick()
            self.update_tip()
        except Exception:  # noqa: BLE001  (the schedule must never take the app down)
            import traceback
            traceback.print_exc()
        try:
            self.app.root.after(TICK_MS, self._tick_loop)
        except tk.TclError:
            pass

    def save_schedule(self, s):
        self.settings.schedule = s
        self.done, self.retry_at, self.failures, self.postponed_for = None, None, 0, None
        self.settings.log(f"schedule saved: {dict(rules.MODE_LABELS)[s['mode']]}", self.now())
        self.update_tip()
        if self.started:
            self.app.root.after(500, self.tick)          # the theme that should be showing now, straight away

    # -------------------------------------------------- the buttons
    def preview(self):
        import preview_ui
        app = self.app
        self.window = preview_ui.PreviewWindow(app.root, app.colours, app.theme, on_apply=app.apply, lib=self.tm.LIB,
                                               theme_files=self.tm.THEME_FILES, can_apply=not app.busy).show()
        return self.window

    def schedule(self):
        import schedule_ui
        app = self.app
        self.window = schedule_ui.ScheduleWindow(app.root, app.colours, [(t["slug"], t["name"]) for t in app.themes],
                                                 self.settings.schedule, on_save=self.save_schedule,
                                                 in_tray=self.settings.keep_in_tray).show()
        return self.window

    def keep_changed(self):
        on = self.keep_var.get()
        self.settings.keep_in_tray = on
        if not self.started:
            return
        if on:
            self.ensure_tray()
        else:
            self.stop_tray()

    def autostart_changed(self):
        on = self.autostart_var.get()
        try:
            autostart.set_start_with_windows(on)
        except (OSError, subprocess.SubprocessError) as e:
            self.autostart_var.set(autostart.is_enabled())
            self.box.showwarning("Theme Mania", f"The Startup shortcut could not be {'made' if on else 'removed'}:\n\n{e}",
                                 parent=self.app.root)
            return
        if on and not self.keep_var.get():               # started in the notification area, it should stay there
            self.keep_var.set(True)
            self.keep_changed()


def attach(app, tm):
    """Adds Preview…, Schedule… and the notification-area options to the main window. Returns the Features."""
    return Features(app, tm)
