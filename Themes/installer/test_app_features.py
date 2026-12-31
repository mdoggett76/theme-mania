"""Tests for Preview, the notification-area icon and the schedule (app_features.py and the modules it uses).

    python -I installer/test_app_features.py            the unit tests, then every new window driven without a human
    python -I installer/test_app_features.py --unit     the unit tests only (no windows, no icon)

NOTHING IS EVER APPLIED TO THE PC. theme_mania.App.apply is replaced by a stand-in that only notes what it was
asked to do, the command line for Setup-Theme.ps1 is replaced by a harmless one in case anything slipped past,
and the check of the PC (Setup-Theme.ps1 -Check) is replaced as well. The settings are a temporary file
(THEME_MANIA_SETTINGS), the "Startup folder" is a temporary folder (THEME_MANIA_STARTUP), and the registry is not
touched. The windows are made the way test_creator_ui.py makes them (no frame, transparent, behind everything)
and photographed with PrintWindow into build\\_v2\\app_features\\*.png.

The one thing shown on the real desktop is the notification-area icon, for about a second, under another window
class name so that it cannot be mistaken for a running Theme Mania; it is removed again and the test checks that.
Its toasts are not shown: the call that would show one is replaced by a stand-in that records it.
SteelSeries GG and Logitech G HUB are never spoken to: rgb_gamesense and rgb_logitech are replaced, before the app
loads them, by stand-ins (no light changes, and G HUB's DLL is never loaded). Each stand-in only
notes what it was asked, so the owner's lights are not changed.
"""
import ctypes
import datetime as dt
import glob
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                    # "python -I" leaves the script's folder off the path
LIB = os.path.dirname(HERE)
SHOTS = os.path.join(LIB, "build", "_v2", "app_features")
TMP = tempfile.mkdtemp(prefix="tm_app_features_test_")
os.environ["THEME_MANIA_SETTINGS"] = os.path.join(TMP, "settings.json")       # never the real settings
os.environ["THEME_MANIA_STARTUP"] = os.path.join(TMP, "Startup")              # never the real Startup folder

from PIL import Image  # noqa: E402

import ai_engine  # noqa: E402
import app_features  # noqa: E402
import app_settings  # noqa: E402
import autostart  # noqa: E402
import mock_desktop  # noqa: E402
import preview_ui  # noqa: E402
import schedule as rules  # noqa: E402
import theme_maker  # noqa: E402
import tray  # noqa: E402

D = dt.datetime
HAVE = ["glacial", "nightmare", "lava", "aqua"]
TEST_CLASS = "ThemeManiaTrayTest"


def fixed(hours):
    """a to_local for the tests: UTC plus so many hours, whatever this PC's time zone is"""
    return lambda utc: utc + dt.timedelta(hours=hours)


def near(test, got, want, minutes=3):
    test.assertLessEqual(abs((got - want).total_seconds()), minutes * 60, f"{got} is not within {minutes} min of {want}")


# ====================================================================== the schedule's rules
class Times(unittest.TestCase):
    S = {"mode": "times", "times": [{"time": "08:00", "theme": "glacial"}, {"time": "19:00", "theme": "nightmare"}]}

    def test_parse_time(self):
        self.assertEqual(rules.parse_time("8:00"), (8, 0))
        self.assertEqual(rules.parse_time(" 19.30 "), (19, 30))
        self.assertEqual(rules.parse_time("7"), (7, 0))
        for bad in ("24:00", "12:60", "noon", "", None, "8:5", "-1:00"):
            self.assertIsNone(rules.parse_time(bad), bad)

    def test_day_and_evening(self):
        p = rules.plan(self.S, D(2026, 12, 29, 12, 0), HAVE)
        self.assertEqual((p.theme, p.next_time, p.next_theme), ("glacial", D(2026, 12, 29, 19, 0), "nightmare"))
        p = rules.plan(self.S, D(2026, 12, 29, 19, 0), HAVE)          # exactly on the minute
        self.assertEqual(p.theme, "nightmare")
        p = rules.plan(self.S, D(2026, 12, 29, 18, 59, 59), HAVE)
        self.assertEqual(p.theme, "glacial")

    def test_midnight_wrap(self):
        p = rules.plan(self.S, D(2026, 12, 29, 23, 30), HAVE)         # the next change is tomorrow morning
        self.assertEqual((p.theme, p.next_time, p.next_theme), ("nightmare", D(2026, 12, 30, 8, 0), "glacial"))
        p = rules.plan(self.S, D(2026, 12, 30, 2, 0), HAVE)           # after midnight, yesterday evening's still holds
        self.assertEqual((p.theme, p.next_time), ("nightmare", D(2026, 12, 30, 8, 0)))
        p = rules.plan(self.S, D(2026, 12, 31, 23, 59), HAVE)         # and over the end of the year
        self.assertEqual(p.next_time, D(2027, 1, 1, 8, 0))

    def test_one_row_never_changes(self):
        p = rules.plan({"mode": "times", "times": [{"time": "08:00", "theme": "lava"}]}, D(2026, 5, 1, 3, 0), HAVE)
        self.assertEqual((p.theme, p.next_time), ("lava", None))

    def test_same_theme_twice_is_not_a_change(self):
        s = {"mode": "times", "times": [{"time": "06:00", "theme": "lava"}, {"time": "12:00", "theme": "lava"},
                                        {"time": "20:00", "theme": "aqua"}]}
        p = rules.plan(s, D(2026, 5, 1, 7, 0), HAVE)
        self.assertEqual((p.theme, p.next_time, p.next_theme), ("lava", D(2026, 5, 1, 20, 0), "aqua"))

    def test_missing_theme_rows_are_passed_over(self):
        s = {"mode": "times", "times": [{"time": "08:00", "theme": "glacial"}, {"time": "12:00", "theme": "gone"},
                                        {"time": "19:00", "theme": "nightmare"}]}
        p = rules.plan(s, D(2026, 12, 29, 13, 0), HAVE)               # the 12:00 theme is not installed: 08:00's holds
        self.assertEqual((p.theme, p.next_theme), ("glacial", "nightmare"))
        self.assertEqual(rules.plan(s, D(2026, 12, 29, 13, 0), ["lava"]), rules.NOTHING)
        self.assertEqual(rules.plan(s, D(2026, 12, 29, 13, 0), []), rules.NOTHING)

    def test_rows_in_any_order_and_untidy(self):
        s = {"mode": "times", "times": [{"time": "19.00", "theme": "nightmare"}, {"time": "8", "theme": "glacial"},
                                        {"time": "25:00", "theme": "lava"}, {"time": "09:00"}, "rubbish"]}
        self.assertEqual(rules.clean(s)["times"], self.S["times"])

    def test_clocks_changing_cannot_break_it(self):
        # the last Sunday of March in Britain: 01:00 becomes 02:00, so 01:30 never happens on the clock.
        # The rule only ever asks "what does the clock say now?", so at 02:00 the 01:30 row is simply in force.
        s = {"mode": "times", "times": [{"time": "01:30", "theme": "lava"}, {"time": "22:00", "theme": "aqua"}]}
        self.assertEqual(rules.plan(s, D(2026, 3, 29, 0, 59), HAVE).theme, "aqua")
        self.assertEqual(rules.plan(s, D(2026, 3, 29, 2, 0), HAVE).theme, "lava")
        # the last Sunday of October: 01:30 comes round twice; both times the answer is the same
        self.assertEqual(rules.plan(s, D(2026, 10, 25, 1, 30), HAVE).theme, "lava")

    def test_off(self):
        self.assertEqual(rules.plan({"mode": "off"}, D(2026, 1, 1), HAVE), rules.NOTHING)
        self.assertEqual(rules.plan(None, D(2026, 1, 1), HAVE), rules.NOTHING)
        self.assertEqual(rules.plan({"mode": "sideways"}, D(2026, 1, 1), HAVE), rules.NOTHING)


class Daily(unittest.TestCase):
    S = {"mode": "daily", "daily": {"themes": ["glacial", "lava", "aqua"], "start": "2026-12-29"}}

    def test_rotation(self):
        want = ["glacial", "lava", "aqua", "glacial", "lava"]
        got = [rules.plan(self.S, D(2026, 12, 29, 9, 0) + dt.timedelta(days=i), HAVE).theme for i in range(5)]
        self.assertEqual(got, want)                                   # ...over the end of the year

    def test_changes_at_midnight(self):
        p = rules.plan(self.S, D(2026, 12, 29, 23, 59, 59), HAVE)
        self.assertEqual((p.theme, p.next_time, p.next_theme), ("glacial", D(2026, 12, 30, 0, 0), "lava"))
        self.assertEqual(rules.plan(self.S, D(2026, 12, 30, 0, 0), HAVE).theme, "lava")

    def test_before_the_start_date(self):
        self.assertEqual(rules.plan(self.S, D(2026, 12, 28, 9, 0), HAVE).theme, "aqua")

    def test_missing_themes_are_skipped(self):
        got = [rules.plan(self.S, D(2026, 12, 29, 9, 0) + dt.timedelta(days=i), ["glacial", "aqua"]).theme for i in range(4)]
        self.assertEqual(got, ["glacial", "aqua", "glacial", "aqua"])
        self.assertEqual(rules.plan(self.S, D(2026, 12, 29), ["nightmare"]), rules.NOTHING)

    def test_one_theme(self):
        p = rules.plan({"mode": "daily", "daily": {"themes": ["lava"]}}, D(2026, 12, 29), HAVE)
        self.assertEqual((p.theme, p.next_time), ("lava", None))

    def test_bad_start_date(self):
        s = rules.clean({"mode": "daily", "daily": {"themes": ["lava", "aqua"], "start": "yesterday"}})
        self.assertEqual(s["daily"]["start"], "")
        self.assertIn(rules.plan(s, D(2026, 12, 29), HAVE).theme, ("lava", "aqua"))


