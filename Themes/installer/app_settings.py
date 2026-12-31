"""The app's own settings (the tray, the schedule, the parts last applied, the theme now on the PC).

They live in the same file as the AI engine's settings, `%LOCALAPPDATA%\\ThemeMania\\settings.json` (or the file
named by THEME_MANIA_SETTINGS, which the tests use), under one name, "app", so neither part disturbs the other:

    {"version": 1, "engine": "...", "services": {...},                 <- ai_engine.Settings
     "app": {"keep_in_tray": true,
             "match_lighting": false,                                  device lights follow the theme (rgb_gamesense.py, rgb_logitech.py)
             "monitors": "all",                                        or "primary": the backdrop on the main screen only
             "current_theme": "glacial",                               the theme last applied from this app
             "last_parts": ["WindowBlinds", "DeskScapes", ...],        what was ticked the last time Apply was pressed
             "schedule": {...}}}                                       see schedule.py

Reading and writing go through ai_engine.Settings, so the file is written whole and under the same lock.
Each theme change made from the tray or by the schedule is noted in theme_changes.log beside the settings file.
"""
import datetime
import os

import ai_engine

LOG_NAME = "theme_changes.log"
LOG_LIMIT = 200_000                  # bytes: beyond this the older half of the log is dropped


class AppSettings:
    def __init__(self, path=None):
        self.file = ai_engine.Settings(path)
        self.path = self.file.path
        self.log_path = self.path.with_name(LOG_NAME)

    # -------------------------------------------------- the "app" part of the file
    def _app(self):
        with ai_engine._settings_lock:
            app = self.file._load().get("app")
        return app if isinstance(app, dict) else {}

    def get(self, name, default=None):
        return self._app().get(name, default)

    def set(self, name, value):
        def change(data):
            app = data.get("app")
            if not isinstance(app, dict):
                app = data["app"] = {}
            if value is None:
                app.pop(name, None)
            else:
                app[name] = value
        self.file._change(change)

    # -------------------------------------------------- by name
    @property
    def keep_in_tray(self):
        return bool(self.get("keep_in_tray", False))

    @keep_in_tray.setter
    def keep_in_tray(self, on):
        self.set("keep_in_tray", bool(on))

    @property
    def match_lighting(self):
        return bool(self.get("match_lighting", False))

    @match_lighting.setter
    def match_lighting(self, on):
        self.set("match_lighting", bool(on))

    @property
    def monitors(self):
        """"all" or "primary": which screens get the animated backdrop and the screensaver's video (-Monitors)."""
        return "primary" if self.get("monitors") == "primary" else "all"

    @monitors.setter
    def monitors(self, which):
        self.set("monitors", "primary" if which == "primary" else None)

    @property
    def current_theme(self):
        return str(self.get("current_theme") or "")

    @current_theme.setter
    def current_theme(self, slug):
        self.set("current_theme", str(slug or "") or None)

    @property
    def last_parts(self):
        parts = self.get("last_parts")
        return [str(p) for p in parts] if isinstance(parts, list) else []

    @last_parts.setter
    def last_parts(self, parts):
        self.set("last_parts", [str(p) for p in parts])

    @property
    def schedule(self):
        import schedule
        return schedule.clean(self.get("schedule"))

    @schedule.setter
    def schedule(self, value):
        import schedule
        self.set("schedule", schedule.clean(value))

    # -------------------------------------------------- the log of theme changes
    def log(self, text, now=None):
        """Adds a dated line to theme_changes.log (never raises: a log that cannot be written is not worth a crash)."""
        line = f"{(now or datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S')}  {text}\n"
        try:
            os.makedirs(self.log_path.parent, exist_ok=True)
            if self.log_path.exists() and self.log_path.stat().st_size > LOG_LIMIT:
                old = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines(True)
                self.log_path.write_text("".join(old[len(old) // 2:]), encoding="utf-8")
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
        return line

    def log_tail(self, count=5):
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-count:]
        except OSError:
            return []
