"""Schedule…: change the theme by itself, at set times, with the sun, or a different one each day.

    ScheduleWindow(parent, colours, themes, saved, on_save=fn).show()

`themes` is [(slug, name)] of the installed themes; `saved` is the schedule as schedule.py keeps it. Save calls
on_save(schedule) with the cleaned schedule and closes. The rules themselves (which theme when, sunrise and
sunset) are in schedule.py; this is only the window. `now` can be given so the tests see a fixed clock.
"""
import datetime as dt
import tkinter as tk
from tkinter import ttk

import schedule as rules
import ui_kit

MAX_ROWS = 8
ELSEWHERE = "Somewhere else (type it below)"


class ScheduleWindow(ui_kit.Window):
    def __init__(self, parent, colours, themes, saved=None, on_save=None, *, now=None, in_tray=True, log_tail=()):
        super().__init__(parent, colours, "Schedule", (720, 640), (680, 560))
        self.themes = list(themes)
        self.on_save = on_save
        self.now = now
        self.saved = rules.clean(saved)
        self.names = dict(self.themes)
        for slug in self._slugs_in(self.saved):           # a theme in the schedule that is no longer installed
            self.names.setdefault(slug, f"{slug} (not installed)")
        self.by_name = {name: slug for slug, name in self.names.items()}
        self.rows = []
        self._build_ui(in_tray, log_tail)
        self._fill(self.saved)
        self.mode_changed()

    @staticmethod
    def _slugs_in(s):
        return ([r["theme"] for r in s["times"]] + [s["sun"]["day"], s["sun"]["night"]] + s["daily"]["themes"])

    def clock(self):
        return self.now or dt.datetime.now()

    # -------------------------------------------------- layout
    def _build_ui(self, in_tray, log_tail):
        w, c = self.win, self.c
        pad = self.frame(w)
        pad.pack(fill="both", expand=True, padx=24, pady=(16, 16))
        self.label(pad, "Schedule", "title").pack(anchor="w")
        self.label(pad, "Theme Mania can change the theme for you. It does this only while it is running, so keep it "
                        "in the notification area and start it with Windows (both are at the bottom of the main "
                        "window). A change waits while a game or film fills the screen.", "dim", wrap=True
                   ).pack(fill="x", pady=(2, 10))
        buttons = self.frame(pad)
        buttons.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right")
        self.save_btn = ttk.Button(buttons, text="Save", style="Main.TButton", command=self.save_clicked)
        self.save_btn.pack(side="right", padx=(0, 8))
        self.problem = self.label(buttons, "", "warn", wrap=True)
        self.problem.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.summary = self.label(pad, "", "hint", wrap=True)
        self.summary.pack(side="bottom", fill="x", pady=(8, 0))
        self.paused = tk.BooleanVar(value=False)
        self.pause_box = ttk.Checkbutton(pad, text="Pause the schedule for now", variable=self.paused,
                                         command=self.refresh_summary)
        self.pause_box.pack(side="bottom", anchor="w", pady=(8, 0))
        if not in_tray:
            self.label(pad, "Theme Mania is not being kept in the notification area, so the schedule stops when "
                            "Theme Mania is closed.", "warn", wrap=True).pack(side="bottom", fill="x", pady=(6, 0))

        self.mode = tk.StringVar(value="off")
        for key, words in rules.MODE_LABELS:
            ttk.Radiobutton(pad, text=words, value=key, variable=self.mode, command=self.mode_changed).pack(anchor="w")
        self.card = tk.Frame(pad, bg=c["panel"], highlightthickness=1, highlightbackground=c["line"])
        self.card.pack(fill="both", expand=True, pady=(10, 0))
        self.pages = {"off": self._page_off(), "times": self._page_times(), "sun": self._page_sun(),
                      "daily": self._page_daily()}

    def _page(self):
        return tk.Frame(self.card, bg=self.c["panel"])

    def _page_off(self):
        page = self._page()
        self.label(page, "The theme changes only when you change it.", "dim", card=True).pack(anchor="w", padx=16, pady=16)
        return page

    def _page_times(self):
        page = self._page()
        self.label(page, "At each time, the theme changes to the one beside it. Use 24-hour times, such as 08:00 "
                         "and 19:30.", "dim", wrap=True, card=True).pack(fill="x", padx=16, pady=(14, 8))
        self.rows_frame = tk.Frame(page, bg=self.c["panel"])
        self.rows_frame.pack(fill="x", padx=16)
        self.add_btn = ttk.Button(page, text="Add a time", style="Small.TButton", command=self.add_row)
        self.add_btn.pack(anchor="w", padx=16, pady=(8, 14))
        return page

    def _page_sun(self):
        page = self._page()
        c = self.c
        grid = tk.Frame(page, bg=c["panel"])
        grid.pack(fill="x", padx=16, pady=(14, 6))
        names = [n for _s, n in self.themes]
        self.day_theme, self.night_theme = tk.StringVar(), tk.StringVar()
        self.place = tk.StringVar()
        self.lat, self.lon = tk.StringVar(), tk.StringVar()
        fields = (("From sunrise", self.day_theme, names), ("From sunset", self.night_theme, names),
                  ("Nearest city", self.place, [n for n, _a, _o in rules.CITIES] + [ELSEWHERE]))
        self.sun_boxes = []
        for r, (words, var, values) in enumerate(fields):
            self.label(grid, words, card=True).grid(row=r, column=0, sticky="w", padx=(0, 14), pady=4)
            box = ttk.Combobox(grid, textvariable=var, values=values, state="readonly", width=30, style="Card.TCombobox")
            box.grid(row=r, column=1, columnspan=3, sticky="w", pady=4)
            box.bind("<<ComboboxSelected>>", self.place_chosen if var is self.place else lambda e: self.refresh_summary())
            self.sun_boxes.append(box)
        self.label(grid, "Latitude", card=True).grid(row=3, column=0, sticky="w", padx=(0, 14), pady=4)
        self.lat_entry = ttk.Entry(grid, textvariable=self.lat, width=9, style="Card.TEntry")
        self.lat_entry.grid(row=3, column=1, sticky="w", pady=4)
        self.label(grid, "Longitude", card=True).grid(row=3, column=2, sticky="w", padx=(18, 10), pady=4)
        self.lon_entry = ttk.Entry(grid, textvariable=self.lon, width=9, style="Card.TEntry")
        self.lon_entry.grid(row=3, column=3, sticky="w", pady=4)
        for e in (self.lat_entry, self.lon_entry):
            e.bind("<KeyRelease>", self.numbers_typed)
        self.label(page, "North and east are positive: London is 51.51 and -0.13. The sun's times are worked out "
                         "on this PC from these two numbers; nothing is looked up and your location is not read.",
                   "hint", wrap=True, card=True).pack(fill="x", padx=16, pady=(0, 4))
        self.sun_today = self.label(page, "", "ok", wrap=True, card=True)
        self.sun_today.pack(fill="x", padx=16, pady=(0, 14))
        return page

    def _page_daily(self):
        page = self._page()
        self.label(page, "Each day at midnight the theme moves on to the next one that is ticked, in this order.",
                   "dim", wrap=True, card=True).pack(fill="x", padx=16, pady=(14, 8))
        grid = tk.Frame(page, bg=self.c["panel"])
        grid.pack(fill="x", padx=16, pady=(0, 14))
        self.daily = {}
        for i, (slug, name) in enumerate(self.themes):
            v = tk.BooleanVar(value=False)
            ttk.Checkbutton(grid, text=name, variable=v, style="Card.TCheckbutton", command=self.refresh_summary
                            ).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 26), pady=1)
            self.daily[slug] = v
        return page

    # -------------------------------------------------- the rows of "at set times"
    def add_row(self, time="", theme=""):
        if len(self.rows) >= MAX_ROWS:
            return None
        c = self.c
        row = tk.Frame(self.rows_frame, bg=c["panel"])
        row.pack(fill="x", pady=3)
        tv, nv = tk.StringVar(value=time), tk.StringVar(value=self.names.get(theme, ""))
        entry = ttk.Entry(row, textvariable=tv, width=7, style="Card.TEntry")
        entry.pack(side="left")
        entry.bind("<KeyRelease>", lambda e: self.refresh_summary())
        values = [n for _s, n in self.themes]
        if theme and self.names.get(theme) not in values:
            values.append(self.names[theme])
        box = ttk.Combobox(row, textvariable=nv, values=values, state="readonly", width=28, style="Card.TCombobox")
        box.pack(side="left", padx=(10, 10))
        box.bind("<<ComboboxSelected>>", lambda e: self.refresh_summary())
        item = dict(frame=row, time=tv, theme=nv, entry=entry)
        ttk.Button(row, text="Remove", style="Small.TButton", command=lambda: self.remove_row(item)).pack(side="left")
        self.rows.append(item)
        self._rows_changed()
        return item

    def remove_row(self, item):
        if item in self.rows:
            self.rows.remove(item)
            item["frame"].destroy()
            self._rows_changed()

    def _rows_changed(self):
        self.add_btn.state(["disabled"] if len(self.rows) >= MAX_ROWS else ["!disabled"])
        self.refresh_summary()

    # -------------------------------------------------- filling and reading the window
    def _fill(self, s):
        self.mode.set(s["mode"])
        self.paused.set(s["paused"])
        for r in s["times"]:
            self.add_row(r["time"], r["theme"])
        if not s["times"]:
            first = self.themes[0][0] if self.themes else ""
            second = self.themes[1][0] if len(self.themes) > 1 else first
            self.add_row("08:00", first)
            self.add_row("19:00", second)
        sun = s["sun"]
        self.day_theme.set(self.names.get(sun["day"], ""))
        self.night_theme.set(self.names.get(sun["night"], ""))
        if sun["lat"] is None or sun["lon"] is None:
            self.place.set(rules.CITIES[0][0])
            self.place_chosen()
        else:
            self.lat.set(f"{sun['lat']:g}")
            self.lon.set(f"{sun['lon']:g}")
            self.place.set(sun["place"] if sun["place"] in [n for n, _a, _o in rules.CITIES] else ELSEWHERE)
        for slug, v in self.daily.items():
            v.set(slug in s["daily"]["themes"])

    def collect(self):
        """The schedule as the window has it now (cleaned, so rows that make no sense are already gone)."""
        times = [{"time": r["time"].get(), "theme": self.by_name.get(r["theme"].get(), "")} for r in self.rows]
        ticked = [slug for slug, _n in self.themes if self.daily[slug].get()]
        old = self.saved["daily"]
        start = old["start"] if old["start"] and ticked == old["themes"] else self.clock().date().isoformat()
        place = self.place.get()
        return rules.clean({
            "mode": self.mode.get(), "paused": self.paused.get(), "times": times,
            "sun": {"day": self.by_name.get(self.day_theme.get(), ""), "night": self.by_name.get(self.night_theme.get(), ""),
                    "lat": self.lat.get(), "lon": self.lon.get(), "place": "" if place == ELSEWHERE else place},
            "daily": {"themes": ticked, "start": start}})

    def bad_time(self):
        """the first time typed that is not a time of day (or None)"""
        for r in self.rows:
            if r["time"].get().strip() and rules.parse_time(r["time"].get()) is None:
                return r["time"].get().strip()
        return None

    # -------------------------------------------------- what happens as things change
    def mode_changed(self):
        for key, page in self.pages.items():
            if key == self.mode.get():
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        self.pause_box.state(["disabled"] if self.mode.get() == "off" else ["!disabled"])
        self.refresh_summary()

    def place_chosen(self, _e=None):
        for name, lat, lon in rules.CITIES:
            if name == self.place.get():
                self.lat.set(f"{lat:g}")
                self.lon.set(f"{lon:g}")
        self.refresh_summary()

    def numbers_typed(self, _e=None):
        match = next((n for n, a, o in rules.CITIES if f"{a:g}" == self.lat.get().strip()
                      and f"{o:g}" == self.lon.get().strip()), ELSEWHERE)
        self.place.set(match)
        self.refresh_summary()

    def refresh_summary(self):
        if not hasattr(self, "summary") or not hasattr(self, "daily") or self.closed:
            return
        s = self.collect()
        now = self.clock()
        self.say(self.problem, "")
        self.say(self.summary, rules.describe(s, now, [slug for slug, _n in self.themes], self.names))
        lat, lon = s["sun"]["lat"], s["sun"]["lon"]
        if lat is None or lon is None:
            self.say(self.sun_today, "Type a latitude between -90 and 90 and a longitude between -180 and 180.", "warn")
        else:
            rise, sset, polar = rules.sun_times(now.date(), lat, lon)
            if polar:
                words = ("The sun does not set there today." if polar == "day" else "The sun does not rise there today.")
            else:
                words = (f"Today there: sunrise {rules.os_local(rise).strftime('%H:%M')}, "
                         f"sunset {rules.os_local(sset).strftime('%H:%M')} (by this PC's clock).")
            self.say(self.sun_today, words, "ok")

    # -------------------------------------------------- buttons
    def save_clicked(self):
        bad = self.bad_time()
        if self.mode.get() == "times" and bad:
            self.say(self.problem, f"\u201c{bad}\u201d is not a time. Use 24-hour times such as 08:00 or 19:30.", "warn")
            return False
        s = self.collect()
        wrong = rules.problems(s)
        if wrong:
            self.say(self.problem, wrong, "warn")
            return False
        self.close()
        if self.on_save:
            self.on_save(s)
        return True