class Sun(unittest.TestCase):
    """Sunrise and sunset against published times (to the minute, from almanacs): within three minutes."""

    def check(self, place, day, hours, rise, sset):
        lat, lon = place
        a, b, polar = rules.sun_times(day, lat, lon)
        self.assertIsNone(polar)
        local = fixed(hours)
        near(self, local(a), D.combine(day, dt.time(*rise)))
        near(self, local(b), D.combine(day, dt.time(*sset)))

    def test_london_midsummer(self):                                  # British Summer Time, UTC+1
        self.check((51.5074, -0.1278), dt.date(2026, 6, 21), 1, (4, 43), (21, 21))

    def test_london_midwinter(self):                                  # Greenwich Mean Time
        self.check((51.5074, -0.1278), dt.date(2026, 12, 21), 0, (8, 4), (15, 53))

    def test_new_york_equinox(self):                                  # Eastern Daylight Time, UTC-4
        self.check((40.7128, -74.0060), dt.date(2026, 3, 20), -4, (6, 59), (19, 8))

    def test_sydney_midsummer(self):                                  # Australian Eastern Daylight Time, UTC+11:
        self.check((-33.8688, 151.2093), dt.date(2026, 12, 21), 11, (5, 41), (20, 5))     # sunrise is "yesterday" in UTC

    def test_equator_day_is_just_over_twelve_hours(self):
        a, b, _ = rules.sun_times(dt.date(2026, 3, 20), 0.0, 0.0)
        self.assertAlmostEqual((b - a).total_seconds() / 60, 12 * 60 + 7, delta=2)

    def test_polar_night_and_midnight_sun(self):
        self.assertEqual(rules.sun_times(dt.date(2026, 12, 21), 69.65, 18.96), (None, None, "night"))     # Tromsø
        self.assertEqual(rules.sun_times(dt.date(2026, 6, 21), 69.65, 18.96), (None, None, "day"))

    def test_os_local_is_windows_own_conversion(self):
        for utc in (D(2026, 1, 15, 12, 0), D(2026, 7, 15, 12, 0)):    # winter and summer: whatever the rules are here
            want = D.fromtimestamp(utc.replace(tzinfo=dt.timezone.utc).timestamp())
            self.assertEqual(rules.os_local(utc), want)

    S = {"mode": "sun", "sun": {"day": "glacial", "night": "nightmare", "lat": 51.5074, "lon": -0.1278}}

    def test_day_and_night(self):
        gmt = fixed(0)
        p = rules.plan(self.S, D(2026, 12, 21, 12, 0), HAVE, gmt)
        self.assertEqual((p.theme, p.next_theme), ("glacial", "nightmare"))
        near(self, p.next_time, D(2026, 12, 21, 15, 53))
        p = rules.plan(self.S, D(2026, 12, 21, 18, 0), HAVE, gmt)
        self.assertEqual((p.theme, p.next_theme), ("nightmare", "glacial"))
        near(self, p.next_time, D(2026, 12, 22, 8, 4))                # tomorrow's sunrise

    def test_after_midnight_it_is_still_night(self):
        p = rules.plan(self.S, D(2026, 12, 22, 0, 30), HAVE, fixed(0))
        self.assertEqual(p.theme, "nightmare")
        near(self, p.next_time, D(2026, 12, 22, 8, 4))

    def test_summer_time_moves_the_clock_times_not_the_sun(self):
        # the same instant, read on a clock an hour ahead: sunset is at 21:21 by that clock, not 20:21
        p = rules.plan(self.S, D(2026, 6, 21, 21, 0), HAVE, fixed(1))
        self.assertEqual(p.theme, "glacial")
        near(self, p.next_time, D(2026, 6, 21, 21, 21))
        p = rules.plan(self.S, D(2026, 6, 21, 21, 0), HAVE, fixed(0))  # a clock left on GMT: the sun set at 20:21
        self.assertEqual(p.theme, "nightmare")

    def test_far_side_of_the_world(self):                             # Sydney: local sunrise falls on the day before in UTC
        s = {"mode": "sun", "sun": {"day": "lava", "night": "aqua", "lat": -33.8688, "lon": 151.2093}}
        aedt = fixed(11)
        self.assertEqual(rules.plan(s, D(2026, 12, 21, 5, 30), HAVE, aedt).theme, "aqua")
        self.assertEqual(rules.plan(s, D(2026, 12, 21, 5, 50), HAVE, aedt).theme, "lava")
        self.assertEqual(rules.plan(s, D(2026, 12, 21, 20, 15), HAVE, aedt).theme, "aqua")

    def test_polar_night_waits_for_the_sun_to_come_back(self):
        s = {"mode": "sun", "sun": {"day": "glacial", "night": "nightmare", "lat": 69.65, "lon": 18.96}}
        p = rules.plan(s, D(2026, 12, 21, 12, 0), HAVE, fixed(1))
        self.assertEqual((p.theme, p.next_theme), ("nightmare", "glacial"))
        self.assertEqual((p.next_time.year, p.next_time.month), (2027, 1))     # mid-January in Tromsø
        p = rules.plan(s, D(2026, 6, 21, 0, 0), HAVE, fixed(2))
        self.assertEqual(p.theme, "glacial")                           # the midnight sun: day at midnight

    def test_missing_themes(self):
        p = rules.plan(self.S, D(2026, 12, 21, 12, 0), ["nightmare"], fixed(0))     # the day theme has gone
        self.assertEqual((p.theme, p.next_theme), (None, "nightmare"))
        p = rules.plan(self.S, D(2026, 12, 21, 18, 0), ["nightmare"], fixed(0))
        self.assertEqual((p.theme, p.next_time), ("nightmare", None))
        self.assertEqual(rules.plan(self.S, D(2026, 12, 21, 12, 0), [], fixed(0))[:3], (None, None, None))

    def test_no_place(self):
        s = {"mode": "sun", "sun": {"day": "glacial", "night": "nightmare", "lat": "ninety-one", "lon": 0}}
        self.assertEqual(rules.plan(s, D(2026, 12, 21, 12, 0), HAVE), rules.NOTHING)
        self.assertIn("latitude", rules.problems(s))
        self.assertIsNone(rules.parse_number("91", -90, 90))
        self.assertEqual(rules.parse_number("51,5", -90, 90), 51.5)

    def test_every_city_has_a_sunrise_today(self):
        for name, lat, lon in rules.CITIES:
            a, b, polar = rules.sun_times(dt.date(2026, 12, 29), lat, lon)
            self.assertIsNone(polar, name)
            self.assertLess(a, b, name)


class Decide(unittest.TestCase):
    def test_table(self):
        d = rules.decide
        self.assertEqual(d("lava", "aqua", None), "apply")
        self.assertEqual(d("lava", "lava", None), "mark")              # starting up with the right theme showing
        self.assertEqual(d("lava", "aqua", "lava"), "wait")            # chosen by hand since: left alone
        self.assertEqual(d(None, "aqua", None), "wait")                # nothing usable in the schedule
        self.assertEqual(d("lava", "aqua", None, paused=True), "wait")
        self.assertEqual(d("lava", "aqua", None, busy=True), "retry")
        self.assertEqual(d("lava", "aqua", None, full_screen=True), "postpone")
        self.assertEqual(d("lava", "aqua", None, busy=True, full_screen=True), "retry")
        self.assertEqual(d("lava", "lava", None, full_screen=True), "mark")

    def test_problems_and_words(self):
        self.assertEqual(rules.problems({"mode": "off"}), "")
        self.assertIn("at least one time", rules.problems({"mode": "times"}))
        self.assertIn("Tick", rules.problems({"mode": "daily"}))
        self.assertIn("day and a theme for the night", rules.problems({"mode": "sun", "sun": {"lat": 1, "lon": 1}}))
        names = {"glacial": "Glacial", "nightmare": "Nightmare"}
        words = rules.describe(Times.S, D(2026, 12, 29, 12, 0), HAVE, names)
        self.assertEqual(words, "Now: Glacial (08:00). Next: Nightmare at 19:00.")
        words = rules.describe(Times.S, D(2026, 12, 29, 20, 0), HAVE, names)
        self.assertEqual(words, "Now: Nightmare (19:00). Next: Glacial at 08:00 tomorrow.")
        self.assertTrue(rules.describe(dict(Times.S, paused=True), D(2026, 12, 29, 12), HAVE, names).startswith("Paused."))
        self.assertIn("nothing will change", rules.describe(Times.S, D(2026, 12, 29, 12), [], names))
        self.assertEqual(rules.describe({}, D(2026, 12, 29, 12), HAVE), "The schedule is off.")


# ====================================================================== settings, parts, the shortcut, the icon
class Settings(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(TMP, f"s-{time.monotonic_ns()}.json")

    def test_shares_the_file_with_the_ai_settings(self):
        ai = ai_engine.Settings(self.path)
        ai.engine = "openai"
        ai.set_model("openai", "some-model")
        s = app_settings.AppSettings(self.path)
        self.assertEqual((s.keep_in_tray, s.current_theme, s.last_parts, s.schedule["mode"]), (False, "", [], "off"))
        s.keep_in_tray = True
        s.current_theme = "glacial"
        s.last_parts = ["WindowBlinds", "DeskScapes"]
        s.schedule = Times.S
        data = json.load(open(self.path, encoding="utf-8"))
        self.assertEqual(data["engine"], "openai")                     # the AI engine's values are untouched
        self.assertEqual(data["services"]["openai"]["model"], "some-model")
        self.assertEqual(data["app"]["current_theme"], "glacial")
        ai.engine = "claude"                                           # ...and the AI side leaves ours alone
        again = app_settings.AppSettings(self.path)
        self.assertEqual((again.keep_in_tray, again.last_parts), (True, ["WindowBlinds", "DeskScapes"]))
        self.assertEqual(again.schedule["times"], Times.S["times"])

    def test_default_path_is_the_test_file(self):
        self.assertEqual(str(app_settings.AppSettings().path), os.environ["THEME_MANIA_SETTINGS"])

    def test_log(self):
        s = app_settings.AppSettings(self.path)
        s.log("Glacial applied (schedule, 08:00)", D(2026, 12, 29, 8, 0, 3))
        s.log("Nightmare applied (schedule, 19:00)", D(2026, 12, 29, 19, 0, 2))
        self.assertEqual(s.log_tail(1), ["2026-12-29 19:00:02  Nightmare applied (schedule, 19:00)"])
        self.assertEqual(os.path.dirname(str(s.log_path)), TMP)

    def test_choose_parts(self):
        ready = ["WindowBlinds", "DeskScapes", "Icons", "Sounds"]
        self.assertEqual(app_features.choose_parts(ready, []), (ready, []))
        self.assertEqual(app_features.choose_parts(ready, ["Sounds", "CursorFX", "WindowBlinds"]),
                         (["WindowBlinds", "Sounds"], []))             # CursorFX is not ready now: left out
        self.assertEqual(app_features.choose_parts(ready, [], admin=False),
                         (["WindowBlinds", "DeskScapes", "Sounds"], ["Icons"]))
        self.assertEqual(app_features.choose_parts([], ["Sounds"]), ([], []))


class Autostart(unittest.TestCase):
    def test_shortcut_in_a_temporary_folder(self):
        folder = os.path.join(TMP, "Startup")
        self.assertEqual(autostart.startup_folder(), folder)           # the real Startup folder is never used here
        self.assertFalse(autostart.is_enabled())
        target = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "notepad.exe")
        path = autostart.set_start_with_windows(True, target=target, arguments="--tray", icon="")
        self.assertEqual(path, os.path.join(folder, "Theme Mania.lnk"))
        self.assertTrue(autostart.is_enabled())
        got = autostart.read_shortcut(path)
        self.assertEqual(got["target"].lower(), target.lower())
        self.assertEqual(got["arguments"], "--tray")
        autostart.set_start_with_windows(True, target=target, arguments="--tray", icon="")      # again: replaced, no error
        self.assertEqual(os.listdir(folder), ["Theme Mania.lnk"])
        autostart.set_start_with_windows(False)
        self.assertFalse(autostart.is_enabled())
        autostart.set_start_with_windows(False)                        # removing what is not there is not an error

    def test_what_it_would_start(self):
        program, args, _icon = autostart.launch_command()
        self.assertTrue(os.path.isfile(program))
        self.assertTrue(args.endswith("--tray"))
        self.assertIn("theme_mania.py", args)                          # run from the library: python + the script


class Tray(unittest.TestCase):
    def test_structure_size(self):
        want = 976 if ctypes.sizeof(ctypes.c_void_p) == 8 else 956     # what Windows expects of NOTIFYICONDATAW
        self.assertEqual(ctypes.sizeof(tray.NOTIFYICONDATAW), want)

    def test_full_screen_states(self):
        self.assertEqual([tray.screen_is_busy(s) for s in range(8)],
                         [False, False, True, True, True, False, False, False])
        self.assertIn(tray.notification_state(), range(8))             # the real question can be asked

    def test_balloon_and_tip_without_showing_anything(self):
        icon = tray.TrayIcon(None, "Theme Mania", lambda: [], lambda k: None)
        sent = []

        def note(action, data):
            d = data._obj
            sent.append((action, d.uFlags, d.szInfoTitle, d.szInfo, d.dwInfoFlags, d.szTip))
            return 1
        icon._notify = note
        self.assertFalse(icon.balloon("Theme Mania", "nothing"))        # no window yet: nothing is sent
        icon.hwnd = 1
        self.assertTrue(icon.balloon("Theme Mania", "Glacial has been applied."))
        self.assertTrue(icon.balloon("Theme Mania", "x" * 400, warning=True))
        self.assertTrue(icon.set_tip("Theme Mania: Glacial"))
        self.assertEqual(sent[0][:5], (tray.NIM_MODIFY, tray.NIF_INFO, "Theme Mania", "Glacial has been applied.", tray.NIIF_INFO))
        self.assertEqual((len(sent[1][3]), sent[1][4]), (255, tray.NIIF_WARNING))
        self.assertEqual((sent[2][1], sent[2][5]), (tray.NIF_TIP, "Theme Mania: Glacial"))


