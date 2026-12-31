"""Tests for the theme creator's engine side (creator.py): getting ffmpeg, the wallpaper prompt, and the AI in words.

    python -I installer/test_creator.py

No AI service is called and nothing comes from the internet: "downloads" are served from a temporary folder.
"""
import hashlib
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                    # "python -I" leaves the script's folder off the path

from PIL import Image  # noqa: E402

import ai_engine  # noqa: E402
import assets  # noqa: E402
import creator  # noqa: E402
import theme_maker as m  # noqa: E402


def temp_settings(folder, engine=None, key=False, model=""):
    s = ai_engine.Settings(os.path.join(folder, f"settings-{time.monotonic_ns()}.json"))
    if engine:
        s.engine = engine
        if key:
            s.set_key(engine, "not-a-real-key-0000")        # made up for the tests; never sent anywhere
        if model:
            s.set_model(engine, model)
    return s


class Ffmpeg(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tm_ffmpeg_test_")
        self.lib = os.path.join(self.tmp, "library")
        os.makedirs(self.lib)
        self.served = os.path.join(self.tmp, "served")
        self._find, self._base, self._part = m.find_ffmpeg, assets.TEST_BASE, assets.PART_SIZE
        m.find_ffmpeg = lambda: None                        # this PC has ffmpeg on PATH: pretend it has not
        assets.TEST_BASE = "file:///" + self.served.replace("\\", "/")
        assets.PART_SIZE = 4096                             # small parts, so the test file comes in several

    def tearDown(self):
        m.find_ffmpeg, assets.TEST_BASE, assets.PART_SIZE = self._find, self._base, self._part
        shutil.rmtree(self.tmp, ignore_errors=True)

    def publish(self, name, data, tag="tools", kind="file", dest="ffmpeg.exe"):
        """what make_package.py does for a theme file: cut it into parts and describe it"""
        src = os.path.join(self.tmp, name)
        with open(src, "wb") as f:
            f.write(data)
        desc = assets.split(src, os.path.join(self.served, tag), f"ffmpeg-{hashlib.sha256(data).hexdigest()[:8]}")
        return dict(desc, tag=tag, kind=kind, dest=dest, what="ffmpeg")

    def test_already_here_downloads_nothing(self):
        m.find_ffmpeg = lambda: r"C:\somewhere\ffmpeg.exe"
        self.assertEqual(creator.ensure_ffmpeg(theme_files={}, library=self.lib), r"C:\somewhere\ffmpeg.exe")

    def test_no_entry_says_so_plainly(self):
        with self.assertRaises(m.ThemeError) as e:
            creator.ensure_ffmpeg(theme_files={"glacial": {"DeskScapes": []}}, library=self.lib, repo="x/y")
        self.assertIn("winget install ffmpeg", str(e.exception))
        self.assertEqual(creator.ffmpeg_items({}), [])

    def test_downloads_a_file_in_parts(self):
        data = os.urandom(10000)
        item = self.publish("ffmpeg.bin", data)
        self.assertGreater(len(item["parts"]), 1)
        seen = []
        exe = creator.ensure_ffmpeg(lambda d, t: seen.append((d, t)), theme_files={"tools/ffmpeg": item},
                                       library=self.lib, repo="owner/repo")
        self.assertEqual(exe, os.path.join(self.lib, "ffmpeg", "ffmpeg.exe"))
        self.assertEqual(open(exe, "rb").read(), data)
        self.assertEqual(seen[-1], (len(data), len(data)))
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(seen, seen[1:])))
        # a second call finds it and downloads nothing (the served files are gone)
        shutil.rmtree(self.served)
        self.assertEqual(creator.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib), exe)

    def test_downloads_a_zip(self):
        z = os.path.join(self.tmp, "z.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("ffmpeg.exe", b"MZ fake ffmpeg")
            zf.writestr("LICENSE.txt", b"licence")
        item = self.publish("ffmpeg.zip", open(z, "rb").read(), kind="zip", dest="anything/else")
        exe = creator.ensure_ffmpeg(theme_files={"tools": {"ffmpeg": [item]}}, library=self.lib, repo="owner/repo")
        self.assertEqual(open(exe, "rb").read(), b"MZ fake ffmpeg")
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "ffmpeg", "LICENSE.txt")))

    def test_dest_cannot_leave_the_ffmpeg_folder(self):
        item = self.publish("f.bin", b"x" * 100, dest="..\\..\\Windows\\evil.exe")
        (got,) = creator.ffmpeg_items({"tools/ffmpeg": item})
        self.assertEqual(got["dest"], os.path.join("ffmpeg", "evil.exe"))

    def test_a_damaged_download_is_refused(self):
        item = self.publish("ffmpeg.bin", os.urandom(6000))
        part = os.path.join(self.served, "tools", item["parts"][0]["name"])
        with open(part, "r+b") as f:
            f.write(b"\0\0\0\0")
        real_sleep, assets.time.sleep = assets.time.sleep, lambda s: None
        try:
            with self.assertRaises(Exception):
                creator.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib, repo="owner/repo")
        finally:
            assets.time.sleep = real_sleep
        self.assertFalse(os.path.exists(os.path.join(self.lib, "ffmpeg", "ffmpeg.exe")))

    def test_a_download_without_ffmpeg_exe_says_so(self):
        item = self.publish("other.bin", b"y" * 500, dest="ffprobe.exe")
        with self.assertRaises(m.ThemeError):
            creator.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib, repo="owner/repo")


