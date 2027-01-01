"""Tests for the engine as the app uses it: engine_host.py --serve, spoken to in lines of JSON.

    python -I installer/test_engine_host.py

The settings and the shared folder are temporary; no AI service is called, no light is changed and nothing is downloaded.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ai_engine  # noqa: E402
import assets  # noqa: E402
import engine_host  # noqa: E402


class Serve(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tm_host_test_")
        d = self.tmp.name
        self.served = os.path.join(d, "served")
        env = dict(os.environ, THEME_MANIA_ASSET_BASE="file:///" + self.served.replace("\\", "/").lstrip("/"), THEME_MANIA_SETTINGS=os.path.join(d, "settings.json"), MANIA_SHARED=os.path.join(d, "Mania"))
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
        self.assertIn("claude", [p["id"] for p in hello["providers"]])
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

    def test_an_ai_that_cannot_be_asked_is_said_in_plain_words(self):
        self.ask("save_ai_settings", services={}, engine="openai")
        for call, args in (("ask_json", dict(system="s", user="u", schema={"type": "object"})),
                           ("make_image", dict(prompt="p", width=64, height=36, out=os.path.join(self.tmp.name, "p.png")))):
            error = self.ask(call, **args)["error"]
            self.assertEqual(error["kind"], "theme", call)
            self.assertIn("OpenAI", error["message"])

    def test_a_download_is_installed_with_its_progress(self):
        data = os.urandom(10000)
        with open(os.path.join(self.tmp.name, "f.bin"), "wb") as f:
            f.write(data)
        item = dict(assets.split(os.path.join(self.tmp.name, "f.bin"), os.path.join(self.served, "t"), "f"), tag="t", kind="file", dest=os.path.join("in", "f.exe"))
        seen = []
        self.assertIsNone(self.ask("fetch", lambda name, data: seen.append((name, data["done"])), folder=self.tmp.name, item=item)["result"])
        with open(os.path.join(self.tmp.name, "in", "f.exe"), "rb") as f:
            self.assertEqual(f.read(), data)
        self.assertEqual(seen[-1], ("progress", 10000))


class Words(unittest.TestCase):
    def settings(self, engine=None, key=False, model=""):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        s = ai_engine.Settings(os.path.join(folder.name, "settings.json"))
        if engine:
            s.engine = engine
        if key:
            s.set_key(engine, "not-a-real-key-0000")          # made up for the tests; never sent anywhere
        if model:
            s.set_model(engine, model)
        return s

    def test_engine_state(self):
        state = lambda *a: engine_host.engine_state(ai_engine, self.settings(*a))     # noqa: E731
        self.assertEqual(state()[:2], (True, "Ollama"))
        self.assertEqual(state("openai")[::2], (False, "OpenAI has no API key yet."))
        self.assertFalse(state("openai", True)[0])
        self.assertTrue(state("openai", True, "gpt-5.5")[0])
        self.assertTrue(state("claude", True)[0])
        self.assertFalse(state("custom")[0])

    def test_problems_in_words(self):
        say = lambda e: engine_host.ai_problem(ai_engine, e)   # noqa: E731
        self.assertEqual(say(ai_engine.AiError("OpenAI is busy. Try again in a minute.", ai_engine.BUSY)), "OpenAI is busy. Try again in a minute.")
        self.assertIn("Wait a minute", say(ai_engine.AiError("Too many requests.", ai_engine.BUSY)))
        self.assertIn("word it another way", say(ai_engine.AiError("OpenAI had a fault (500).", ai_engine.THIS_REQUEST)))
        self.assertIn("Settings > AI Engine", say(ai_engine.AiError("Your OpenAI account has no credit left.")))


if __name__ == "__main__":
    unittest.main()