# ====================================================================== the longer list of parts
ALL_ROWS = [  # as Setup-Theme.ps1 -Check gives them, in its order: (part, label, installed, ready, note)
    ("WindowBlinds", "Window skin (WindowBlinds)", True, True, ""),
    ("Accent", "Windows accent colours", True, True, ""),
    ("DeskScapes", "Animated backdrop (DeskScapes)", True, True, ""),
    ("CursorFX", "Cursor (CursorFX)", True, True, ""),
    ("Fences", "Desktop fences (Fences)", True, True, "Explorer restarts briefly"),
    ("Icons", "Icons", True, True, "Explorer restarts briefly"),
    ("Sounds", "Sound scheme", True, True, ""),
    ("Terminal", "Windows Terminal", True, True, ""),
    ("Steam", "Steam (Millennium)", True, False, "Install the Millennium add-on"),
    ("RetroMania", "Retro Mania", False, False, "Install Retro Mania and start it once"),
    ("SystemMania", "System Mania", False, False, "Install System Mania"),
    ("Edge", "Microsoft Edge", True, True, "Edge restarts to load the theme"),
    ("Opus", "Directory Opus", True, True, "Colours only: your fonts and layout stay"),
    ("Chrome", "Google Chrome", True, True, "Chrome only takes a theme by hand: you get the steps"),
    ("Firefox", "Mozilla Firefox", False, False, "Install Mozilla Firefox"),
    ("VSCode", "Visual Studio Code", True, True, ""),
    ("NotepadPP", "Notepad++", True, True, ""),
    ("LockScreen", "Lock screen picture", True, True, "Takes the place of the lock screen picture"),
    ("Screensaver", "Screensaver (backdrop video)", True, True, "")]

BY_HAND_LOG = """Glacial setup
Theme build: D:\\Themes\\build\\glacial

== Chrome
leave Chrome alone: it only takes an unpacked theme by hand

================ Summary ================

Part         Status  Note
----         ------  ----
WindowBlinds done    skin loaded
DeskScapes   done    backdrop set on every screen
Chrome       by hand theme folder ready; field colours add-on ready - load by hand (see below) (changed files were
                     copied first to backups\\app_themes_2026-12-29_120000)
NotepadPP    by hand theme file copied; Notepad++ is open, so the theme is not selected yet
Steam        skipped Steam is open


Still to do by hand:
  1. Chrome: open chrome://extensions, turn on Developer mode (top right), click Load unpacked and choose
C:\\Users\\Public\\Documents\\Theme Mania\\chrome\\glacial
(if another Theme Mania theme is listed there, remove it first; keep that folder)
  2. Chrome: to keep text in web page fields readable, load C:\\Users\\Public\\Documents\\Theme Mania\\browser_fields the same way (once; it is the same for every theme).
  3. Notepad++ is open, so its settings were left alone (nothing of yours was closed or changed). Either close it yourself and run  Setup-Theme.ps1 -Theme glacial -Only NotepadPP  again, or pick the theme by hand - Settings > Style Configurator > Select theme: Glacial.

Good to know:
  - Start11: its Start menu colours are set by the WindowBlinds part.

Log and backups: D:\\Themes\\backups\\setup_glacial_2026-12-29_120000
""".replace("\\\\", "\\")

FAILED_LOG = """================ Summary ================

Part         Status  Note
----         ------  ----
WindowBlinds done    skin loaded
Icons        FAILED  Access is denied
Edge         failed  Edge would not close

Nothing to do by hand.
"""


PROMPT_NOTE = ("Prompt line not set for Windows PowerShell and PowerShell 7: PowerShell there does not load profiles (its "
               "execution policy blocks scripts). To allow your own scripts, run this once in PowerShell, then apply the "
               "theme again:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned")
PROMPT_LOG = """================ Summary ================

Part         Status  Note
----         ------  ----
WindowBlinds done    skin loaded
Terminal     done    colour scheme set; prompt line not set (see Good to know)

Nothing to do by hand.

Good to know:
  - """ + PROMPT_NOTE + """

Log and backups: D:\\Themes\\backups\\setup_glacial_2026-12-29_120000
"""


class Prompt(unittest.TestCase):
    """The coloured prompt line and the Windows setting it needs: said, never changed."""

    def test_the_log_says_where_it_was_left_out(self):
        import prompt_ui
        import result_ui
        o = result_ui.read_log(PROMPT_LOG)
        self.assertEqual(o.prompt_blocked, "Windows PowerShell and PowerShell 7")
        self.assertEqual((o.failed, o.by_hand, o.steps), ([], [], []))
        self.assertEqual(result_ui.read_log(BY_HAND_LOG).prompt_blocked, "")
        self.assertEqual(result_ui.read_log(FAILED_LOG).prompt_blocked, "")
        self.assertEqual(prompt_ui.blocked_in_log(PROMPT_LOG.replace(" and PowerShell 7", "")), "Windows PowerShell")
        words, good = result_ui.headline("Glacial", True, o, [])
        self.assertTrue(good)                                # a skipped prompt line is not a failure

    def test_the_command_is_the_script_s_own(self):
        import prompt_ui
        self.assertEqual(prompt_ui.COMMAND, "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned")
        self.assertTrue(PROMPT_NOTE.endswith(prompt_ui.COMMAND))
        script = open(os.path.join(os.path.dirname(HERE), "Setup-Theme.ps1"), encoding="utf-8-sig").read()
        self.assertIn(prompt_ui.COMMAND, script)
        self.assertIn("Prompt line not set for $(", script)   # the words blocked_in_log looks for
        self.assertIn("-NotePropertyName promptBlocked", script)

    def test_the_words(self):
        import prompt_ui
        for after in (False, True):
            before, end = prompt_ui.words("Windows PowerShell", after)
            said = " ".join(before + end)
            for want in ("Windows PowerShell", "RemoteSigned", "downloaded from the internet", "start-up script",
                         "Theme Mania does not change this for you", "run this once"):
                self.assertIn(want, said)
            self.assertIn("press Apply again" if after else "press Refresh", said)
            self.assertIn("colours were applied" if after else "colours work as they are", said)

    def test_the_app_never_runs_the_command(self):
        """Nothing in the app sets the execution policy: the command is only ever text in prompt_ui.py."""
        for name in os.listdir(HERE):
            if name.endswith(".py") and not name.startswith("test_"):
                code = open(os.path.join(HERE, name), encoding="utf-8").read()
                if name == "prompt_ui.py":
                    self.assertEqual(code.count("Set-ExecutionPolicy"), 1)
                    self.assertNotIn("subprocess", code)
                else:
                    self.assertNotIn("Set-ExecutionPolicy", code, name)


class Parts(unittest.TestCase):
    def test_by_hand_is_read_as_such(self):
        import result_ui
        o = result_ui.read_log(BY_HAND_LOG)
        self.assertEqual([(p, s) for p, s, _n in o.results], [("WindowBlinds", "done"), ("DeskScapes", "done"),
                         ("Chrome", "by hand"), ("NotepadPP", "by hand"), ("Steam", "skipped")])
        self.assertEqual((o.failed, o.by_hand), ([], ["Chrome", "NotepadPP"]))
        self.assertTrue(o.results[2][2].endswith("app_themes_2026-12-29_120000)"))     # the note the table wrapped
        self.assertEqual(len(o.steps), 3)
        self.assertEqual(o.steps[0].count("\n"), 2)                   # a step of three lines stays three lines
        self.assertIn("chrome\\glacial", o.steps[0])
        self.assertTrue(o.steps[2].endswith("Select theme: Glacial."))
        self.assertEqual(result_ui.headline("Glacial", True, o), ("Glacial has been applied. 3 things are left for you to do.", True))
        self.assertTrue(result_ui.steps_text(o.steps).startswith("1. Chrome: open chrome://extensions"))

    def test_failures_and_nothing(self):
        import result_ui
        o = result_ui.read_log(FAILED_LOG)
        self.assertEqual((o.failed, o.by_hand, o.steps), (["Icons", "Edge"], [], []))
        self.assertEqual(result_ui.headline("Lava", True, o), ("Lava finished with problems.", False))
        none = result_ui.read_log("no summary at all\n")
        self.assertEqual((none.results, none.steps), ([], []))
        self.assertEqual(result_ui.headline("Lava", True, none), ("Lava has been applied.", True))
        self.assertEqual(result_ui.headline("Lava", True, none, ["sounds"])[1], False)
        self.assertEqual(result_ui.headline("Lava", False, none)[1], False)

    def test_a_file_two_parts_share_is_downloaded_once(self):
        import theme_mania as tm
        video = dict(kind="file", what="backdrop", size=93_613_822, dest="backdrop\\Zz.mp4", sha256="x", tag="theme-files", parts=[])
        sounds = dict(kind="zip", what="sounds", size=5_000_000, dest="sounds", sha256="y", tag="theme-files", parts=[])
        real = tm.THEME_FILES
        tm.THEME_FILES = {"zz-not-here": {"DeskScapes": [video], "Sounds": [sounds], "Screensaver": [dict(video)]}}
        try:
            theme = {"slug": "zz-not-here", "name": "Zz"}
            self.assertEqual(len(tm.files_to_download(theme, "DeskScapes")), 1)
            self.assertEqual(len(tm.files_to_download(theme, "Screensaver")), 1)
            got = tm.downloads_for(theme, ["WindowBlinds", "DeskScapes", "Sounds", "Screensaver"])
            self.assertEqual([(i["dest"], users) for i, users in got],
                             [("backdrop\\Zz.mp4", ["DeskScapes", "Screensaver"]), ("sounds", ["Sounds"])])
            self.assertEqual(sum(i["size"] for i, _u in got), 98_613_822)     # the video counted once
            self.assertEqual([u for _i, u in tm.downloads_for(theme, ["Screensaver"])], [["Screensaver"]])
            self.assertEqual(tm.downloads_for(theme, ["WindowBlinds", "LockScreen"]), [])
            self.assertEqual(tm.downloads_for({"slug": "another"}, ["DeskScapes"]), [])
        finally:
            tm.THEME_FILES = real
        self.assertIn("Screensaver", tm.ESSENTIAL)                     # no video: the screensaver is not applied
        self.assertEqual(set(tm.PART_ORDER), {r[0] for r in ALL_ROWS})

    def test_monitors_setting(self):
        s = app_settings.AppSettings(os.path.join(TMP, f"m-{time.monotonic_ns()}.json"))
        self.assertEqual(s.monitors, "all")
        s.monitors = "primary"
        self.assertEqual(s.monitors, "primary")
        s.monitors = "sideways"
        self.assertEqual(s.monitors, "all")


# ====================================================================== the preview's pieces
def glacial():
    return json.load(open(os.path.join(LIB, "build", "glacial", "theme.json"), encoding="utf-8"))