class Helpers(unittest.TestCase):
    def test_wallpaper_prompt(self):
        p = creator.wallpaper_prompt("Thunderstorm theme in dark blues.", m.DEFAULT_SEEDS, "Storm")
        for must in ("Thunderstorm theme in dark blues.", "16:9", "No text", "lower third", "#56CEF6", "blue"):
            self.assertIn(must, p)
        self.assertIn("\u201cStorm\u201d", creator.wallpaper_prompt("", None, "Storm"))
        self.assertTrue(creator.wallpaper_prompt("", None, "").startswith("An atmospheric scene."))

    def test_small_paintings_are_enlarged(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.BytesIO()
            Image.new("RGB", (1536, 1024), (30, 60, 90)).save(buf, "PNG")
            path, painted, enlarged = creator.keep_painted(buf.getvalue(), os.path.join(d, "a", "p.png"))
            self.assertEqual((painted, enlarged), ((1536, 1024), True))
            self.assertEqual(Image.open(path).size, (2560, 1440))
            buf = io.BytesIO()
            Image.new("RGB", (3840, 2160), (30, 60, 90)).save(buf, "JPEG")
            path, painted, enlarged = creator.keep_painted(buf.getvalue(), os.path.join(d, "b.png"))
            self.assertEqual((painted, enlarged, Image.open(path).size), ((3840, 2160), False, (3840, 2160)))
            with self.assertRaises(m.ThemeError):
                creator.keep_painted(b"not a picture", os.path.join(d, "c.png"))

    def test_engine_state(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(creator.engine_state(ai_engine, temp_settings(d))[:2], (True, "Ollama"))
            ok, name, why = creator.engine_state(ai_engine, temp_settings(d, "openai"))
            self.assertEqual((ok, why), (False, "OpenAI has no API key yet."))
            self.assertFalse(creator.engine_state(ai_engine, temp_settings(d, "openai", key=True))[0])
            self.assertTrue(creator.engine_state(ai_engine, temp_settings(d, "openai", True, "gpt-5.5"))[0])
            self.assertTrue(creator.engine_state(ai_engine, temp_settings(d, "claude", True))[0])
            self.assertFalse(creator.engine_state(ai_engine, temp_settings(d, "custom"))[0])

    def test_problems_in_words(self):
        say = lambda e: creator.ai_problem(ai_engine, e)   # noqa: E731
        self.assertEqual(say(ai_engine.AiError("OpenAI is busy. Try again in a minute.", ai_engine.BUSY)),
                         "OpenAI is busy. Try again in a minute.")
        self.assertIn("Wait a minute", say(ai_engine.AiError("Too many requests.", ai_engine.BUSY)))
        self.assertIn("word it another way", say(ai_engine.AiError("OpenAI had a fault (500).", ai_engine.THIS_REQUEST)))
        self.assertIn("Settings > AI Engine", say(ai_engine.AiError("Your OpenAI account has no credit left.")))
        self.assertEqual(say(m.ThemeError("Plain words.")), "Plain words.")


if __name__ == "__main__":
    unittest.main()
