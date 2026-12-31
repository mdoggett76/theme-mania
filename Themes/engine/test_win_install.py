"""Tests for engine/win_install.py (the LockScreen and Screensaver parts) and the builders behind them.
Nothing real is touched: Windows' registry values and screen size are a JSON file in a temporary folder
(THEME_WIN_STATE), and the theme build, the screensaver's folder and its program are made-up files there too.

    python -I engine/test_win_install.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import win_install as W  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.build = os.path.join(self.root, "build", "testy")
        self.home = os.path.join(self.root, "local", "ThemeMania", "Screensaver")
        self.state = os.path.join(self.root, "windows.json")
        self.backup = os.path.join(self.root, "backups", "setup_test")
        self.program = self.put("shared/ThemeMania.scr", "MZ program v1")
        self.env = dict(os.environ, THEME_WIN_STATE=self.state, THEME_WIN_BUILD=self.build,
                        THEME_SCR_HOME=self.home, THEME_SCR_PROGRAM=self.program)
        self.windows(values={"ScreenSaveActive": "1"})

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text="x"):
        p = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def windows(self, **d):
        json.dump(d, open(self.state, "w", encoding="utf-8"))

    def win(self):
        return json.load(open(self.state, encoding="utf-8"))

    def theme(self, video=True, pictures=((2560, 1440),), saver=True):
        if pictures:
            files = []
            for w, h in pictures:
                self.put(f"build/testy/lockscreen/lockscreen_{w}x{h}.jpg", "jpg")
                files.append(dict(file=f"lockscreen_{w}x{h}.jpg", width=w, height=h))
            self.put("build/testy/lockscreen/lockscreen.json", json.dumps(dict(name="Testy", slug="testy", files=files)))
        if video:
            self.put("build/testy/backdrop/Testy Backdrop.mp4", "mp4")
        if saver:
            pic = f"lockscreen/lockscreen_{pictures[0][0]}x{pictures[0][1]}.jpg" if pictures else ""
            self.put("build/testy/screensaver/screensaver.json", json.dumps(dict(
                name="Testy", slug="testy", video="backdrop/Testy Backdrop.mp4", picture=pic, background="0A141E")))

    def run_part(self, part, *more, dry=False):
        cmd = [sys.executable, "-I", os.path.join(HERE, "win_install.py"), part, "--theme", "testy", "--backup", self.backup]
        cmd += list(more) + (["--dry-run"] if dry else [])
        res = subprocess.run(cmd, capture_output=True, text=True, env=self.env)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        line = [x for x in res.stdout.splitlines() if x.startswith("RESULT ")]
        self.assertEqual(len(line), 1, res.stdout + res.stderr)
        return json.loads(line[0][7:]), res.stdout

    def tree(self):
        out = {}
        for d, _, fs in os.walk(self.root):
            for f in fs:
                p = os.path.join(d, f)
                out[os.path.relpath(p, self.root)] = open(p, "rb").read()
        return out


class LockScreen(Base):
    def report(self, **d):
        base = dict(available=True, error="", original="file:///C:/WINDOWS/Web/Screen/img100.jpg", spotlight=False,
                    policyImage="", policyNoChange=False, noLockScreen=False, signinHidden=None, signinPolicyOff=False)
        base.update(d)
        return self.put("report.json", json.dumps(base))

    def test_not_built_is_skipped(self):
        self.theme(pictures=(), saver=False)
        r, _ = self.run_part("lockscreen")
        self.assertEqual(r["status"], "skipped")
        self.assertIn("no lock screen picture", r["note"])

    def test_picks_the_picture_that_covers_the_screen(self):
        self.theme(pictures=((2560, 1440), (3840, 2160)))
        for screen, want in (((1920, 1080), "2560x1440"), ((2560, 1440), "2560x1440"), ((3840, 2160), "3840x2160"),
                             ((5120, 2880), "3840x2160")):
            self.windows(screen=list(screen))
            r, _ = self.run_part("lockscreen", "--report", self.report())
            self.assertEqual(r["status"], "apply")
            self.assertTrue(r["image"].endswith(f"lockscreen_{want}.jpg"), (screen, r["image"]))
            self.assertTrue(os.path.isfile(r["image"]))

    def test_it_changes_nothing_itself(self):
        self.theme()
        self.report()
        before = self.tree()
        r, _ = self.run_part("lockscreen", "--report", os.path.join(self.root, "report.json"))
        self.assertEqual(r["status"], "apply")
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.win().get("calls", []), [])

    def test_spotlight_and_sign_in_are_explained_not_changed(self):
        self.theme()
        r, _ = self.run_part("lockscreen", "--report", self.report(spotlight=True, signinHidden=True))
        notes = " ".join(r["notes"])
        self.assertIn("Windows Spotlight", notes)
        self.assertIn("Show the lock screen background", notes)
        self.assertIn("Left as it is", notes)
        r, _ = self.run_part("lockscreen", "--report", self.report())
        self.assertIn("shows the same picture", " ".join(r["notes"]))
        self.assertNotIn("Spotlight", " ".join(r["notes"]))

    def test_a_policy_means_by_hand(self):
        self.theme()
        r, _ = self.run_part("lockscreen", "--report", self.report(policyImage=r"C:\corp\lock.jpg"))
        self.assertEqual(r["status"], "by hand")
        self.assertIn(r"C:\corp\lock.jpg", r["manual"][0])
        r, _ = self.run_part("lockscreen", "--report", self.report(policyNoChange=True))
        self.assertEqual(r["status"], "by hand")
        r, _ = self.run_part("lockscreen", "--report", self.report(noLockScreen=True))
        self.assertEqual(r["status"], "skipped")

    def test_no_windows_call_means_by_hand_with_the_steps(self):
        self.theme()
        r, _ = self.run_part("lockscreen", "--report", self.report(available=False, error="no"))
        self.assertEqual(r["status"], "by hand")
        self.assertIn("Browse photos", r["manual"][0])
        self.assertIn("lockscreen_2560x1440.jpg", r["manual"][0])

    def test_a_missing_or_broken_report_still_gives_the_picture(self):
        self.theme()
        r, _ = self.run_part("lockscreen")
        self.assertEqual(r["status"], "apply")
        r, _ = self.run_part("lockscreen", "--report", self.put("bad.json", "not json"))
        self.assertEqual(r["status"], "apply")


class Screensaver(Base):
    def ini(self):
        return dict(x.split("=", 1) for x in open(os.path.join(self.home, "screensaver.ini"), encoding="utf-8").read().splitlines()
                    if "=" in x and not x.startswith(";"))

    def test_dry_run_changes_nothing(self):
        self.theme()
        before = self.tree()
        r, out = self.run_part("screensaver", dry=True)
        self.assertEqual(r["status"], "done")
        self.assertEqual(self.tree(), before)
        self.assertIn("[dry run] would", out)
        self.assertIn("SCRNSAVE.EXE", out)

    def test_sets_it_and_keeps_what_was_there_for_undo(self):
        self.theme()
        self.windows(values={"SCRNSAVE.EXE": r"C:\Windows\system32\Mystify.scr", "ScreenSaveActive": "1", "ScreenSaveTimeOut": "300"})
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "done", r)
        w = self.win()
        target = os.path.join(self.home, "ThemeMania.scr")
        self.assertEqual(w["values"]["SCRNSAVE.EXE"], target)
        self.assertEqual(w["values"]["ScreenSaveTimeOut"], "300")               # a wait that is set is never changed
        self.assertEqual(open(target).read(), "MZ program v1")
        ini = self.ini()
        self.assertEqual(ini["Theme"], "Testy")
        self.assertEqual(ini["Video"], os.path.join(self.build, "backdrop", "Testy Backdrop.mp4"))
        self.assertEqual(ini["Picture"], os.path.join(self.build, "lockscreen", "lockscreen_2560x1440.jpg"))
        self.assertEqual(ini["Background"], "0A141E")
        self.assertEqual(ini["Monitors"], "all")
        for f in (os.path.join(self.home, "previous.json"), os.path.join(self.backup, "screensaver_previous.json")):
            self.assertEqual(json.load(open(f))["SCRNSAVE.EXE"], r"C:\Windows\system32\Mystify.scr")
        self.assertIn(["notify", True, None], w["calls"])
        self.assertIn("5 minutes", r["note"])

    def test_no_wait_set_gets_ten_minutes(self):
        self.theme()
        for values in ({}, {"ScreenSaveTimeOut": ""}, {"ScreenSaveTimeOut": "0"}):
            self.windows(values=dict(values))
            r, _ = self.run_part("screensaver")
            w = self.win()
            self.assertEqual(w["values"]["ScreenSaveTimeOut"], "600")
            self.assertEqual(w["values"]["ScreenSaveActive"], "1")
            self.assertIn(["notify", True, 600], w["calls"])
            self.assertIn("10 minutes", r["note"])

    def test_second_run_does_nothing_and_keeps_the_first_undo_note(self):
        self.theme()
        self.windows(values={"SCRNSAVE.EXE": r"C:\Windows\system32\Bubbles.scr", "ScreenSaveTimeOut": "120"})
        self.run_part("screensaver")
        calls = len(self.win()["calls"])
        before = self.tree()
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "done")
        self.assertIn("already set", r["note"])
        self.assertEqual(len(self.win()["calls"]), calls)
        self.assertEqual(self.tree(), before)
        self.assertEqual(json.load(open(os.path.join(self.home, "previous.json")))["SCRNSAVE.EXE"], r"C:\Windows\system32\Bubbles.scr")

    def test_switching_theme_rewrites_only_the_ini(self):
        self.theme()
        self.run_part("screensaver")
        calls = len(self.win()["calls"])
        self.put("build/testy/screensaver/screensaver.json", json.dumps(dict(
            name="Other", slug="testy", video="backdrop/Testy Backdrop.mp4", picture="", background="112233")))
        r, _ = self.run_part("screensaver", "--monitors", "primary")
        self.assertEqual(r["status"], "done")
        ini = self.ini()
        self.assertEqual((ini["Theme"], ini["Background"], ini["Monitors"], ini["Picture"]), ("Other", "112233", "primary", ""))
        self.assertEqual(len(self.win()["calls"]), calls)                        # Windows already points at the program
        self.assertIn("main screen", r["note"])

    def test_restore_puts_the_previous_one_back(self):
        self.theme()
        self.windows(values={"SCRNSAVE.EXE": r"C:\Windows\system32\Ribbons.scr", "ScreenSaveActive": "1", "ScreenSaveTimeOut": "900"})
        self.run_part("screensaver")
        r, _ = self.run_part("screensaver", "--restore")
        self.assertEqual(r["status"], "done")
        self.assertIn("Ribbons.scr", r["note"])
        self.assertEqual(self.win()["values"], {"SCRNSAVE.EXE": r"C:\Windows\system32\Ribbons.scr", "ScreenSaveActive": "1", "ScreenSaveTimeOut": "900"})

    def test_restore_to_none_removes_the_value_and_keeps_our_wait(self):
        self.theme()
        self.windows(values={"ScreenSaveActive": "1"})
        self.run_part("screensaver")
        self.assertIn("SCRNSAVE.EXE", self.win()["values"])
        r, _ = self.run_part("screensaver", "--restore")
        self.assertEqual(r["status"], "done")
        self.assertIn("none", r["note"])
        v = self.win()["values"]
        self.assertNotIn("SCRNSAVE.EXE", v)
        self.assertEqual(v["ScreenSaveActive"], "1")

    def test_restore_dry_run_and_restore_with_nothing_to_do(self):
        self.theme()
        r, _ = self.run_part("screensaver", "--restore")
        self.assertIn("nothing to put back", r["note"])
        self.windows(values={"SCRNSAVE.EXE": r"C:\x\Old.scr"})
        self.run_part("screensaver")
        before = self.win()["values"]
        r, out = self.run_part("screensaver", "--restore", dry=True)
        self.assertEqual(self.win()["values"], before)
        self.assertIn("[dry run] would set SCRNSAVE.EXE back", out)

    def test_no_video_uses_the_picture_and_says_so(self):
        self.theme(video=False)
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "done")
        self.assertEqual(self.ini()["Video"], "")
        self.assertTrue(self.ini()["Picture"].endswith("lockscreen_2560x1440.jpg"))
        self.assertIn("picture", r["note"])
        self.assertTrue(any("animated backdrop" in n for n in r["notes"]))

    def test_nothing_to_show_is_skipped(self):
        self.theme(video=False, pictures=())
        before = self.tree()
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "skipped")
        self.assertEqual(self.tree(), before)
        self.theme(video=True, pictures=(), saver=False)
        os.remove(os.path.join(self.build, "screensaver", "screensaver.json"))
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "skipped")
        self.assertIn("-Only screensaver", r["note"])

    def test_a_policy_means_by_hand(self):
        self.theme()
        self.windows(values={}, policy={"SCRNSAVE.EXE": r"C:\corp\corp.scr"})
        r, _ = self.run_part("screensaver")
        self.assertEqual(r["status"], "by hand")
        self.assertEqual(self.win()["values"], {})
        self.assertFalse(os.path.exists(self.home))

    def test_a_path_with_spaces_is_given_in_short_form(self):
        self.theme()
        self.home = os.path.join(self.root, "local dir", "Theme Mania")
        self.env["THEME_SCR_HOME"] = self.home
        self.windows(values={}, short=True)
        self.run_part("screensaver")
        value = self.win()["values"]["SCRNSAVE.EXE"]
        self.assertNotIn(" ", value)
        calls = len(self.win()["calls"])
        r, _ = self.run_part("screensaver")                                      # and it knows its own short form again
        self.assertEqual(len(self.win()["calls"]), calls)
        self.assertIn("already set", r["note"])

    def test_an_updated_program_replaces_the_copy_after_a_backup(self):
        self.theme()
        self.run_part("screensaver")
        self.put("shared/ThemeMania.scr", "MZ program v2")
        self.run_part("screensaver")
        self.assertEqual(open(os.path.join(self.home, "ThemeMania.scr")).read(), "MZ program v2")
        kept = [f for f in os.listdir(self.backup) if f.endswith("ThemeMania.scr")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(open(os.path.join(self.backup, kept[0])).read(), "MZ program v1")


class Helpers(unittest.TestCase):
    def test_is_ours(self):
        self.assertTrue(W.is_ours(r"C:\Users\me\AppData\Local\ThemeMania\Screensaver\ThemeMania.scr"))
        self.assertTrue(W.is_ours(r"C:\Users\ME\APPDAT~1\Local\THEMEM~1\SCREEN~1\THEMEM~1.SCR"))
        self.assertFalse(W.is_ours(r"C:\Windows\system32\Mystify.scr"))
        self.assertFalse(W.is_ours(None))
        self.assertFalse(W.is_ours(""))

    def test_pick_picture(self):
        files = [dict(file="b", width=3840, height=2160), dict(file="a", width=2560, height=1440)]
        self.assertEqual(W.pick_picture(files, (2560, 1440))["file"], "a")
        self.assertEqual(W.pick_picture(files, (2561, 1440))["file"], "b")
        self.assertEqual(W.pick_picture(files, (7680, 4320))["file"], "b")
        self.assertIsNone(W.pick_picture([], (1, 1)))

    def test_minutes(self):
        self.assertEqual(W.minutes(600), "10 minutes")
        self.assertEqual(W.minutes(60), "1 minute")
        self.assertEqual(W.minutes(90), "1.5 minutes")


class Builders(unittest.TestCase):
    """the picture maker's fitting, and that the screensaver's source still compiles (when Windows has the compiler)"""

    def test_cover_fills_and_keeps_the_middle(self):
        os.environ.setdefault("THEME", "reactor")
        try:
            import lockscreen as L
        except SystemExit:
            self.skipTest("no themes folder")
        from PIL import Image
        img = Image.new("RGB", (400, 100), (255, 0, 0))
        img.paste((0, 0, 255), (150, 0, 250, 100))                # a blue band in the middle
        out = L.cover(img, (160, 90))
        self.assertEqual(out.size, (160, 90))
        self.assertGreater(out.getpixel((80, 45))[2], 200)
        out = L.cover(Image.new("RGB", (100, 400)), (160, 90))
        self.assertEqual(out.size, (160, 90))
        self.assertEqual(L.frame_of("still_0450.png"), 450)

    def test_screensaver_source_compiles(self):
        import screensaver as S
        if not S.find_csc():
            self.skipTest("no csc.exe on this PC")
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "Test.scr")
            ok, text = S.compile_program(S.SOURCE, out)
            self.assertTrue(ok, text)
            self.assertEqual(open(out, "rb").read(2), b"MZ")
            self.assertFalse(S.stale(S.SOURCE, out))


if __name__ == "__main__":
    unittest.main(verbosity=1, warnings="ignore")