def packaged_copy(dest, slug="glacial", still=True, source=True, icons=True):
    """A library folder as the installed app has it before anything is downloaded: theme.json, the theme's
    definition, its system icons and one still; no video, no artwork, no cursor pictures."""
    t = json.load(open(os.path.join(LIB, "build", slug, "theme.json"), encoding="utf-8"))
    b = os.path.join(dest, "build", slug)
    os.makedirs(os.path.join(b, "backdrop"), exist_ok=True)
    json.dump(t, open(os.path.join(b, "theme.json"), "w", encoding="utf-8"))
    if source:
        os.makedirs(os.path.join(dest, "themes", slug), exist_ok=True)
        shutil.copy2(os.path.join(LIB, "themes", slug, "theme.py"), os.path.join(dest, "themes", slug, "theme.py"))
    if still:
        name = os.path.basename(preview_ui.backdrop_still(t, LIB))
        shutil.copy2(os.path.join(LIB, "build", slug, "backdrop", name), os.path.join(b, "backdrop", name))
    if icons:
        shutil.copytree(os.path.join(LIB, "build", slug, "icons", "out", "system"), os.path.join(b, "icons", "out", "system"))
    files = {slug: {"DeskScapes": [dict(kind="file", what="backdrop", size=93_613_822, dest="backdrop\\x.mp4")]}}
    return t, files


class PreviewParts(unittest.TestCase):
    def test_palette_is_the_themes_own(self):
        p = preview_ui.theme_palette(glacial(), LIB)
        self.assertEqual(p["GREEN"], (86, 206, 246))                   # themes\glacial\theme.py
        self.assertEqual(p["GRAD_END"], (28, 76, 196))
        self.assertEqual(p["TEXT_ON_RED"], (10, 24, 44))
        self.assertEqual(p["TINT_EDGE"], 34)
        self.assertTrue(all(k in p for k in preview_ui.PALETTE_NAMES))

    def test_palette_without_the_definition(self):
        p = preview_ui.theme_palette(glacial(), os.path.join(TMP, "nowhere"))
        self.assertEqual(p["BG_1"], (12, 19, 29))                      # from theme.json's own colours
        self.assertEqual(p["GREEN"], (86, 206, 246))
        self.assertEqual(p["GRAD_END"], (28, 76, 196))                 # the middle accent shade
        self.assertTrue(all(k in p for k in preview_ui.PALETTE_NAMES))
        bare = preview_ui.palette_from_ui({"slug": "x"})               # not even colours: still a whole palette
        self.assertTrue(all(k in bare for k in preview_ui.PALETTE_NAMES))

    def test_everything_here(self):
        parts = preview_ui.find_parts(glacial(), LIB, {})
        self.assertTrue(parts["video"].endswith("Glacial Backdrop.mp4"))
        self.assertTrue(parts["still"].endswith("still_0300.png"))     # the one theme.py names
        self.assertTrue(parts["emblem"].endswith(os.path.join("200", "start", "startbutton_normal.png")))
        self.assertIn("folder", parts["icons"])
        self.assertEqual(parts["missing"], [])
        self.assertEqual(preview_ui.backdrop_note(parts, "ffmpeg.exe"), "playing")
        self.assertIn("ffmpeg", preview_ui.backdrop_note(parts, None))

    def test_not_downloaded_yet(self):
        lib = os.path.join(TMP, f"lib-{time.monotonic_ns()}")
        t, files = packaged_copy(lib)
        parts = preview_ui.find_parts(t, lib, files)
        self.assertIsNone(parts["video"])
        self.assertEqual(parts["video_mb"], 94)
        self.assertTrue(os.path.isfile(parts["still"]))
        self.assertEqual(parts["missing"], ["its Start button", "its cursors"])
        note = preview_ui.backdrop_note(parts, "ffmpeg.exe")
        self.assertIn("has not been downloaded yet (94 MB;", note)
        self.assertIn("still picture", note)
        empty = os.path.join(TMP, f"lib-{time.monotonic_ns()}")
        t, files = packaged_copy(empty, still=False, source=False, icons=False)
        parts = preview_ui.find_parts(t, empty, files)
        self.assertEqual((parts["video"], parts["still"], parts["icons"]), (None, None, {}))
        self.assertIn("colours stand in", preview_ui.backdrop_note(parts, None))

    def test_pictures(self):
        im = preview_ui.fit(Image.new("RGB", (400, 400)), (832, 468))
        self.assertEqual(im.size, (832, 468))
        folder = os.path.join(LIB, "build", "glacial", "icons", "out", "system", "folder.ico")
        self.assertEqual(preview_ui.icon_image(folder, 27).size, (27, 27))
        row, arrow = preview_ui.cursor_row(os.path.join(LIB, "build", "glacial", "cursors", "preview_1x.png"))
        self.assertEqual(row.size, (1260, 84))
        self.assertIsNotNone(arrow)
        self.assertEqual(arrow.getpixel((0, arrow.height - 1))[3], 0)   # the ground round the arrow is clear

    def test_frames_loop(self):
        ffmpeg = theme_maker.find_ffmpeg()
        video = preview_ui.find_parts(glacial(), LIB, {})["video"]
        if not ffmpeg or not video:
            self.skipTest("ffmpeg or the Glacial backdrop video is not on this PC")
        out = preview_ui.cache_folder(video, (320, 180), os.path.join(TMP, "frames"))
        frames = preview_ui.extract_frames(ffmpeg, video, out, (320, 180), seconds=2, fps=6, fade=3)
        self.assertEqual(len(frames), 12)
        self.assertEqual(Image.open(frames[0]).size, (320, 180))
        self.assertEqual(len([f for f in os.listdir(out) if f.endswith(".jpg")]), 12)     # the blended extras are gone
        stamp = os.path.getmtime(frames[0])
        self.assertEqual(preview_ui.extract_frames(ffmpeg, video, out, (320, 180), seconds=2, fps=6, fade=3), frames)
        self.assertEqual(os.path.getmtime(frames[0]), stamp)           # used again, not made again
        with self.assertRaises(OSError):
            preview_ui.extract_frames(ffmpeg, os.path.join(TMP, "settings.json"), out + "x", (320, 180), seconds=1, fps=2)


# ====================================================================== the windows, driven without a human
def canvas_items(cv):
    """every item on a canvas, as plain values, to compare two drawings"""
    out = []
    for i in cv.find_all():
        kind = cv.type(i)
        row = [kind, [round(v, 3) for v in cv.coords(i)]]
        for opt in ("fill", "outline", "text", "font", "anchor", "image"):
            try:
                row.append(str(cv.itemcget(i, opt)))
            except Exception:  # noqa: BLE001
                row.append(None)
        out.append(row)
    return out


def drive_mock(d, base):
    """The shared drawing gives, at the wizard's size, exactly what creator_ui.draw_mock drew before it moved."""
    import tkinter as tk
    from PIL import ImageTk
    import creator_ui
    print("The shared mock desktop")
    olds = sorted(glob.glob(os.path.join(LIB, "backups", "app_features_*", "creator_ui.py")))
    p = theme_maker.expand(theme_maker.DEFAULT_SEEDS)
    new_cv = tk.Canvas(d.root, width=470, height=304)
    if olds:
        src = open(olds[0], encoding="utf-8").read()
        a, b = src.index("def draw_mock("), src.index("# ====================================================================== the moving preview")
        space = dict(_maker=lambda: theme_maker, ui_kit=base.ui_kit, MOCK=(470, 304))
        exec(src[a:b], space)                                # noqa: S102  (our own earlier code, from the backup)
        old_cv = tk.Canvas(d.root, width=470, height=304)
        photo = ImageTk.PhotoImage(Image.new("RGB", (470, 304), (20, 40, 60)), master=d.root)
        for backdrop in (None, photo):
            space["draw_mock"](old_cv, p, (470, 304), backdrop)
            creator_ui.draw_mock(new_cv, p, (470, 304), backdrop)
            base.check(canvas_items(old_cv) == canvas_items(new_cv),
                       f"the wizard's mock desktop is drawn exactly as before ({len(new_cv.find_all())} items, "
                       f"{'with a picture' if backdrop else 'no picture'})")
    else:
        print("  (no backup of creator_ui.py to compare with: skipped)")
    creator_ui.draw_mock(new_cv, p, (470, 304))
    plain = len(new_cv.find_all())
    sz = mock_desktop.sizes((832, 468))
    base.check(sz["desk_slots"] == 5 and mock_desktop.sizes((470, 304))["desk_slots"] == 0,
               "a 16:9 canvas has room for desktop icons; the wizard's does not")
    pic = ImageTk.PhotoImage(Image.new("RGBA", (sz["task_icon"],) * 2, (200, 0, 0, 255)), master=d.root)
    big = tk.Canvas(d.root, width=832, height=468)
    mock_desktop.draw(big, p, (832, 468), None, emblem=pic, task_icons=[pic] * 6, desk_icons=[(pic, "One"), (pic, "Two")],
                      pointer=pic, title="Glacial")
    kinds = [big.type(i) for i in big.find_all()]
    base.check(kinds.count("image") == 1 + 6 + 2 + 1 and kinds.count("oval") == 0,
               "with a theme's pieces: its Start button, six taskbar icons, two desktop icons and its pointer")
    base.check(len(big.find_all()) > plain, "…on top of the same drawing")


def wait_for(d, cond, what, timeout=60):
    end = time.time() + timeout
    while not cond():
        if time.time() > end:
            raise AssertionError("timed out waiting for: " + what)
        d.spin(0.05)


def drive_preview(d, base):
    print("Preview…")
    cache = os.path.join(TMP, "preview_cache")
    asked = []
    t = glacial()
    ffmpeg = theme_maker.find_ffmpeg()
    w = preview_ui.PreviewWindow(d.root, base.colours_of("glacial"), t, on_apply=lambda: asked.append("apply"), lib=LIB,
                                 theme_files={}, cache=cache).show()
    d.shot(w.win, "10_preview_loading")
    wait_for(d, lambda: w.parts is not None, "the theme's files")
    base.check(w.palette["GREEN"] == (86, 206, 246), "the mock desktop is in the theme's own colours")
    base.check("emblem" in w.keep and "pointer" in w.keep and len(w.keep["task"]) == 4 and len(w.keep["desk"]) == 5,
               "…with its Start button, its pointer, four taskbar icons and five desktop icons")
    base.check(bool(w.cursor_strip.cget("image")) and bool(w.icon_strip.cget("image")), "the cursors and the icon strip are shown")
    if ffmpeg and w.parts["video"]:
        wait_for(d, lambda: w.frames, "the backdrop's frames", 180)
        base.check(len(w.frames) == preview_ui.SECONDS * preview_ui.FPS, f"the backdrop plays: {len(w.frames)} frames")
        first = w.frame_no
        d.spin(1.0)
        base.check(w.frame_no > first + 5, f"…and moves ({w.frame_no - first} frames in a second)")
        base.check("playing" in base.text_of(w.note), "…and the window says so")
    else:
        print("  (no ffmpeg or no video here: the still picture is shown)")
    d.settle(w)
    d.shot(w.win, "11_preview_glacial_playing")
    base.check(base.text_of(w.apply_btn) == "Apply this theme" and base.text_of(w.close_btn) == "Close", "the buttons: Apply this theme, Close")
    win = w.win
    w.apply_btn.invoke()
    base.check(asked == ["apply"] and w.closed and not win.winfo_exists(), "Apply this theme closes the window and applies (a stand-in here)")

    # another theme, for its colours; closed with Close: nothing is applied
    for n, slug in ((12, "nightmare"), (13, "lava")):
        tj = os.path.join(LIB, "build", slug, "theme.json")
        if not os.path.exists(tj):
            continue
        w = preview_ui.PreviewWindow(d.root, base.colours_of(slug), json.load(open(tj, encoding="utf-8")),
                                     on_apply=lambda: asked.append("apply"), lib=LIB, ffmpeg=None).show()
        wait_for(d, lambda: w.parts is not None, "the theme's files")
        d.settle(w)
        d.shot(w.win, f"{n}_preview_{slug}_no_ffmpeg")
        if w.parts["video"]:
            base.check("ffmpeg" in base.text_of(w.note) and not w.frames, f"{slug} without ffmpeg: a still picture, and the reason")
        w.close_btn.invoke()
        base.check(w.closed and asked == ["apply"], "Close applies nothing")

    # as installed, before anything is downloaded: the still, no Start button or cursor pictures
    lib = os.path.join(TMP, "packaged")
    t, files = packaged_copy(lib)
    w = preview_ui.PreviewWindow(d.root, base.colours_of("glacial"), t, lib=lib, theme_files=files, cache=cache).show()
    wait_for(d, lambda: w.parts is not None, "the theme's files")
    d.settle(w)
    note = base.text_of(w.note)
    base.check("has not been downloaded yet (94 MB" in note and "its Start button" in note,
               "not downloaded yet: the window says the video is to come and what is not shown")
    base.check("backdrop" in w.keep and "emblem" not in w.keep and "pointer" not in w.keep and len(w.keep["task"]) == 4,
               "…and shows what is here: the still picture, the colours and the icons")
    base.check("not on this PC" in base.text_of(w.cursor_strip), "…with words where the cursors would be")
    base.check(w.palette["GRAD_END"] == (28, 76, 196), "…in the theme's real colours")
    d.shot(w.win, "14_preview_not_downloaded")
    w.close()

    # nothing but theme.json: the colours stand in for everything
    lib = os.path.join(TMP, "bare")
    t, files = packaged_copy(lib, still=False, source=False, icons=False)
    w = preview_ui.PreviewWindow(d.root, base.colours_of("glacial"), t, lib=lib, theme_files=files, cache=cache,
                                 can_apply=False).show()
    wait_for(d, lambda: w.parts is not None, "the theme's files")
    d.settle(w)
    base.check("colours stand in" in base.text_of(w.note) and "backdrop" not in w.keep, "with no files at all: the theme's colours alone")
    base.check("disabled" in w.apply_btn.state(), "while a theme is being applied, Apply this theme is switched off")
    d.shot(w.win, "15_preview_colours_only")
    w.close()

    # closing while ffmpeg is still working stops it
    if ffmpeg and glacial() and preview_ui.find_parts(glacial(), LIB, {})["video"]:
        w = preview_ui.PreviewWindow(d.root, base.colours_of("glacial"), glacial(), lib=LIB,
                                     cache=os.path.join(TMP, "cancelled_cache")).show()
        wait_for(d, lambda: w.parts is not None, "the theme's files")
        d.spin(0.3)
        w.close()
        d.spin(1.5)
        left = glob.glob(os.path.join(TMP, "cancelled_cache", "*", "done.txt"))
        base.check(w.cancel.is_set() and not left, "closing the window stops ffmpeg (no finished frames are left behind)")


