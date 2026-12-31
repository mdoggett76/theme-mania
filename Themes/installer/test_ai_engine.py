"""Tests for ai_engine.py.  Run with:  python -I installer/test_ai_engine.py

Nothing here talks to a real AI service and no real API key is read or used.
A small web server on 127.0.0.1 plays the part of each service, answering
with the replies a test queues up and remembering what it was sent.  The
settings file lives in a temporary folder.
"""

import base64
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest

# "python -I" leaves the script's own folder off the path, so add it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ai_engine as ai  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"fake picture bytes" * 4
JPEG = b"\xff\xd8\xff\xe0" + b"fake jpeg bytes" * 4
FAKE_KEY = "test-key-not-real-0123456789"
SCHEMA = {"type": "object", "properties": {"name": {"type": "string"}},
          "required": ["name"], "additionalProperties": False}


class Fake(http.server.ThreadingHTTPServer):
    """A pretend AI service.  `queue` holds the replies to give, in order."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), FakeHandler)
        self.queue = []
        self.requests = []
        self.url = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def reply(self, status=200, body=None, raw=None, ctype="application/json", delay=0, location=None):
        """Queues one reply: a dict sent as JSON, or raw bytes."""
        self.queue.append((status, body, raw, ctype, delay, location))

    def reset(self):
        self.queue.clear()
        self.requests.clear()


class FakeHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _serve(self):
        length = int(self.headers.get("Content-Length") or 0)
        sent = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(sent) if sent else None
        except ValueError:
            parsed = None
        self.server.requests.append({"method": self.command, "path": self.path,
                                     "headers": {k.lower(): v for k, v in self.headers.items()}, "body": parsed})
        if self.server.queue:
            status, body, raw, ctype, delay, location = self.server.queue.pop(0)
        else:
            status, body, raw, ctype, delay, location = 500, {"error": {"message": "the test queued no reply"}}, None, "application/json", 0, None
        if delay:
            time.sleep(delay)
        data = raw if raw is not None else json.dumps(body).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if location:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass  # the client gave up waiting, as the too-slow test intends

    do_GET = do_POST = _serve


def chat(content, **more):
    """An OpenAI-style chat completion carrying `content`."""
    return {"choices": [{"message": {"role": "assistant", "content": content, **more}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7}}


def error(message, **more):
    return {"error": {"message": message, **more}}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = Fake()
        cls.folder = tempfile.TemporaryDirectory()
        # Point every built-in service at the pretend one.
        cls._providers = dict(ai.PROVIDERS)
        cls._claude_url = ai.CLAUDE_MESSAGES_URL
        for ident, provider in cls._providers.items():
            if ident != "custom":
                ai.PROVIDERS[ident] = ai.Provider(provider.id, provider.name, cls.fake.url + ("" if ident == "ollama" else "/v1"),
                                                  provider.key_page, provider.needs_key, provider.choice, provider.hint)
        ai.CLAUDE_MESSAGES_URL = cls.fake.url + "/v1/messages"

    @classmethod
    def tearDownClass(cls):
        ai.PROVIDERS.update(cls._providers)
        ai.CLAUDE_MESSAGES_URL = cls._claude_url
        cls.fake.shutdown()
        cls.fake.server_close()
        cls.folder.cleanup()

    def setUp(self):
        self.fake.reset()
        self.path = os.path.join(self.folder.name, self.id().replace(".", "_") + ".json")
        os.environ[ai.SETTINGS_ENV] = self.path
        self.settings = ai.Settings()

    def read(self):
        """The settings file as text ("" when it has not been written)."""
        try:
            with open(self.path, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def cfg(self, service, **more):
        more.setdefault("key", FAKE_KEY if ai.PROVIDERS[service].needs_key else None)
        more.setdefault("model", "test-model")
        return ai.EngineConfig(service=service, **more)

    def fails(self, kind, *words, call):
        """Runs `call`, expects an AiError of the kind, with the words in its message and no key."""
        with self.assertRaises(ai.AiError) as caught:
            call()
        message = caught.exception.message
        self.assertEqual(caught.exception.kind, kind, message)
        for word in words:
            self.assertIn(word, message)
        self.assertNotIn(FAKE_KEY, message)
        return message


class Secrets(Base):
    def test_dpapi_round_trip(self):
        stored = ai.protect("s3cret ключ ✓")
        self.assertTrue(stored.startswith("dpapi:"))
        self.assertNotIn("s3cret", stored)
        self.assertEqual(ai.unprotect(stored), "s3cret ключ ✓")
        self.assertNotEqual(ai.protect("s3cret ключ ✓"), None)

    def test_nothing_and_damage(self):
        self.assertIsNone(ai.protect(""))
        self.assertIsNone(ai.protect(None))
        self.assertIsNone(ai.unprotect(None))
        self.assertIsNone(ai.unprotect("dpapi:not base64 at all!"))
        self.assertIsNone(ai.unprotect("dpapi:" + base64.b64encode(b"made on another PC").decode()))
        stored = ai.protect("abc")
        raw = bytearray(base64.b64decode(stored[6:]))
        raw[-1] ^= 0xFF
        self.assertIsNone(ai.unprotect("dpapi:" + base64.b64encode(bytes(raw)).decode()))


class SettingsFile(Base):
    def test_defaults(self):
        s = self.settings
        self.assertEqual(s.path, ai.default_settings().path)
        self.assertEqual(s.engine, "ollama")
        self.assertEqual(s.get_model("ollama"), "qwen3:8b")
        self.assertEqual(s.get_model("claude"), "claude-opus-5-6")
        self.assertEqual(s.get_model("openai"), "")
        self.assertEqual(s.get_image_model("openai"), "gpt-image-2.6-flare")
        self.assertEqual(s.get_image_model("gemini"), "gemini-2.5-flash-image")
        self.assertIsNone(s.get_key("openai"))
        self.assertEqual(s.image_quality, "high")
        self.assertFalse(os.path.exists(self.path))

    def test_round_trip(self):
        s = self.settings
        s.save_config(ai.EngineConfig("openai", key=FAKE_KEY, model="gpt-x", image_model="gpt-image-2.6-flare"))
        s.save_config(ai.EngineConfig("custom", key=None, model="local", address="http://localhost:1234/v1"), choose=False)
        s.set_image_model("gemini", "gemini-3-pro-image-preview")
        text = self.read()
        self.assertNotIn(FAKE_KEY, text)
        saved = json.loads(text)
        self.assertTrue(saved["services"]["openai"]["key"].startswith("dpapi:"))
        # The usual picture model is not stored; a changed one is.
        self.assertNotIn("image_model", saved["services"]["openai"])
        self.assertEqual(saved["services"]["gemini"]["image_model"], "gemini-3-pro-image-preview")
        again = ai.Settings(self.path)
        self.assertEqual(again.engine, "openai")
        config = again.config()
        self.assertEqual((config.service, config.key, config.model), ("openai", FAKE_KEY, "gpt-x"))
        self.assertNotIn(FAKE_KEY, repr(config))
        self.assertEqual(again.get_address("custom"), "http://localhost:1234/v1")
        again.set_key("openai", None)
        self.assertIsNone(again.get_key("openai"))
        self.assertTrue(ai.supports_images())
        again.engine = "claude"
        self.assertFalse(ai.supports_images())
        again.engine = "gemini"
        self.assertTrue(ai.supports_images())
        for other in ("ollama", "openrouter", "custom"):
            again.engine = other
            self.assertFalse(ai.supports_images())

    def test_keeps_other_values_and_survives_damage(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"window": {"x": 5}}, f)
        self.settings.engine = "gemini"
        self.assertEqual(json.loads(self.read())["window"], {"x": 5})
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{ this is not json")
        self.assertEqual(self.settings.engine, "ollama")
        self.settings.engine = "claude"
        self.assertEqual(ai.Settings(self.path).engine, "claude")

    def test_undecryptable_key_is_none(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"services": {"openai": {"key": "dpapi:AAAA"}}}, f)
        self.assertIsNone(self.settings.get_key("openai"))

    def test_usage_counts_from_many_threads(self):
        threads = [threading.Thread(target=self.settings.record_usage, args=("OpenAI", 10, 5), kwargs={"pictures": i % 2})
                   for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.settings.usage()["OpenAI"],
                         {"requests": 20, "pictures": 10, "tokens_in": 200, "tokens_out": 100})
        self.assertEqual(self.settings.describe_usage(), ["OpenAI: 20 requests, 10 pictures, 200 tokens read, 100 written"])
        self.assertEqual(self.settings.usage("1999-01"), {})


class Addresses(Base):
    def test_endpoint_rules(self):
        ok = ai.endpoint
        self.assertEqual(ok("https://api.example.com/v1/", "/models"), "https://api.example.com/v1/models")
        self.assertEqual(ok("http://localhost:1234/v1", "/x"), "http://localhost:1234/v1/x")
        for local in ("http://127.0.0.1:1", "http://[::1]:1", "http://10.1.2.3", "http://172.16.0.9", "http://192.168.1.5"):
            self.assertIsNotNone(ok(local), local)
        for bad in ("http://api.example.com/v1", "http://8.8.8.8", "http://172.32.0.1", "ftp://localhost", "", "nonsense",
                    "http://localhost.evil.com"):
            self.assertIsNone(ok(bad), bad)

    def test_custom_address_checked(self):
        self.fails(ai.SETUP, "Type the address", call=lambda: ai.ask_json("s", "u", SCHEMA, config=self.cfg("custom", address="")))
        self.fails(ai.SETUP, "must start with https://",
                   call=lambda: ai.ask_json("s", "u", SCHEMA, config=self.cfg("custom", address="http://example.com/v1")))
        self.assertEqual(self.fake.requests, [])


class OpenAiChat(Base):
    def ask(self, service="openai", **more):
        return ai.ask_json("You design palettes.", "A calm sea", SCHEMA, config=self.cfg(service), **more)

    def test_success_and_request_shape(self):
        self.fake.reply(body=chat('{"name": "Sea"}'))
        self.assertEqual(self.ask(), {"name": "Sea"})
        sent = self.fake.requests[0]
        self.assertEqual(sent["path"], "/v1/chat/completions")
        self.assertEqual(sent["headers"]["authorization"], "Bearer " + FAKE_KEY)
        self.assertEqual(sent["body"]["model"], "test-model")
        self.assertEqual(sent["body"]["response_format"]["type"], "json_schema")
        self.assertEqual(sent["body"]["response_format"]["json_schema"]["schema"], SCHEMA)
        self.assertNotIn("temperature", sent["body"])
        self.assertIn("matching this JSON schema", sent["body"]["messages"][0]["content"])
        self.assertEqual(self.settings.usage()["OpenAI"], {"requests": 1, "pictures": 0, "tokens_in": 11, "tokens_out": 7})

    def test_thinking_and_wrapping_stripped(self):
        self.fake.reply(body=chat('<think>{"name": "wrong"}</think> Here you go:\n```json\n{"name": "Right"}\n```'))
        self.assertEqual(self.ask("openrouter"), {"name": "Right"})
        self.fake.reply(body=chat([{"type": "text", "text": '{"name":'}, {"type": "text", "text": '"Parts"}'}]))
        self.assertEqual(self.ask("gemini"), {"name": "Parts"})

    def test_format_fallback_chain(self):
        self.fake.reply(400, error("json_schema is not supported"))
        self.fake.reply(400, error("temperature is not supported with this model"))
        self.fake.reply(body=chat('{"name": "Third"}'))
        self.assertEqual(self.ask(temperature=0.4), {"name": "Third"})
        bodies = [r["body"] for r in self.fake.requests]
        self.assertEqual(bodies[0]["response_format"]["type"], "json_schema")
        self.assertEqual(bodies[1]["response_format"], {"type": "json_object"})
        self.assertNotIn("response_format", bodies[2])
        self.assertEqual([b.get("temperature") for b in bodies], [0.4, 0.4, None])

    def test_refused_every_way(self):
        for _ in range(3):
            self.fake.reply(422, error("no thanks"))
        self.fails(ai.THIS_REQUEST, "refused the request: no thanks", call=self.ask)
        self.assertEqual(len(self.fake.requests), 3)

    def test_picture_sent_in_parts(self):
        self.fake.reply(body=chat('{"name": "Seen"}'))
        ai.ask_json("s", "what is this", SCHEMA, image_png=PNG, config=self.cfg("openai"))
        parts = self.fake.requests[0]["body"]["messages"][1]["content"]
        self.assertEqual(parts[0]["image_url"]["url"], "data:image/png;base64," + base64.b64encode(PNG).decode())
        self.assertEqual(parts[1], {"type": "text", "text": "what is this"})

    def test_401(self):
        self.fake.reply(401, error("Incorrect API key provided: " + FAKE_KEY))
        self.fails(ai.SETUP, "OpenAI refused the API key", "Settings > AI Engine", call=self.ask)
        self.assertEqual(len(self.fake.requests), 1)

    def test_gemini_400_bad_key(self):
        self.fake.reply(400, [error("API key not valid. Please pass a valid API key.")])
        self.fails(ai.SETUP, "Google Gemini refused the API key", call=lambda: self.ask("gemini"))
        self.assertEqual(len(self.fake.requests), 1)

    def test_404(self):
        self.fake.reply(404, error("The model does not exist"))
        self.fails(ai.SETUP, "doesn't know the model test-model", call=self.ask)

    def test_402(self):
        self.fake.reply(402, error("Insufficient credits"))
        self.fails(ai.SETUP, "Your OpenRouter account has no credit left", call=lambda: self.ask("openrouter"))

    def test_429_busy(self):
        self.fake.reply(429, error("Rate limit reached for requests"))
        self.fails(ai.BUSY, "is busy", "Try again in a minute", call=self.ask)

    def test_429_quota(self):
        self.fake.reply(429, error("You exceeded your current quota, please check your plan and billing details."))
        self.fails(ai.SETUP, "no credit left, or has reached its spending limit", "quota", call=self.ask)

    def test_5xx(self):
        self.fake.reply(503, error("The server is overloaded"))
        self.fails(ai.THIS_REQUEST, "couldn't answer (503): The server is overloaded", call=self.ask)
        self.fake.reply(500, raw=b"<html>oops</html>", ctype="text/html")
        self.fails(ai.THIS_REQUEST, "couldn't answer (500).", call=self.ask)

    def test_key_scrubbed_from_service_words(self):
        self.fake.reply(500, error("bad thing happened for key " + FAKE_KEY))
        self.fails(ai.THIS_REQUEST, "(your key)", call=self.ask)

    def test_not_understood_and_refusal(self):
        self.fake.reply(body=chat("I would rather write a poem."))
        self.fails(ai.THIS_REQUEST, "answer wasn't understood", call=self.ask)
        self.fake.reply(body={"unexpected": True})
        self.fails(ai.THIS_REQUEST, "answer wasn't understood", call=self.ask)
        self.fake.reply(body=chat(None, refusal="I can't help with that."))
        self.fails(ai.THIS_REQUEST, "wouldn't answer that", call=self.ask)

    def test_missing_key_and_model(self):
        self.fails(ai.SETUP, "needs your API key", call=lambda: ai.ask_json("s", "u", SCHEMA, config=self.cfg("openai", key="  ")))
        self.fails(ai.SETUP, "Choose a model for OpenAI", call=lambda: ai.ask_json("s", "u", SCHEMA, config=self.cfg("openai", model="")))
        self.assertEqual(self.fake.requests, [])

    def test_custom_needs_no_key(self):
        self.fake.reply(body=chat('{"name": "Local"}'))
        config = self.cfg("custom", address=self.fake.url + "/v1/")
        self.assertEqual(ai.ask_json("s", "u", SCHEMA, config=config), {"name": "Local"})
        self.assertNotIn("authorization", self.fake.requests[0]["headers"])
        self.assertEqual(self.fake.requests[0]["path"], "/v1/chat/completions")

    def test_redirect_not_followed(self):
        self.fake.reply(302, {}, location=self.fake.url + "/elsewhere")
        self.fails(ai.SETUP, "couldn't answer (302)", call=self.ask)
        self.assertEqual(len(self.fake.requests), 1)

    def test_too_slow(self):
        old, ai.TIMEOUT = ai.TIMEOUT, 0.4
        try:
            self.fake.reply(body=chat('{"name": "Late"}'), delay=1.5)
            self.fails(ai.THIS_REQUEST, "OpenAI took too long to answer", call=self.ask)
        finally:
            ai.TIMEOUT = old
            time.sleep(1.3)

    def test_unreachable(self):
        config = self.cfg("custom", address="http://127.0.0.1:9/v1")
        self.fails(ai.SETUP, "Couldn't reach the other service", call=lambda: ai.ask_json("s", "u", SCHEMA, config=config))

    def test_uses_saved_engine(self):
        self.settings.save_config(ai.EngineConfig("gemini", key=FAKE_KEY, model="gemini-test"))
        self.fake.reply(body=chat('{"name": "Saved"}'))
        self.assertEqual(ai.ask_json("s", "u", SCHEMA), {"name": "Saved"})
        self.assertEqual(self.fake.requests[0]["body"]["model"], "gemini-test")
        self.assertIn("Google Gemini", self.settings.usage())


class Claude(Base):
    REPLY = {"content": [{"type": "text", "text": '{"name": "Dusk"}'}], "stop_reason": "end_turn",
             "usage": {"input_tokens": 20, "output_tokens": 9}}

    def ask(self, schema=SCHEMA, **more):
        return ai.ask_json("You design palettes.", "Dusk", schema, config=self.cfg("claude", model=""), **more)

    def test_success_and_request_shape(self):
        self.fake.reply(body=self.REPLY)
        schema = {"type": "object", "properties": {"name": {"type": "string"},
                                                   "sizes": {"type": "array", "maxItems": 5, "minItems": 3,
                                                             "items": {"type": "integer", "minimum": 1, "maximum": 9}},
                                                   "inner": {"type": "object", "properties": {}}},
                  "required": ["name"]}
        self.assertEqual(self.ask(schema, temperature=0.7), {"name": "Dusk"})
        sent = self.fake.requests[0]
        self.assertEqual(sent["path"], "/v1/messages")
        self.assertEqual(sent["headers"]["x-api-key"], FAKE_KEY)
        self.assertEqual(sent["headers"]["anthropic-version"], "2023-06-01")
        self.assertNotIn("authorization", sent["headers"])
        body = sent["body"]
        self.assertEqual(body["model"], "claude-opus-5-6")
        self.assertEqual(body["system"], "You design palettes.")
        self.assertEqual(body["messages"], [{"role": "user", "content": "Dusk"}])
        self.assertNotIn("temperature", body)
        self.assertEqual(body["output_config"]["effort"], "low")
        fmt = body["output_config"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(fmt["schema"]["properties"]["sizes"], {"type": "array", "items": {"type": "integer"}})
        self.assertIs(fmt["schema"]["additionalProperties"], False)
        self.assertIs(fmt["schema"]["properties"]["inner"]["additionalProperties"], False)
        self.assertIn("maxItems", schema["properties"]["sizes"])  # the caller's schema is untouched
        self.assertEqual(self.settings.usage()["Claude"]["tokens_in"], 20)

    def test_picture_before_words(self):
        self.fake.reply(body=self.REPLY)
        self.ask(image_png=PNG)
        content = self.fake.requests[0]["body"]["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                                  "data": base64.b64encode(PNG).decode()}})
        self.assertEqual(content[1], {"type": "text", "text": "Dusk"})

    def test_fallback_without_effort_then_schema(self):
        self.fake.reply(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "effort is not supported"}})
        self.fake.reply(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "output_config.format: bad schema"}})
        self.fake.reply(body=self.REPLY)
        self.assertEqual(self.ask(), {"name": "Dusk"})
        bodies = [r["body"] for r in self.fake.requests]
        self.assertIn("effort", bodies[0]["output_config"])
        self.assertEqual(list(bodies[1]["output_config"]), ["format"])
        self.assertNotIn("output_config", bodies[2])
        self.assertIn("matching this JSON schema", bodies[2]["system"])

    def test_other_400_is_not_retried(self):
        self.fake.reply(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "prompt is too long"}})
        self.fails(ai.SETUP, "Claude couldn't answer: prompt is too long", call=self.ask)
        self.assertEqual(len(self.fake.requests), 1)

    def test_errors(self):
        def err(kind, message):
            return {"type": "error", "error": {"type": kind, "message": message}}
        self.fake.reply(401, err("authentication_error", "invalid x-api-key"))
        self.fails(ai.SETUP, "Claude refused the API key", call=self.ask)
        self.fake.reply(404, err("not_found_error", "model: nope"))
        self.fails(ai.SETUP, "Claude doesn't know the model claude-opus-5-6", call=self.ask)
        self.fake.reply(429, err("rate_limit_error", "slow down"))
        self.fails(ai.BUSY, "Claude is busy", call=self.ask)
        self.fake.reply(529, err("overloaded_error", "Overloaded"))
        self.fails(ai.BUSY, "Claude is busy", call=self.ask)
        self.fake.reply(400, err("invalid_request_error", "Your credit balance is too low to access the API."))
        self.fails(ai.SETUP, "no credits left", call=self.ask)
        self.fake.reply(500, err("api_error", "internal"))
        self.fails(ai.THIS_REQUEST, "Claude couldn't answer (500)", call=self.ask)

    def test_refusal_and_missing_key(self):
        self.fake.reply(body={"content": [], "stop_reason": "refusal"})
        self.fails(ai.THIS_REQUEST, "Claude wouldn't answer that", call=self.ask)
        self.fails(ai.SETUP, "Claude needs your API key",
                   call=lambda: ai.ask_json("s", "u", SCHEMA, config=ai.EngineConfig("claude")))


class Ollama(Base):
    def ask(self, **more):
        return ai.ask_json("sys", "Forest", SCHEMA, config=ai.EngineConfig("ollama"), **more)

    def test_success_and_request_shape(self):
        self.fake.reply(body={"message": {"content": '{"name": "Forest"}'}, "prompt_eval_count": 30, "eval_count": 12})
        self.assertEqual(self.ask(temperature=0.3, image_png=PNG), {"name": "Forest"})
        sent = self.fake.requests[0]
        self.assertEqual(sent["path"], "/api/chat")
        body = sent["body"]
        self.assertEqual((body["model"], body["stream"], body["think"], body["format"]), ("qwen3:8b", False, False, SCHEMA))
        self.assertEqual(body["options"], {"temperature": 0.3, "num_predict": 2000, "num_ctx": 8192})
        self.assertEqual(body["messages"][0], {"role": "system", "content": "sys"})
        self.assertEqual(body["messages"][1]["images"], [base64.b64encode(PNG).decode()])
        self.assertEqual(self.settings.usage()["Ollama"], {"requests": 1, "pictures": 0, "tokens_in": 30, "tokens_out": 12})

    def test_errors(self):
        self.fake.reply(404, {"error": "model 'qwen3:8b' not found"})
        self.fails(ai.SETUP, "Ollama doesn't have the model qwen3:8b yet", call=self.ask)
        self.fake.reply(500, {"error": "boom"})
        self.fails(ai.THIS_REQUEST, "Ollama couldn't answer (500)", call=self.ask)
        self.fake.reply(400, {"error": "no vision"})
        self.fails(ai.SETUP, "can't look at pictures", call=lambda: self.ask(image_png=PNG))
        self.fake.reply(body={"message": {"content": "not json"}})
        self.fails(ai.THIS_REQUEST, "Ollama's answer wasn't understood", call=self.ask)
        config = ai.EngineConfig("ollama", address="http://127.0.0.1:9")
        self.fails(ai.SETUP, "Ollama isn't running", call=lambda: ai.ask_json("s", "u", SCHEMA, config=config))

    def test_running_and_models(self):
        self.fake.reply(body={"version": "0.0.0"})
        self.assertTrue(ai.ollama_running())
        self.assertEqual(self.fake.requests[0]["path"], "/api/version")
        self.assertFalse(ai.ollama_running("http://127.0.0.1:9"))
        self.assertFalse(ai.ollama_running("http://example.com:11434"))
        self.fake.reply(body={"models": [{"name": "qwen3:8b"}, {"name": "gemma3:4b"}]})
        self.assertEqual(ai.list_models(config=ai.EngineConfig("ollama")), ["qwen3:8b", "gemma3:4b"])
        self.fails(ai.SETUP, "Ollama isn't running",
                   call=lambda: ai.list_models(config=ai.EngineConfig("ollama", address="http://127.0.0.1:9")))

    def test_check_login(self):
        self.fake.reply(body={"models": [{"name": "phi4-mini:latest"}]})
        self.fake.reply(body={"message": {"content": '{"reply": "ok"}'}})
        self.assertIn("phi4-mini answered", ai.check_login(config=ai.EngineConfig("ollama", model="phi4-mini")))
        self.fake.reply(body={"models": []})
        self.fails(ai.SETUP, "doesn't have qwen3:8b yet", call=lambda: ai.check_login(config=ai.EngineConfig("ollama")))


class Models(Base):
    def test_openai_list_hides_non_chat(self):
        self.fake.reply(body={"data": [{"id": i} for i in (
            "gpt-b", "gpt-a", "text-embedding-3-small", "whisper-1", "gpt-image-2.6-flare", "dall-e-3", "tts-1",
            "omni-moderation-latest", "gpt-realtime", "sora-2", "gpt-a")]})
        self.assertEqual(ai.list_models(config=self.cfg("openai")), ["gpt-a", "gpt-b"])
        sent = self.fake.requests[0]
        self.assertEqual((sent["method"], sent["path"]), ("GET", "/v1/models"))
        self.assertEqual(sent["headers"]["authorization"], "Bearer " + FAKE_KEY)

    def test_gemini_names_trimmed(self):
        self.fake.reply(body={"models": [{"name": "models/gemini-pro-x"}, {"name": "models/imagen-4"}, {"name": "models/aqa"}]})
        self.assertEqual(ai.list_models(config=self.cfg("gemini")), ["gemini-pro-x"])

    def test_errors(self):
        self.fake.reply(401, error("bad key"))
        self.fails(ai.SETUP, "OpenAI refused the API key", call=lambda: ai.list_models(config=self.cfg("openai")))
        self.fake.reply(500, error("oops"))
        self.fails(ai.SETUP, "couldn't list its models (500)", "still type a model's name",
                   call=lambda: ai.list_models(config=self.cfg("openai")))

    def test_claude_list_is_fixed(self):
        self.assertEqual(ai.list_models(config=self.cfg("claude", model="claude-mine")),
                         ["claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5", "claude-sonnet-5-5",
                          "claude-haiku-5-5", "claude-mine"])
        self.assertEqual(self.fake.requests, [])

    def test_check_login_with_typed_values(self):
        self.fake.reply(body=chat('{"reply": "ok"}'))
        self.assertEqual(ai.check_login(config=self.cfg("openai")), "The login details are valid. OpenAI answered.")
        self.assertNotIn(FAKE_KEY, self.read())
        self.fake.reply(401, error("nope"))
        self.fails(ai.SETUP, "refused the API key", call=lambda: ai.check_login(config=self.cfg("openai")))
        self.fake.reply(body=Claude.REPLY)
        self.assertEqual(ai.check_login(config=self.cfg("claude")), "The login details are valid. Claude answered.")


class Pictures(Base):
    def paint(self, service="openai", width=2560, height=1440, **more):
        return ai.make_image("A misty forest at dawn", width, height, config=self.cfg(service), **more)

    def test_sizes(self):
        size = ai.picture_request_size
        self.assertEqual(size("openai", 2560, 1440), "2560x1440")
        self.assertEqual(size("openai", 3840, 2160), "3840x2160")
        self.assertEqual(size("openai", 1920, 1080), "1920x1088")
        self.assertEqual(size("openai", 7680, 4320), "3840x2160")
        self.assertEqual(size("gemini", 2560, 1440), "16:9")
        self.assertEqual(size("gemini", 3440, 1440), "21:9")
        self.assertEqual(size("gemini", 1920, 1200), "3:2")
        self.assertEqual(size("gemini", 1080, 1920), "9:16")
        for w, h in ((5120, 1440), (640, 480), (800, 600), (1366, 768), (3840, 1600), (1080, 1920), (100, 5000), (3839, 2161)):
            a, b = map(int, size("openai", w, h).split("x"))
            self.assertTrue(a % 16 == 0 and b % 16 == 0 and max(a, b) <= 3840, (w, h, a, b))
            self.assertTrue(655_360 <= a * b <= 8_294_400, (w, h, a, b))
            self.assertTrue(max(a, b) / min(a, b) <= 3.0, (w, h, a, b))

    def test_openai_b64(self):
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(PNG).decode()}],
                              "usage": {"input_tokens": 40, "output_tokens": 4000}})
        self.assertEqual(self.paint(), PNG)
        sent = self.fake.requests[0]
        self.assertEqual(sent["path"], "/v1/images/generations")
        self.assertEqual(sent["headers"]["authorization"], "Bearer " + FAKE_KEY)
        self.assertEqual(sent["body"], {"model": "gpt-image-2.6-flare", "prompt": "A misty forest at dawn", "n": 1,
                                        "size": "2560x1440", "quality": "high"})
        self.assertEqual(self.settings.usage()["OpenAI"], {"requests": 1, "pictures": 1, "tokens_in": 40, "tokens_out": 4000})

    def test_quality_and_model_can_be_changed(self):
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(JPEG).decode()}]})
        picture = ai.make_image("p", 1920, 1080, quality="low", config=self.cfg("openai", image_model="my-image-model"))
        self.assertEqual((picture, ai.image_kind(picture)), (JPEG, "jpeg"))
        self.assertEqual((self.fake.requests[0]["body"]["quality"], self.fake.requests[0]["body"]["model"]), ("low", "my-image-model"))
        self.settings.save_config(ai.EngineConfig("openai", key=FAKE_KEY, model="m", image_model="saved-image", image_quality="medium"))
        self.fake.reply(body={"data": [{"b64_json": "data:image/png;base64," + base64.b64encode(PNG).decode()}]})
        self.assertEqual(ai.make_image("p", 1920, 1080), PNG)
        self.assertEqual((self.fake.requests[1]["body"]["quality"], self.fake.requests[1]["body"]["model"]), ("medium", "saved-image"))

    def test_gemini_request(self):
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(PNG).decode()}]})
        self.assertEqual(self.paint("gemini"), PNG)
        self.assertEqual(self.fake.requests[0]["body"], {
            "model": "gemini-2.5-flash-image", "prompt": "A misty forest at dawn", "n": 1,
            "response_format": "b64_json", "extra_body": {"google": {"aspect_ratio": "16:9"}}})

    def test_url_is_downloaded_without_the_key(self):
        self.fake.reply(body={"data": [{"url": self.fake.url + "/files/picture.png"}]})
        self.fake.reply(raw=PNG, ctype="image/png")
        self.assertEqual(self.paint(), PNG)
        fetch = self.fake.requests[1]
        self.assertEqual((fetch["method"], fetch["path"]), ("GET", "/files/picture.png"))
        self.assertNotIn("authorization", fetch["headers"])

    def test_url_download_fails(self):
        self.fake.reply(body={"data": [{"url": self.fake.url + "/gone.png"}]})
        self.fake.reply(404, raw=b"gone", ctype="text/plain")
        self.fails(ai.THIS_REQUEST, "answered without a picture", call=self.paint)
        self.fake.reply(body={"data": [{"url": "http://example.com/insecure.png"}]})
        self.fails(ai.THIS_REQUEST, "answered without a picture", call=self.paint)

    def test_200_without_picture(self):
        for body in ({"data": []}, {"created": 1}, {"data": [{"revised_prompt": "x"}]}, {"data": [{"b64_json": ""}]}):
            self.fake.reply(body=body)
            self.fails(ai.THIS_REQUEST, "OpenAI answered without a picture", call=self.paint)
        self.fake.reply(body={"data": [], "error": {"message": "No image was generated"}})
        self.fails(ai.THIS_REQUEST, "answered without a picture: No image was generated", call=self.paint)
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(b"this is plain text").decode()}]})
        self.fails(ai.THIS_REQUEST, "isn't a picture", call=self.paint)
        self.assertEqual(self.settings.usage()["OpenAI"]["pictures"], 0)

    def test_parameter_errors_fall_back(self):
        self.fake.reply(400, error("Invalid value: '2560x1440'. Supported values are: '1024x1024', '1536x1024'.",
                                   type="invalid_request_error", param="size", code="invalid_value"))
        self.fake.reply(400, error("Additional properties are not allowed ('quality' was unexpected)", param="quality"))
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(PNG).decode()}]})
        self.assertEqual(self.paint(), PNG)
        bodies = [r["body"] for r in self.fake.requests]
        self.assertEqual([(b.get("size"), b.get("quality")) for b in bodies],
                         [("2560x1440", "high"), ("1536x1024", "high"), ("1536x1024", None)])

    def test_gemini_parameter_error_falls_back(self):
        self.fake.reply(400, [error('Invalid JSON payload received. Unknown name "extra_body": Cannot find field.')])
        self.fake.reply(body={"data": [{"b64_json": base64.b64encode(PNG).decode()}]})
        self.assertEqual(self.paint("gemini"), PNG)
        self.assertNotIn("extra_body", self.fake.requests[1]["body"])

    def test_every_form_refused(self):
        for _ in range(4):
            self.fake.reply(400, error("Unsupported parameter", param="n"))
        self.fails(ai.THIS_REQUEST, "refused to make the picture: Unsupported parameter", call=self.paint)
        self.assertEqual(len(self.fake.requests), 4)

    def test_content_refusal_is_not_retried(self):
        self.fake.reply(400, error("Your request was rejected by the safety system.", type="image_generation_user_error",
                                   code="moderation_blocked"))
        self.fails(ai.THIS_REQUEST, "OpenAI refused to make the picture", "safety system", "wording", call=self.paint)
        self.assertEqual(len(self.fake.requests), 1)
        self.fake.reset()
        self.fake.reply(400, error("The prompt was blocked because it may violate our content policy."))
        self.fails(ai.THIS_REQUEST, "Google Gemini refused to make the picture", call=lambda: self.paint("gemini"))
        self.assertEqual(len(self.fake.requests), 1)

    def test_unexplained_400_is_not_retried(self):
        self.fake.reply(400, error("Something about this request is wrong."))
        self.fails(ai.THIS_REQUEST, "couldn't make the picture (400)", call=self.paint)
        self.assertEqual(len(self.fake.requests), 1)

    def test_status_errors(self):
        self.fake.reply(401, error("bad key " + FAKE_KEY))
        self.fails(ai.SETUP, "refused the API key", call=self.paint)
        self.fake.reply(400, error("API key not valid. Please pass a valid API key."))
        self.fails(ai.SETUP, "Google Gemini refused the API key", call=lambda: self.paint("gemini"))
        self.fake.reply(404, error("no such model"))
        self.fails(ai.SETUP, "doesn't know the picture model gpt-image-2.6-flare", call=self.paint)
        self.fake.reply(429, error("Rate limit reached"))
        self.fails(ai.BUSY, "is busy", call=self.paint)
        self.fake.reply(429, error("Billing hard limit has been reached"))
        self.fails(ai.SETUP, "no credit left", call=self.paint)
        self.fake.reply(502, raw=b"bad gateway", ctype="text/plain")
        self.fails(ai.THIS_REQUEST, "couldn't answer (502)", call=self.paint)

    def test_other_engines_cannot_paint(self):
        for service in ("ollama", "claude", "openrouter"):
            self.assertFalse(ai.supports_images(config=self.cfg(service)))
            self.fails(ai.SETUP, "can't make pictures", "OpenAI or Google Gemini", call=lambda: self.paint(service))
        self.assertFalse(ai.supports_images(config=self.cfg("custom", address=self.fake.url)))
        self.assertTrue(ai.supports_images(config=self.cfg("openai")))
        self.assertTrue(ai.supports_images(config=self.cfg("gemini")))
        self.assertEqual(self.fake.requests, [])


class RealOllama(unittest.TestCase):
    """The one call allowed to leave the tests: is a real Ollama running on this PC?"""

    def test_version_only(self):
        running = ai.ollama_running("http://localhost:11434")
        self.assertIn(running, (True, False))
        print(f"\n(real Ollama on this PC is {'running' if running else 'not running'})", file=sys.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
