"""Tests for catalogue.py and retromania_theme.py.  Run with:  python -I engine/test_catalogue.py

Everything is written to a temporary folder, never to the real shared one."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import catalogue as c  # noqa: E402
import retromania_theme  # noqa: E402


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.environ.pop, "MANIA_SHARED", None)
        self.dir = os.environ["MANIA_SHARED"] = os.path.join(self.tmp.name, "Mania")

    def read(self, name):
        with open(os.path.join(self.dir, name), encoding="utf-8") as f:
            return json.load(f)

    def test_every_theme_has_every_role_and_a_few_words(self):
        themes = c.build(shipped_only=True)["themes"]
        self.assertGreaterEqual(len(themes), 15)
        for t in themes:
            self.assertEqual(set(t["colours"]), set(c.ROLES), t["id"])
            self.assertLessEqual(len(t["about"]), 60, t["id"])
            for colour in t["colours"].values():
                self.assertRegex(colour, r"^#[0-9A-F]{6}$")

    def test_a_theme_without_a_gradient_end_ends_on_its_close_colour(self):
        self.assertEqual(c.entry("reactor")["colours"]["gradientEnd"], "#DA1636")

    def test_the_file_is_written_once_and_left_alone_while_it_is_true(self):
        path = c.write()
        self.assertEqual(self.read("themes.json")["format"], 1)
        os.utime(path, (1, 1))
        c.write()
        self.assertEqual(os.path.getmtime(path), 1)
        self.assertEqual(os.listdir(self.dir), ["themes.json"])

    def test_a_user_theme_is_marked_and_a_damaged_one_left_out(self):
        real, c.THEMES = c.THEMES, os.path.join(self.tmp.name, "themes")
        self.addCleanup(setattr, c, "THEMES", real)
        with open(os.path.join(real, "lava", "theme.py"), encoding="utf-8") as f:
            lava = f.read()
        for slug, text in (("lava", lava), ("my-own", lava + "\nNAME = 'Own'\nUSER_THEME = True\n"), ("my-bad", "NAME = ")):
            os.makedirs(os.path.join(c.THEMES, slug))
            with open(os.path.join(c.THEMES, slug, "theme.py"), "w", encoding="utf-8") as f:
                f.write(text)
        self.assertEqual([(t["id"], t["userMade"]) for t in c.build()["themes"]], [("lava", False), ("my-own", True)])
        self.assertEqual([t["id"] for t in c.build(shipped_only=True)["themes"]], ["lava"])

    def test_the_suite_file_keeps_what_others_wrote(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "suite.json"), "w", encoding="utf-8") as f:
            json.dump({"format": 1, "later": 1, "programs": {"retro-mania": {"name": "Retro Mania"}}}, f)
        c.set_suite_theme("lava")
        c.register("2.2.0", "x.exe")
        s = self.read("suite.json")
        self.assertEqual((s["theme"], s["later"], sorted(s["programs"])), ("lava", 1, ["retro-mania", "theme-mania"]))
        with self.assertRaises(ValueError):
            c.set_suite_theme("no-such-theme")

    def test_a_newer_or_damaged_suite_file_is_not_touched(self):
        os.makedirs(self.dir)
        for text in ('{"format": 2}', "damaged"):
            with open(os.path.join(self.dir, "suite.json"), "w", encoding="utf-8") as f:
                f.write(text)
            with self.assertRaises(ValueError):
                c.set_suite_theme("lava")
            with open(os.path.join(self.dir, "suite.json"), encoding="utf-8") as f:
                self.assertEqual(f.read(), text)
            self.assertEqual(os.listdir(self.dir), ["suite.json"])

    def test_the_lock_is_waited_for(self):
        os.makedirs(self.dir)
        held = os.path.join(self.dir, "suite.json.lock")
        open(held, "w").close()
        threading.Timer(0.3, os.remove, [held]).start()
        started = time.monotonic()
        c.set_suite_theme("lava")
        self.assertGreaterEqual(time.monotonic() - started, 0.25)


class RetroMania(unittest.TestCase):
    def setting(self, stored):
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(os.path.join(tmp, "library.db"))
            con.execute("CREATE TABLE Setting (Key TEXT PRIMARY KEY, Value TEXT)")
            con.execute("INSERT INTO Setting VALUES ('theme.id', ?)", (stored,))
            con.commit()
            retromania_theme.main(tmp, "tm-lava")
            now = con.execute("SELECT Value FROM Setting").fetchone()[0]
            con.close()
            return now

    def test_a_theme_is_replaced_but_following_the_suite_is_kept(self):
        self.assertEqual(self.setting("tm-aqua"), "tm-lava")
        self.assertEqual(self.setting("suite"), "suite")


if __name__ == "__main__":
    unittest.main()