def drive_schedule(d, base):
    import schedule_ui
    print("Schedule…")
    themes = [(t, n) for t, n in (("glacial", "Glacial"), ("nightmare", "Nightmare"), ("lava", "Lava"), ("aqua", "Aqua"),
                                  ("aurora", "Aurora"), ("carnival", "Carnival"), ("eclipse", "Eclipse"))]
    now = D(2026, 12, 29, 12, 0)
    saved = []
    w = schedule_ui.ScheduleWindow(d.root, base.colours_of("glacial"), themes, None, on_save=saved.append, now=now).show()
    d.settle(w)
    base.check(w.mode.get() == "off" and "disabled" in w.pause_box.state(), "a new schedule is off")
    base.check(base.text_of(w.summary) == "The schedule is off.", "…and says so")
    d.shot(w.win, "20_schedule_off")

    w.mode.set("times")
    w.mode_changed()
    d.settle(w)
    base.check(len(w.rows) == 2 and w.rows[0]["time"].get() == "08:00", "at set times: starts with two rows, 08:00 and 19:00")
    base.check(base.text_of(w.summary) == "Now: Glacial (08:00). Next: Nightmare at 19:00.", "…and says what that means now")
    row = w.add_row("22:30", "lava")
    d.settle(w)
    base.check(len(w.rows) == 3 and "Lava at 19:00" not in base.text_of(w.summary), "Add a time adds a row")
    d.shot(w.win, "21_schedule_times")
    row["time"].set("25:00")
    base.check(w.save_clicked() is False and "is not a time" in base.text_of(w.problem) and not saved,
               "a time that is not a time is refused, in words")
    d.settle(w)
    d.shot(w.win, "22_schedule_bad_time")
    w.remove_row(row)
    for _ in range(10):
        w.add_row("10:00", "aqua")
    base.check(len(w.rows) == schedule_ui.MAX_ROWS and "disabled" in w.add_btn.state(), "no more than eight rows")
    for r in list(w.rows[2:]):
        w.remove_row(r)
    win = w.win
    base.check(w.save_clicked() is True and not win.winfo_exists(), "Save closes the window")
    base.check(saved[-1]["mode"] == "times" and saved[-1]["times"] == Times.S["times"], "…and hands over the schedule")

    # with the sun
    w = schedule_ui.ScheduleWindow(d.root, base.colours_of("nightmare"), themes, saved[-1], on_save=saved.append, now=now).show()
    base.check(w.mode.get() == "times" and [r["theme"].get() for r in w.rows] == ["Glacial", "Nightmare"], "it opens with what was saved")
    w.mode.set("sun")
    w.mode_changed()
    d.settle(w)
    base.check(w.place.get() == "London" and w.lat.get() == "51.51" and w.lon.get() == "-0.13", "with the sun: starts at London")
    base.check(w.save_clicked() is False and "day and a theme for the night" in base.text_of(w.problem), "the two themes must be chosen")
    w.day_theme.set("Glacial")
    w.night_theme.set("Nightmare")
    w.refresh_summary()
    base.check("sunrise 0" in base.text_of(w.sun_today) and "sunset 1" in base.text_of(w.sun_today), "today's sunrise and sunset are shown: "
               + base.text_of(w.sun_today))
    w.place.set("Sydney")
    w.place_chosen()
    base.check(w.lat.get() == "-33.87" and w.lon.get() == "151.21", "choosing a city fills in its numbers")
    w.lat.set("69.65")
    w.lon.set("18.96")
    w.numbers_typed()
    base.check(w.place.get() == schedule_ui.ELSEWHERE and "does not rise" in base.text_of(w.sun_today),
               "typing numbers: somewhere else (Tromsø in December: the sun does not rise)")
    w.lat.set("91")
    w.numbers_typed()
    base.check("between -90 and 90" in base.text_of(w.sun_today) and w.save_clicked() is False, "a latitude of 91 is refused")
    w.place.set("London")
    w.place_chosen()
    d.settle(w)
    d.shot(w.win, "23_schedule_sun")
    base.check(w.save_clicked() is True and saved[-1]["sun"] == dict(day="glacial", night="nightmare", lat=51.51, lon=-0.13, place="London"),
               "Save keeps the themes, the place and its numbers")
    base.check(saved[-1]["times"] == Times.S["times"], "…and the set times are kept for another day")

    # a different theme each day; one saved theme has gone
    gone = dict(saved[-1], mode="times", times=saved[-1]["times"] + [{"time": "21:00", "theme": "my-old-theme"}])
    w = schedule_ui.ScheduleWindow(d.root, base.colours_of("lava"), themes, gone, on_save=saved.append, now=now, in_tray=False).show()
    base.check(w.rows[2]["theme"].get() == "my-old-theme (not installed)", "a theme that is no longer installed is shown as such")
    d.settle(w)
    d.shot(w.win, "24_schedule_missing_theme_not_in_tray")
    w.mode.set("daily")
    w.mode_changed()
    base.check(w.save_clicked() is False and "Tick" in base.text_of(w.problem), "each day: at least one theme must be ticked")
    for slug in ("lava", "glacial", "aqua"):
        w.daily[slug].set(True)
    w.paused.set(True)
    w.refresh_summary()
    d.settle(w)
    base.check(base.text_of(w.summary).startswith("Paused. Now: Glacial"), "the summary: " + base.text_of(w.summary))
    d.shot(w.win, "25_schedule_daily_paused")
    base.check(w.save_clicked() is True and saved[-1]["daily"] == dict(themes=["glacial", "lava", "aqua"], start="2026-12-29"),
               "Save keeps the ticked themes in the list's order, starting today")
    base.check(saved[-1]["paused"] is True, "…and that it is paused")
    w = schedule_ui.ScheduleWindow(d.root, base.colours_of("lava"), themes, saved[-1], on_save=saved.append, now=now).show()
    n = len(saved)
    w.close()
    base.check(len(saved) == n, "Cancel saves nothing")


class FakeKeeper:
    state, last_error = "on", ""


class FakeRgb:
    """Stands in for the module rgb_gamesense or rgb_logitech: notes the calls, sends nothing anywhere."""

    def __init__(self, there=True):
        self.calls = []
        self.keeper = FakeKeeper()
        self.threads = set()
        self.there = there

    def available(self, *a, **k):
        return self.there

    def apply(self, slug, **k):
        import threading
        self.threads.add(threading.current_thread().name)
        self.calls.append(("apply", slug))
        return self.keeper

    def stop(self, *a):
        import threading
        self.threads.add(threading.current_thread().name)
        self.calls.append(("stop",))
        return True

    def remove(self, *a):
        self.calls.append(("remove",))
        return True


class FakeLogitech(FakeRgb):
    """rgb_logitech has no remove(): G HUB keeps no list of programs to leave."""

    def __getattribute__(self, name):
        if name == "remove":
            raise AttributeError(name)
        return super().__getattribute__(name)


def open_main(d, base):
    """The main window with everything that could change the PC replaced by stand-ins."""
    import theme_mania as tm
    calls, dialogs = [], []

    def stand_in_apply(self, theme=None, parts=None, quiet=False):
        theme = theme or self.theme
        if parts is None:
            parts = [k for k, v in self.vars.items() if v.get()]
        if not parts or self.busy:
            return False
        self.busy = True
        self.applying = dict(theme=theme, parts=list(parts), quiet=quiet)
        calls.append((theme["slug"], list(parts), quiet))
        return True
    tm.App.apply = stand_in_apply
    tm.App.refresh = base.fake_rows
    tm.real_finished_dialog = tm.App.finished_dialog         # drive_parts shows the real result window
    tm.App.finished_dialog = lambda self, ok: dialogs.append(ok)
    tm.PS = ["cmd.exe", "/c", "echo", "stand-in:"]           # should anything slip past, it runs this, not the setup
    d.root.geometry("1000x900+40+40")
    app = tm.App(d.root)
    app.creator.box = base.FakeBox()
    return tm, app, calls, dialogs


