"""Tests for shared_ai.py, and for ai_engine.Settings using it.  Run with:  python -I installer/test_shared_ai.py

Every file is in a temporary folder; no AI service is called and no real key is used.
"""
import json
import os
import stat
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ai_engine as ai  # noqa: E402
import shared_ai  # noqa: E402

KEY = "test-key-not-real-0123456789"


class Shared(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.own = os.path.join(tmp.name, "settings.json")
        self.shared = shared_ai.SharedAi(os.path.join(tmp.name, "Mania"))
        self.settings = ai.Settings(self.own, self.shared)

    def write_own(self, **data):
        with open(self.own, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def write_shared(self, text):
        os.makedirs(self.shared.folder, exist_ok=True)
        with open(self.shared.path, "w", encoding="utf-8") as f:
            f.write(text)

    def saved(self, path=None):
        with open(path or self.shared.path, encoding="utf-8") as f:
            return json.load(f)

    def test_own_settings_are_brought_in_once(self):
        self.write_own(engine="openai", image_quality="low", app={"keep_in_tray": True}, services={
            "openai": {"key": ai.protect(KEY), "model": "gpt-x", "image_model": "paints"},
            "custom": {"address": "http://localhost:1234/v1"}})
        s = self.settings
        self.assertEqual((s.engine, s.get_key("openai"), s.get_model("openai"), s.get_image_model("openai")),
                         ("openai", KEY, "gpt-x", "paints"))
        self.assertEqual((s.get_address("custom"), s.image_quality), ("http://localhost:1234/v1", "low"))
        data = self.saved()
        self.assertEqual((data["format"], data["engine"], data["services"]["openai"]["imageModel"], data["imageQuality"]),
                         (1, "openai", "paints", "low"))
        self.assertNotIn("claude", data["services"])
        if sys.platform == "win32":
            self.assertNotIn(KEY, json.dumps(data))
        # A cleared key is gone from both files, and does not come back.
        s.set_key("openai", None)
        self.assertIsNone(ai.Settings(self.own, self.shared).get_key("openai"))
        self.assertNotIn("key", self.saved(self.own)["services"]["openai"])
        self.assertEqual(self.saved(self.own)["app"], {"keep_in_tray": True})

    def test_what_another_program_set_is_kept(self):
        self.write_shared(json.dumps({"format": 1, "engine": "ollama", "later": 1, "imported": {"retro-mania": "x"},
                                      "services": {"openai": {"model": "first", "voice": "v"}}}))
        self.write_own(engine="openai", services={"openai": {"model": "second", "image_model": "paints"}})
        s = self.settings
        self.assertEqual((s.engine, s.get_model("openai"), s.get_image_model("openai")), ("openai", "first", "paints"))
        self.assertEqual(self.saved()["engine"], "ollama")          # Retro Mania's engine did not change
        s.engine = "openai"
        self.assertEqual(self.saved()["engine"], "ollama")          # nor by saving the same engine again
        s.engine = "claude"
        data = self.saved()
        self.assertEqual((data["engine"], data["later"], data["services"]["openai"]["voice"]), ("claude", 1, "v"))
        self.assertNotIn("engines", data)

    def test_an_engine_never_chosen_follows_the_suite(self):
        self.assertEqual(self.settings.engine, "ollama")
        self.assertNotIn("engine", self.saved())
        self.write_shared(json.dumps({**self.saved(), "engine": "gemini"}))
        self.assertEqual(self.settings.engine, "gemini")

    def test_a_damaged_or_newer_shared_file_is_left_alone(self):
        for text in ("{ damaged", '{"format": 2, "engine": "claude", "imported": {"theme-mania": "x"}}'):
            self.write_shared(text)
            self.write_own(engine="gemini")
            s = self.settings
            self.assertEqual(s.engine, "gemini")
            s.engine = "openai"
            s.set_key("openai", KEY)
            s.set_model("openai", "m")
            self.assertEqual((s.engine, s.get_key("openai"), s.get_model("openai")), ("openai", KEY, "m"))
            with open(self.shared.path, encoding="utf-8") as f:
                self.assertEqual(f.read(), text)

    def test_odd_values_are_no_error(self):
        self.write_shared('{"engine": 3, "engines": [], "services": "x", "ollama": 1, "imported": 0}')
        s = self.settings
        self.assertEqual(s.engine, "ollama")
        self.assertIsNone(s.get_key("openai"))
        self.assertIsNone(self.shared.ollama)
        s.set_model("openai", "m")
        self.assertEqual(s.get_model("openai"), "m")

    def test_changes_at_once_are_all_kept(self):
        threads = [threading.Thread(target=self.shared.set, args=(f"s{i}", "model", "m")) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self.saved()["services"]), 12)
        self.assertEqual(os.listdir(self.shared.folder), ["ai.json"])

    def test_the_files_named_for_tests_are_not_shared(self):
        self.assertIsNone(ai.Settings(self.own).shared)

    def test_ollama_is_found_where_it_is_recorded_or_in_the_shared_folder(self):
        def install(folder):
            os.makedirs(folder, exist_ok=True)
            open(os.path.join(folder, "ollama.exe"), "w").close()
            return os.path.join(folder, "ollama.exe")
        self.assertIsNone(self.shared.ollama)
        usual = install(os.path.join(self.shared.folder, "ollama"))
        self.assertEqual(self.shared.ollama, usual)
        elsewhere = os.path.join(os.path.dirname(self.own), "library", "ollama")
        self.write_shared(json.dumps({"ollama": {"folder": elsewhere}}))
        self.assertEqual(self.shared.ollama, usual)                  # recorded, but no longer there
        there = install(elsewhere)
        self.assertEqual(self.shared.ollama, there)

    @unittest.skipIf(os.name == "nt", "the stand-in is a script")
    def test_ollama_is_started_when_nothing_answers_and_stopped_again(self):
        folder = os.path.join(self.shared.folder, "ollama")
        os.makedirs(folder)
        exe = os.path.join(folder, "ollama.exe")
        with open(exe, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\necho "$1 $OLLAMA_MODELS" > said\nexec sleep 30\n')
        os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
        said = os.path.join(folder, "said")
        self.assertTrue(shared_ai.start_ollama(exe, lambda: os.path.exists(said) and os.path.getsize(said) > 0, wait=10))
        with open(said, encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "serve " + os.path.join(folder, "models"))
        process = shared_ai._started
        shared_ai.stop_ollama()
        self.assertIsNotNone(process.poll())

        with open(exe, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexit 1\n")
        self.assertFalse(shared_ai.start_ollama(exe, lambda: False, wait=5))


if __name__ == "__main__":
    unittest.main(verbosity=1)
