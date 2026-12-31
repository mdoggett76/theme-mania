"""Tests for the engine as the app uses it: engine_host.py --serve, spoken to in lines of JSON.

    python -I installer/test_engine_host.py

The settings, the shared folder and the themes are temporary; no AI service is called and no light is changed.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from PIL import Image  # noqa: E402


class Serve(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tm_host_test_")
        d = self.tmp.name
        env = dict(os.environ, THEME_MANIA_SETTINGS=os.path.join(d, "settings.json"), MANIA_SHARED=os.path.join(d, "Mania"))
        self.engine = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "engine_host.py"), "--serve"], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.number = 0

    def tearDown(self):
        self.engine.stdin.close()
        code = self.engine.wait(30)                          # it ends by itself once the app has gone
        self.engine.stdout.close()
        self.tmp.cleanup()
        self.assertEqual(code, 0)

    def send(self, **message):
        self.engine.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
        self.engine.stdin.flush()

    def ask(self, call, happened=None, **args):
        self.number += 1
        self.send(id=self.number, call=call, args=args)
        while True:
            m = json.loads(self.engine.stdout.readline())
            self.assertEqual(m["id"], self.number)
            if "event" not in m:
                return m
            if happened:
                happened(m["event"], m["data"])

    def test_answers_and_refusals(self):
        hello = self.ask("hello")["result"]
        self.assertEqual(hello["protocol"], 1)
        got = self.ask("expand", seeds=dict(hello["default_seeds"], text="#222222"))["result"]      # text nobody could read
        self.assertEqual(got["seeds"]["text"].lower(), "#222222")
        self.assertNotEqual(got["corrected"]["text"].lower(), "#222222")
        self.assertTrue(got["notes"])
        self.assertEqual(self.ask("check_name", name="  Zz   Test ")["result"], {"name": "Zz Test", "slug": "my-zz-test"})
        self.assertEqual(self.ask("check_name", name="?")["error"]["kind"], "theme")
        self.assertEqual(self.ask("nothing_of_the_kind")["error"]["kind"], "other")

    def test_a_line_that_is_not_json_does_no_harm(self):
        self.engine.stdin.write(b"what?\n\n")
        self.assertIn("result", self.ask("hello"))

    def test_settings_are_saved(self):
        self.ask("save_ai_settings", services={"openai": {"model": "gpt-x"}}, engine="openai", image_quality="low")
        s = self.ask("ai_settings")["result"]
        self.assertEqual((s["engine"], s["image_quality"], s["services"]["openai"]["model"]), ("openai", "low", "gpt-x"))
        state = self.ask("ai_state")["result"]
        self.assertEqual((state["ready"], state["why"]), (False, "OpenAI has no API key yet."))

    def test_the_moving_preview_plays_until_it_is_stopped(self):
        picture = os.path.join(self.tmp.name, "p.png")
        Image.new("RGB", (320, 180), (20, 60, 90)).save(picture)
        frames = []

        def happened(name, data):
            frames.append(data["jpeg"])
            if len(frames) == 3:
                self.send(cancel=self.number)
        got = self.ask("play_motion", happened, path=picture, effects=["snow"], seconds=4)
        self.assertEqual(got["error"]["kind"], "cancelled")
        self.assertGreaterEqual(len(frames), 3)


if __name__ == "__main__":
    unittest.main()