def drive_main(d, base):
    print("The main window")
    tm, app, calls, dialogs = open_main(d, base)
    f = app.features
    d.settle()
    base.check(f is not None and base.text_of(f.preview_btn) == "Preview…" and base.text_of(f.schedule_btn) == "Schedule…",
               "the main window has Preview… and Schedule…")
    base.check(str(f.settings.path) == os.environ["THEME_MANIA_SETTINGS"], "its settings are the temporary file")
    base.check(not f.started and f.tray is None, "nothing starts by itself: no icon, no schedule")
    base.check(base.text_of(f.keep_box) == "Keep Theme Mania in the notification area when closed"
               and base.text_of(f.autostart_box) == "Start with Windows (in the notification area)", "…and the two options")
    base.check(not f.keep_var.get() and not f.autostart_var.get(), "both are off to begin with")
    d.shot(d.root, "30_main_window")
    for b in (f.preview_btn, f.schedule_btn, app.creator.settings_btn, f.keep_box, f.autostart_box, app.apply_btn):
        b.update_idletasks()
    sx, sw = f.schedule_btn.winfo_rootx(), f.schedule_btn.winfo_width()
    base.check(sx + sw <= app.creator.settings_btn.winfo_rootx(), "Schedule… sits beside Settings… without covering it")
    base.check(f.autostart_box.winfo_rootx() + f.autostart_box.winfo_width() <= d.root.winfo_rootx() + d.root.winfo_width(),
               "the options fit across the window")

    # the buttons
    i = next(n for n, t in enumerate(app.themes) if t["slug"] == "glacial")
    app.select_theme(i)
    d.settle()
    w = f.preview()
    wait_for(d, lambda: w.parts is not None, "the theme's files")
    base.check(w.theme["slug"] == "glacial" and not w.closed, "Preview… opens the selected theme")
    w.ffmpeg = None
    w.cancel.set()
    w.apply_clicked()
    d.spin(0.2)
    base.check(calls == [("glacial", ["WindowBlinds", "DeskScapes"], False)],
               "its Apply this theme is the main Apply: the ticked items, with the usual questions (a stand-in here)")
    app.q.put(("done", 0))
    wait_for(d, lambda: not app.busy, "the stand-in apply to end")
    base.check(dialogs == [True], "an ordinary Apply still ends with its dialog")
    base.check(f.settings.current_theme == "glacial" and f.settings.last_parts == ["WindowBlinds", "DeskScapes"],
               "the theme and the ticked items are remembered")
    w = f.schedule()
    d.settle(w)
    base.check(len(w.themes) == len(app.themes) and w.mode.get() == "off", "Schedule… opens with the installed themes")
    w.mode.set("times")
    w.mode_changed()
    w.rows[0]["theme"].set("Glacial")
    w.rows[1]["theme"].set("Nightmare")
    w.save_clicked()
    base.check(f.settings.schedule["mode"] == "times" and f.settings.schedule["times"] == Times.S["times"], "Save stores the schedule in the settings file")
    base.check("schedule saved: Change theme at set times" in f.settings.log_tail(1)[0], "…and notes it in the log")

    # the options
    f.keep_var.set(True)
    f.keep_changed()
    base.check(f.settings.keep_in_tray is True and f.tray is None, "the first option is stored (no icon while the tests run it unstarted)")
    f.autostart_var.set(True)
    f.autostart_changed()
    lnk = os.path.join(TMP, "Startup", "Theme Mania.lnk")
    base.check(os.path.isfile(lnk) and autostart.read_shortcut(lnk)["arguments"].endswith("--tray"),
               "the second makes the shortcut, with --tray (in the temporary folder)")
    d.shot(d.root, "31_main_window_options_on")
    f.autostart_var.set(False)
    f.autostart_changed()
    base.check(not os.path.exists(lnk) and f.keep_var.get(), "…and removes it again")

    # device lighting (stand-ins: nothing reaches SteelSeries GG or Logitech G HUB)
    rgb, logi = f.rgbs["SteelSeries"], f.rgbs["Logitech"]
    base.check(list(f.rgbs) == ["SteelSeries", "Logitech"] and type(rgb) is FakeRgb and type(logi) is FakeLogitech
               and f.rgb_box is not None and base.text_of(f.rgb_box) == "Match device lighting to the theme",
               "with SteelSeries GG or G HUB there: one lighting option for both")
    base.check(not f.rgb_var.get() and rgb.calls == [] and logi.calls == [] and base.text_of(f.rgb_label) == "",
               "it is off to begin with, and nothing is sent")
    f.rgb_var.set(True)
    f.rgb_changed()
    f.rgb_jobs.join()
    f.rgb_refresh()
    base.check(f.settings.match_lighting and f.settings.get("match_lighting") is True
               and rgb.calls == [("apply", "glacial")] and logi.calls == [("apply", "glacial")],
               "ticking it (still stored as match_lighting) lights both makes for the theme last applied (Glacial)")
    base.check(rgb.threads == {"rgb-jobs"} and logi.threads == {"rgb-jobs"}, "…from a worker thread, not the window's")
    words = base.text_of(f.rgb_label)
    base.check(words.startswith("SteelSeries: on. Logitech: on. The lights follow the theme only while Theme Mania is running.")
               and "SteelSeries GG shows the device" in words
               and "LIGHTSYNC settings and turn off “Windows Settings”" in words, "its status: " + words)
    d.spin(0.3)
    d.shot(d.root, "32_main_window_lighting_on")
    base.check(f.rgb_row.winfo_rootx() + f.rgb_row.winfo_width() <= d.root.winfo_rootx() + d.root.winfo_width()
               and f.rgb_label.winfo_height() < 40, "the status fits beside the option, in two lines at most")
    logi.keeper.state = "waiting"
    f.rgb_refresh()
    words = base.text_of(f.rgb_label)
    base.check(words.startswith("SteelSeries: on. Logitech: waiting for G HUB.") and "LIGHTSYNC" not in words
               and f.rgb_label.cget("fg") == app.colours["warn"], "G HUB not running: it says it is waiting: " + words)
    rgb.keeper.state = "waiting"
    f.rgb_refresh()
    base.check(base.text_of(f.rgb_label) == "SteelSeries: waiting for SteelSeries GG. Logitech: waiting for G HUB.",
               "neither running: only that, with no hints")
    rgb.keeper.state, logi.keeper.state = "refused", "refused"
    f.rgb_refresh()
    words = base.text_of(f.rgb_label)
    base.check(words == "SteelSeries: SteelSeries GG refused it (restart SteelSeries GG, then tick this box again). Logitech: "
               "G HUB refused it. To allow it: in G HUB, open the device’s LIGHTSYNC settings and turn off “Windows Settings”.",
               "both refusing: it says what to do about each: " + words)
    d.spin(0.2)
    d.shot(d.root, "33_main_window_lighting_refused")
    rgb.keeper.state, logi.keeper.state = "on", "on"
    logi.there = False                                       # as on a PC with SteelSeries only
    f.rgb_apply()
    f.rgb_jobs.join()
    f.rgb_refresh()
    words = base.text_of(f.rgb_label)
    base.check(len(logi.calls) == 1 and rgb.calls[-1] == ("apply", "glacial") and words.startswith("SteelSeries: on. The lights")
               and "Logitech" not in words and "G HUB" not in words, "a make that is not there is left alone and not named: " + words)
    logi.there = True
    logi.apply = lambda slug, **k: (_ for _ in ()).throw(OSError("stand-in failure"))
    f.rgb_apply()
    f.rgb_jobs.join()
    f.rgb_refresh()
    words = base.text_of(f.rgb_label)
    base.check(rgb.calls[-1] == ("apply", "glacial") and words.startswith("SteelSeries: on. Logitech: could not be started."),
               "one make failing does not stop the other: " + words)
    del logi.apply
    f.rgb_apply()
    f.rgb_jobs.join()
    f.rgb_refresh()
    base.check(base.text_of(f.rgb_label).startswith("SteelSeries: on. Logitech: on."), "…and it is back when it works again")
    del rgb.calls[1:], logi.calls[1:]
    j = next(n for n, t in enumerate(app.themes) if t["slug"] == "lava")
    app.select_theme(j)
    d.settle()
    f.rgb_jobs.join()
    base.check(rgb.calls == [("apply", "glacial")] and logi.calls == [("apply", "glacial")],
               "selecting another theme in the list does not change the lights")
    app.select_theme(i)
    d.settle()
    return tm, app, calls, dialogs


def drive_parts(d, base, tm, app, dialogs):
    """The longer list of items, the choice of screens, and an Apply that ends with steps to do by hand."""
    import tkinter as tk
    from tkinter import ttk
    import result_ui
    print("The longer list, the screens, and steps to do by hand")
    f = app.features
    data = dict(name=app.theme["name"], parts=[dict(part=p, label=l, installed=i, ready=r, note=n) for p, l, i, r, n in ALL_ROWS])
    app.show_rows(data)
    d.spin(0.4)
    boxes = [w for row in app.rows_frame.winfo_children() for w in row.winfo_children() if isinstance(w, ttk.Checkbutton)]
    labels = [base.text_of(b) for b in boxes]
    for want in ("Google Chrome", "Mozilla Firefox", "Visual Studio Code", "Notepad++", "Lock screen picture", "Screensaver (backdrop video)"):
        base.check(want in labels, f"the list has: {want}")
    base.check(len(labels) == 19 and labels[:5] == ["Window skin (WindowBlinds)", "Windows accent colours", "Animated backdrop (DeskScapes)",
                                                     "Lock screen picture", "Screensaver (backdrop video)"]
               and labels[-3:] == ["Steam (Millennium)", "Retro Mania", "System Mania"],
               "19 items, how Windows looks first (backdrop, lock screen and screensaver together), then the programs")
    base.check(list(app.vars) == [p for p in tm.PART_ORDER] and app.vars["Chrome"].get() and not app.vars["Firefox"].get(),
               "ready ones are ticked, the others are not")
    print("   rows need", app.rows_frame.winfo_reqheight(), "list", app.rows_scroll.canvas.winfo_height(), "log", app.log.winfo_height())
    base.check(not app.rows_scroll._shown and app.log.winfo_height() > 80, "at the usual size all 18 fit, with room for the log")
    d.shot(d.root, "34_main_window_all_parts")
    d.root.geometry("900x680+40+40")
    d.spin(0.6)
    base.check(app.rows_scroll._shown and app.log.winfo_height() > 60,
               f"at the smallest size the list scrolls and the log keeps {app.log.winfo_height()} pixels")
    last = boxes[-1].master
    base.check(app.rows_frame.winfo_reqheight() > app.rows_scroll.canvas.winfo_height() > 150 and last.winfo_exists(), "…with every item still in it")
    d.shot(d.root, "35_main_window_smallest_scrolling")
    d.root.geometry("1000x900+40+40")
    d.spin(0.5)
    base.check(not app.rows_scroll._shown, "back at the usual size it no longer scrolls")

    # which screens
    base.check(f.monitors_box is not None and base.text_of(f.monitors_label) == "Backdrop on:"
               and list(f.monitors_box.cget("values")) == ["all screens", "main screen only"] and f.monitors_var.get() == "all screens",
               "with two screens: Backdrop on: all screens / main screen only")
    theme = app.theme
    cmd = tm.App.apply_command(app, theme, ["DeskScapes", "Screensaver"])
    base.check("-Monitors" not in cmd and cmd[-2:] == ["-Only", "DeskScapes,Screensaver"], "all screens: nothing extra is passed")
    f.monitors_var.set("main screen only")
    f.monitors_changed()
    cmd = tm.App.apply_command(app, theme, ["DeskScapes", "Screensaver"], close_apps=True)
    base.check(f.settings.monitors == "primary" and cmd[-3:] == ["-Monitors", "primary", "-CloseApps"]
               and cmd[cmd.index("-Theme") + 1] == theme["slug"],
               "main screen only is stored and passed as -Monitors primary (the one command line main, tray and schedule use)")
    d.shot(d.root, "36_main_window_main_screen_only")
    f.monitors_var.set("all screens")
    f.monitors_changed()
    base.check(f.settings.monitors == "all" and f.apply_args() == [], "…and back")

    # an Apply that ends with steps to do by hand: the real result window
    app.applying = dict(theme=theme, parts=["WindowBlinds", "DeskScapes", "Chrome", "NotepadPP", "Steam"], quiet=False)
    app.log.delete("1.0", "end")
    app.log.insert("end", BY_HAND_LOG)
    tm.real_finished_dialog(app, True)
    w = app.result_window
    d.settle(w)
    base.check(base.text_of(w.head) == f"{theme['name']} has been applied. 3 things are left for you to do."
               and w.head.cget("fg") == w.c["accentHi"], "by hand is not a failure: " + base.text_of(w.head))
    said = [base.text_of(x) for x in w.win.winfo_children()[0].winfo_children() if isinstance(x, tk.Label)]
    base.check(any(t.startswith("Google Chrome and Notepad++ only take a theme from inside the program. Nothing went wrong") for t in said),
               "…and the window says why, with the list's own names")
    base.check("Done: Window skin (WindowBlinds), Animated backdrop (DeskScapes)." in said and "Left out: Steam (Millennium)." in said,
               "…what was done and what was left out")
    text = w.box.get("1.0", "end-1c")
    base.check(text.startswith("1. Chrome: open chrome://extensions") and "\n(if another Theme Mania theme" in text
               and "3. Notepad++ is open" in text, "the steps are in a box, each whole, the long one on its three lines")
    clip = []
    w.win.clipboard_clear = lambda: clip.clear()             # the owner's clipboard is left alone
    w.win.clipboard_append = clip.append
    w.copy_btn.invoke()
    base.check(clip == [result_ui.steps_text(w.outcome.steps)] and base.text_of(w.copied) == "Copied.", "Copy the steps copies all three")
    d.spin(0.2)
    d.shot(w.win, "37_result_by_hand")
    w.close()
    app.log.delete("1.0", "end")
    app.log.insert("end", FAILED_LOG)
    app.missed = ["sounds (not applied)"]
    tm.real_finished_dialog(app, True)
    w = app.result_window
    d.settle(w)
    said = [base.text_of(x) for x in w.win.winfo_children()[0].winfo_children() if isinstance(x, tk.Label)]
    base.check(base.text_of(w.head) == f"{theme['name']} finished with problems." and "Did not work: Icons, Microsoft Edge." in said
               and w.box is None and w.copy_btn is None, "real failures are still shown as failures")
    d.shot(w.win, "38_result_problems")
    w.close()
    app.missed = []

    # the same ending for a quiet change (notification area or schedule): nobody is asked, nothing is shown
    app.log.delete("1.0", "end")
    app.log.insert("end", BY_HAND_LOG)
    f.rgb_apply = lambda: None
    n = len(dialogs)
    f.apply_done(dict(theme=theme, parts=["WindowBlinds", "Chrome", "LockScreen", "Screensaver"], quiet=True), True)
    del f.rgb_apply
    tail = f.settings.log_tail(4)
    base.check(len(dialogs) == n and getattr(app, "result_window", w) is w and "3 steps are left to do by hand" in base.text_of(app.status),
               "a quiet change with steps by hand: no window, no question; the status says steps are left")
    base.check("applied (quietly): WindowBlinds, Chrome, LockScreen, Screensaver" in tail[0]
               and "to finish by hand 1: Chrome: open chrome://extensions" in tail[1] and "to finish by hand 3: Notepad++" in tail[3],
               "…and the steps are in the log of changes")
    drive_prompt(d, base, tm, app, data)
    app.log.delete("1.0", "end")
    base.fake_rows(app)
    d.settle()


def drive_prompt(d, base, tm, app, data):
    """The coloured prompt line: said on the Windows Terminal row before an Apply, and in the result after one."""
    import tkinter as tk
    import prompt_ui
    print("The coloured prompt line and the setting it needs")
    f = app.features
    theme = app.theme

    def terminal_row():
        for row in app.rows_frame.winfo_children():
            if any(base.text_of(x) == "Windows Terminal" for x in row.winfo_children()):
                return [x for x in row.winfo_children() if isinstance(x, tk.Label)][1:]      # after "Installed"
        return []
    app.show_rows(data)
    d.spin(0.3)
    usual = [base.text_of(x) for x in terminal_row()]
    print("   the row's usual note:", usual)
    base.check(f.prompt_link is None and len(usual) == 1 and "prompt" not in usual[0],
               "a check without the field (an older script): nothing extra on the Windows Terminal row")
    rows = [dict(p, promptBlocked="") if p["part"] == "Terminal" else p for p in data["parts"]]
    app.show_rows(dict(data, parts=rows))
    d.spin(0.3)
    base.check(f.prompt_link is None and [base.text_of(x) for x in terminal_row()] == usual,
               "the setting already allows it: nothing extra")
    rows = [dict(p, promptBlocked="Windows PowerShell and PowerShell 7") if p["part"] == "Terminal" else p for p in data["parts"]]
    app.show_rows(dict(data, parts=rows))
    d.spin(0.4)
    notes = terminal_row()
    base.check(len(notes) == 1 and notes[0] is f.prompt_link and base.text_of(notes[0]) == "The coloured prompt line needs one setting: see how"
               and notes[0].cget("fg") == app.colours["warn"] and str(notes[0].cget("cursor")) == "hand2",
               "the setting blocks it: the row says  " + base.text_of(f.prompt_link))
    base.check(app.vars["Terminal"].get(), "…and Windows Terminal stays ticked (its colours work without the setting)")
    others = [base.text_of(x) for row in app.rows_frame.winfo_children() for x in row.winfo_children() if isinstance(x, tk.Label)]
    base.check(sum("prompt line" in t for t in others) == 1 and "Installed" in others, "…on that row only")
    d.shot(d.root, "39_main_window_prompt_note")
    ran = []
    real_popen, real_run = tm.subprocess.Popen, tm.subprocess.run
    tm.subprocess.Popen = lambda *a, **k: ran.append(a) or (_ for _ in ()).throw(AssertionError("nothing may be run here"))
    tm.subprocess.run = tm.subprocess.Popen
    try:
        f.prompt_link.event_generate("<Button-1>")
        d.spin(0.2)
        w = f.window
        base.check(isinstance(w, prompt_ui.PromptHelpWindow), "a click opens the explanation")
        d.settle(w)
        said = " ".join(base.text_of(x) for x in w.win.winfo_children()[0].winfo_children() if isinstance(x, tk.Label))
        for want in ("Windows PowerShell and PowerShell 7", "execution policy", "start-up script", "RemoteSigned",
                     "still refuses unsigned scripts downloaded from the internet", "run this once", "press Refresh",
                     "colours work as they are", "only the prompt line is left out", "Theme Mania does not change this for you"):
            base.check(want in said, f"it says: {want}")
        base.check(w.box.get("1.0", "end-1c") == "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned", "the command is in a box, exactly")
        w.box.focus_force()
        d.spin(0.1)
        w.box.event_generate("<Key>", keysym="x")
        w.box.event_generate("<Control-a>")
        d.spin(0.1)
        base.check(w.box.get("1.0", "end-1c") == prompt_ui.COMMAND and w.box.get("sel.first", "sel.last") == prompt_ui.COMMAND,
                   "…which cannot be typed over, and can be selected")
        w.box.tag_remove("sel", "1.0", "end")
        clip = []
        w.win.clipboard_clear = lambda: clip.clear()             # the owner's clipboard is left alone
        w.win.clipboard_append = clip.append
        w.copy_btn.invoke()
        base.check(clip == [prompt_ui.COMMAND] and base.text_of(w.copied) == "Copied.", "Copy copies the command")
        d.spin(0.2)
        d.shot(w.win, "40_prompt_explained")
        w.close_btn.invoke()
        d.spin(0.2)
        base.check(w.closed, "Close closes it")
    finally:
        tm.subprocess.Popen, tm.subprocess.run = real_popen, real_run
    base.check(ran == [], "…and nothing was run: the app does not change the setting")

    # after an Apply that left the prompt line out
    app.applying = dict(theme=theme, parts=["WindowBlinds", "Terminal"], quiet=False)
    app.log.delete("1.0", "end")
    app.log.insert("end", PROMPT_LOG)
    tm.real_finished_dialog(app, True)
    w = app.result_window
    d.settle(w)
    said = [base.text_of(x) for x in w.win.winfo_children()[0].winfo_children() if isinstance(x, tk.Label)]
    base.check(base.text_of(w.head) == f"{theme['name']} has been applied." and w.head.cget("fg") == w.c["accentHi"],
               "afterwards it is not a failure: " + base.text_of(w.head))
    base.check("The coloured prompt line" in said and any(t.startswith("The Windows Terminal colours were applied. The coloured prompt line "
               "was left out for Windows PowerShell and PowerShell 7") for t in said) and any("press Apply again" in t for t in said),
               "…and the result carries the same explanation")
    clip = []
    w.win.clipboard_clear = lambda: clip.clear()
    w.win.clipboard_append = clip.append
    w.prompt_copy.invoke()
    base.check(w.prompt_box.get("1.0", "end-1c") == prompt_ui.COMMAND and clip == [prompt_ui.COMMAND] and w.box is None,
               "…with the command in a box and its Copy button")
    d.spin(0.2)
    d.shot(w.win, "41_result_prompt_left_out")
    w.close()
    # with steps by hand as well, both fit
    app.log.delete("1.0", "end")
    app.log.insert("end", BY_HAND_LOG.replace("  - Start11:", "  - " + PROMPT_NOTE + "\n  - Start11:"))
    app.applying = dict(theme=theme, parts=["WindowBlinds", "DeskScapes", "Chrome", "NotepadPP", "Steam", "Terminal"], quiet=False)
    tm.real_finished_dialog(app, True)
    w = app.result_window
    d.settle(w)
    base.check(w.prompt_box is not None and w.box is not None and len(w.outcome.steps) == 3
               and w.ok_btn.winfo_rooty() + w.ok_btn.winfo_height() <= w.win.winfo_rooty() + w.win.winfo_height()
               and w.box.winfo_height() > 80, f"with steps by hand as well, both are shown (steps box {w.box.winfo_height()} pixels)")
    d.shot(w.win, "42_result_prompt_and_steps")
    w.close()


def drive_quiet(d, base, tm, app, calls, dialogs):
    """The icon's menu and the schedule, with a stand-in for Apply and a clock the test sets."""
    print("The notification-area icon and the schedule")
    f = app.features
    clock = [D(2026, 12, 29, 12, 0)]
    f.now = lambda: clock[0]
    busy_screen = [False]
    f.screen_busy = lambda: busy_screen[0]
    checked = []
    f.check_parts = lambda theme: (checked.append(theme["slug"]),
                                   ["WindowBlinds", "Accent", "DeskScapes", "CursorFX", "Icons", "Sounds"])[1]
    tm.is_admin = lambda: True
    del calls[:], dialogs[:]

    def finish(code=0):
        app.q.put(("done", code))
        wait_for(d, lambda: not app.busy, "the stand-in apply to end")
        d.spin(0.1)

    def started(n):
        def ok():
            f.pump_now()
            return len(calls) >= n
        wait_for(d, ok, f"apply number {n} to start")

    # ---- the real icon, for a moment, with its toasts recorded and not shown
    f.tray_class = TEST_CLASS
    base.check(f.ensure_tray() and f.tray.added and tray.is_running(TEST_CLASS), "the icon appears in the notification area")
    real_notify, toasts = f.tray._notify, []

    def note(action, data):
        dta = data._obj
        if dta.uFlags & tray.NIF_INFO:
            toasts.append((dta.szInfo, dta.dwInfoFlags))
            return 1
        return real_notify(action, data)
    f.tray._notify = note
    hmenu, keys = f.tray.build_menu()
    items = tray.read_menu(hmenu)
    tray.DestroyMenu(hmenu)
    names = [t["name"] for t in app.themes]
    base.check([i[0] for i in items[:len(names)]] == names, f"its menu lists the {len(names)} installed themes")
    base.check([i[0] for i in items if i and i[1]] == ["Glacial"], "…with the current one ticked")
    base.check([i[0] if i else "-" for i in items[len(names):]] == ["-", "Open Theme Mania", "Pause schedule", "-", "Exit"],
               "…then Open Theme Mania, Pause schedule (there is a schedule) and Exit")
    base.check(sorted(keys.values())[:1] == ["exit"] and "theme:nightmare" in keys.values(), "each item has its command")
    base.check(f.tip().startswith("Theme Mania: Glacial\nNow: Glacial (08:00). Next: Nightmare at 19:00."), "the icon's words: " + f.tip().replace("\n", " / "))
    opened = []
    f.show_window = lambda: opened.append(1)
    base.check(tray.signal_running(TEST_CLASS), "a second copy of the app finds the first by its icon's window")
    wait_for(d, lambda: (f.pump_now(), opened)[1], "the first copy to be asked to show its window", 5)
    base.check(opened == [1], "…and asks it to show its window")

    # ---- choosing a theme from the menu
    f.command("theme:lava")
    started(1)
    base.check(checked == ["lava"] and calls == [("lava", ["WindowBlinds", "DeskScapes"], True)],
               "choosing Lava applies it quietly with the items ticked last time")
    hmenu, _keys = f.tray.build_menu()
    base.check(not any(i[2] for i in tray.read_menu(hmenu)[:len(names)]), "while it is applied, the themes in the menu are greyed")
    tray.DestroyMenu(hmenu)
    base.check(f.switch("aqua", "test") is False and len(calls) == 1 and "being applied at the moment" in toasts[-1][0],
               "a second change while one runs is refused, with a toast")
    finish(0)
    base.check(dialogs == [] and toasts[-1] == ("Lava has been applied.", tray.NIIF_INFO), "when it ends: a toast, no dialog")
    base.check(f.settings.current_theme == "lava" and f.settings.last_parts == ["WindowBlinds", "DeskScapes"],
               "Lava is now the current theme; the remembered items are unchanged")
    base.check(f.settings.log_tail(1)[0] == "2026-12-29 12:00:00  Lava applied (chosen from the notification area): WindowBlinds, DeskScapes",
               "the log: " + f.settings.log_tail(1)[0])
    base.check(f.tray.tip.startswith("Theme Mania: Lava"), "the icon's words name the new theme")
    f.rgb_jobs.join()
    base.check(all(m.calls[-1] == ("apply", "lava") and len(m.calls) == 2 for m in f.rgbs.values()), "the lights follow it: Lava")
    f.command("theme:aqua")
    started(2)
    finish(1)
    f.rgb_jobs.join()
    base.check(all(len(m.calls) == 2 for m in f.rgbs.values()), "a change that failed leaves the lights alone")
    base.check(toasts[-1][1] == tray.NIIF_WARNING and "could not be applied completely" in toasts[-1][0]
               and f.settings.current_theme == "lava", "a failure: a warning toast, and the current theme is not changed")
    f.command("theme:no-such-theme")
    base.check("not installed any more" in toasts[-1][0] and len(calls) == 2, "a theme that has gone is refused")
    tm.is_admin = lambda: False
    f.settings.last_parts = ["WindowBlinds", "Icons"]
    f.command("theme:aqua")
    started(3)
    base.check(calls[-1] == ("aqua", ["WindowBlinds"], True), "without administrator rights the icons item is left out")
    finish(0)
    base.check("Folder and drive icons were left as they were" in toasts[-1][0], "…and the toast says so")
    tm.is_admin = lambda: True
    f.settings.last_parts = ["WindowBlinds", "DeskScapes"]

    # ---- the schedule: 08:00 Glacial, 19:00 Nightmare
    base.check(f.tick() == "apply", "12:00, Aqua showing, Glacial due since 08:00: the schedule catches up")
    started(4)
    base.check(calls[-1] == ("glacial", ["WindowBlinds", "DeskScapes"], True), "…by applying Glacial quietly")
    base.check(f.tick() == "retry", "while that runs the schedule waits (never two at once)")
    finish(0)
    base.check(f.done == "glacial" and "Glacial applied (schedule, 08:00)" in f.settings.log_tail(1)[0], "the switch is logged: " + f.settings.log_tail(1)[0])
    f.rgb_jobs.join()
    base.check(all(m.calls[-1] == ("apply", "glacial") for m in f.rgbs.values()), "the lights follow a scheduled change too")
    base.check(f.tick() == "wait" and len(calls) == 4, "nothing more until the schedule changes")
    f.done, real_modal = None, f.modal_open
    f.settings.current_theme = "aqua"
    f.modal_open = lambda: True
    base.check(f.tick() == "retry" and f.switch("lava", "test") is False and len(calls) == 4,
               "while the theme creator or another of the app's windows is open, nothing is applied")
    f.modal_open = real_modal
    f.done = "glacial"
    f.settings.current_theme = "glacial"
    f.command("theme:lava")
    started(5)
    finish(0)
    clock[0] = D(2026, 12, 29, 15, 0)
    base.check(f.tick() == "wait" and f.settings.current_theme == "lava", "a theme chosen by hand is left alone until the next change")
    clock[0] = D(2026, 12, 29, 19, 0, 20)
    busy_screen[0] = True
    base.check(f.tick() == "postpone" and len(calls) == 5, "19:00 with a full-screen application in front: postponed")
    base.check("full-screen application is in use: waiting" in f.settings.log_tail(1)[0], "…and logged once")
    lines = len(f.settings.log_tail(99))
    clock[0] += dt.timedelta(minutes=1)
    base.check(f.tick() == "waiting", "a minute later: still waiting (it looks again after three)")
    clock[0] += dt.timedelta(minutes=3)
    base.check(f.tick() == "postpone" and len(f.settings.log_tail(99)) == lines, "three minutes later, still full screen: postponed again, no second log line")
    clock[0] += dt.timedelta(minutes=4)
    busy_screen[0] = False
    base.check(f.tick() == "apply", "the full-screen application has gone: Nightmare is applied")
    started(6)
    finish(1)
    base.check(f.done != "nightmare" and f.retry_at == clock[0] + app_features.RETRY and f.tick() == "waiting",
               "it failed: tried again in ten minutes, not at once")
    for n in (7, 8):
        clock[0] += dt.timedelta(minutes=11)
        base.check(f.tick() == "apply", f"try {n - 5}")
        started(n)
        finish(1)
    base.check(f.done == "nightmare" and f.tick() == "wait" and "stopped trying Nightmare" in f.settings.log_tail(1)[0],
               "after three failures it stops trying until the next change")
    clock[0] = D(2026, 12, 30, 8, 0, 5)
    f.command("pause")
    hmenu, _keys = f.tray.build_menu()
    base.check(("Pause schedule", True, True) in tray.read_menu(hmenu), "Pause schedule: ticked in the menu")
    tray.DestroyMenu(hmenu)
    base.check(f.settings.schedule["paused"] and f.tick() == "wait" and len(calls) == 8, "paused: 08:00 passes and nothing changes")
    f.command("pause")
    base.check(f.tick() == "apply", "resumed: Glacial is applied")
    started(9)
    finish(0)
    f.settings.current_theme = "nightmare"                  # as if the app had been closed overnight and started at 20:00
    f.done = None
    clock[0] = D(2026, 12, 30, 20, 0)
    base.check(f.tick() == "mark" and f.done == "nightmare" and len(calls) == 9, "starting up with the right theme showing: nothing to do")
    gone = dict(f.settings.schedule, times=[{"time": "08:00", "theme": "no-such-theme"}])
    f.save_schedule(gone)
    base.check(f.tick() == "wait" and len(calls) == 9, "a schedule whose only theme has gone changes nothing")
    f.save_schedule(dict(f.settings.schedule, mode="off"))
    hmenu, _keys = f.tray.build_menu()
    base.check(f.tick() == "off" and not any(i and i[0] == "Pause schedule" for i in tray.read_menu(hmenu)),
               "with the schedule off, the menu has no Pause schedule")
    tray.DestroyMenu(hmenu)

    # ---- closing the window, and leaving
    quits = []
    f.quit = lambda: quits.append(1)
    f.settings.keep_in_tray = True
    f.window_closed()
    base.check(app.root.state() == "withdrawn" and not quits and "Right-click this icon" in toasts[-1][0],
               "closing the window with the option on: it hides, the icon stays and says so")
    app.root.deiconify()
    app.root.lower()
    d.spin(0.2)
    f.settings.keep_in_tray = False
    f.window_closed()
    base.check(quits == [1], "with the option off, closing the window leaves the app")
    f.command("exit")
    base.check(quits == [1, 1], "Exit in the menu leaves the app")
    f.tray._notify = real_notify
    f.stop_tray()
    d.spin(0.3)
    base.check(not tray.is_running(TEST_CLASS) and f.tray is None, "the icon is removed again")
    base.check(all(c[2] for c in calls) and len(calls) == 9, "every one of those changes went to the stand-in; none touched the PC")

    # ---- the lights when the option is switched off, and when the app is left
    rgb, logi = f.rgbs["SteelSeries"], f.rgbs["Logitech"]
    n, m = len(rgb.calls), len(logi.calls)
    f.rgb_var.set(False)
    f.rgb_changed()
    f.rgb_jobs.join()
    base.check(rgb.calls[n:] == [("stop",), ("remove",)] and not f.settings.match_lighting and base.text_of(f.rgb_label) == "",
               "unticking the lighting option stops, then removes Theme Mania from GG")
    base.check(logi.calls[m:] == [("stop",)], "…and stops the Logitech lighting (G HUB has nothing to be removed from)")
    f.settings.current_theme = "lava"
    f.rgb_var.set(True)
    f.rgb_changed()
    f.rgb_jobs.join()
    del f.quit                                               # the real one now: it ends the driver's window too
    n, m = len(rgb.calls), len(logi.calls)
    f.quit()
    base.check(rgb.calls[n - 1:] == [("apply", "lava"), ("stop",)] and logi.calls[m - 1:] == [("apply", "lava"), ("stop",)],
               "leaving the app gives the lights of both makes back (stop, no remove)")
    base.check(all(c[0] != "apply" or c[1] in ("glacial", "lava", "aqua") for c in rgb.calls + logi.calls)
               and rgb.threads == {"rgb-jobs"} and logi.threads == {"rgb-jobs"},
               "everything for the lights went to the stand-ins, from the worker thread")


def drive(base):
    base.SHOTS = SHOTS
    sys.modules["rgb_gamesense"] = FakeRgb()                # before the app loads them: GG is never spoken to,
    sys.modules["rgb_logitech"] = FakeLogitech()            # and G HUB's DLL is never loaded
    app_features.display_count = lambda: 2                   # as on a PC with two screens
    d = base.Driver()
    os.environ["THEME_MANIA_SETTINGS"] = os.path.join(TMP, "settings.json")     # (the Driver names its own: use ours)
    try:
        drive_mock(d, base)
        drive_preview(d, base)
        drive_schedule(d, base)
        tm, app, calls, dialogs = drive_main(d, base)
        drive_parts(d, base, tm, app, dialogs)
        drive_quiet(d, base, tm, app, calls, dialogs)
        print(f"\n{len(d.shots)} pictures of the screens are in {SHOTS}")
        if d.stolen:
            print(f"(the keyboard was handed back to the window in front {d.stolen} time(s))")
    finally:
        if tray.is_running(TEST_CLASS):                     # a failed test must not leave the icon behind
            tray.PostMessageW(tray.FindWindowW(TEST_CLASS, None), tray.WM_CLOSE, 0, 0)
            time.sleep(0.5)
        try:
            d.finish()
        except Exception:  # noqa: BLE001  (the last check left the app, which closed the window)
            shutil.rmtree(d.tmp, ignore_errors=True)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = [a for a in sys.argv[1:] if a.startswith("--")]
    sys.argv = [a for a in sys.argv if not a.startswith("--")]
    try:
        result = unittest.main(exit=False, verbosity=1, warnings="ignore").result
        if not result.wasSuccessful():
            sys.exit(1)
        if "--unit" not in args:
            import test_creator_ui as base
            drive(base)
            print("All the new windows were driven without a problem.")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
