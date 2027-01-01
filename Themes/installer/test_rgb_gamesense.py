"""Tests for rgb_gamesense.py.  Run with:  python -I installer/test_rgb_gamesense.py

Nothing is sent to the real SteelSeries GG: a stand-in web server on this PC plays GG and records what it is sent,
and a temporary coreProps.json points at it.
"""
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import unittest

# "python -I" leaves the script's own folder off the path, so add it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rgb_gamesense as g  # noqa: E402

COLOURS = dict(primary="#FF8000", secondary="#0040FF", surface="#101828")
NAME_OK = re.compile(r"^[A-Z0-9_-]+$")


class FakeGG:
    """A stand-in GG: records every POST, and like GG refuses events for a game it has not been told about."""

    def __init__(self):
        fake = self
        self.requests = []           # (endpoint, payload)
        self.bound = False
        self.refuse = {}             # endpoint -> (status, text)

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                endpoint = self.path.lstrip("/")
                fake.requests.append((endpoint, json.loads(body), self.headers.get("Content-Type")))
                status, text = fake.refuse.get(endpoint, (200, "{}"))
                if status == 200:
                    if endpoint == "bind_game_event":
                        fake.bound = True
                    elif endpoint == "remove_game":
                        fake.bound = False
                    elif endpoint in ("game_event", "game_heartbeat") and not fake.bound:
                        status, text = 400, '{"error":"That game is not registered"}'
                data = text.encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def address(self):
        return f"127.0.0.1:{self.port}"

    def endpoints(self):
        return [r[0] for r in self.requests]

    def last(self, endpoint):
        return [r[1] for r in self.requests if r[0] == endpoint][-1]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.props = os.path.join(self.tmp.name, "coreProps.json")
        self.gg = FakeGG()
        self.addCleanup(self.gg.close)
        self.point_at(self.gg.address)
        self.addCleanup(lambda: setattr(g, "_keeper", None))

    def point_at(self, address):
        with open(self.props, "w", encoding="utf-8") as f:
            json.dump({"encryptedAddress": "127.0.0.1:1", "address": address}, f)

    def keeper(self, **kw):
        kw.setdefault("props_path", self.props)
        kw.setdefault("timeout", 0.4)
        kw.setdefault("clock", Clock())
        return g.Keeper(COLOURS, **kw)


class Finding(Base):
    def test_address_is_read_afresh(self):
        self.assertEqual(g.read_address(self.props), self.gg.address)
        self.point_at("127.0.0.1:4321")
        self.assertEqual(g.read_address(self.props), "127.0.0.1:4321")

    def test_bad_or_missing_props(self):
        self.assertIsNone(g.read_address(os.path.join(self.tmp.name, "none.json")))
        for bad in ('{"address": "example.com:80"}', '{"address": 5}', "not json", '{"address":"127.0.0.1:x"}', "[]"):
            with open(self.props, "w") as f:
                f.write(bad)
            self.assertIsNone(g.read_address(self.props), bad)

    def test_available(self):
        self.assertTrue(g.available(self.props))
        self.assertEqual(self.gg.requests, [])                     # available() sends nothing
        self.gg.close()
        self.assertFalse(g.available(self.props, timeout=0.5))
        self.assertFalse(g.available(os.path.join(self.tmp.name, "none.json")))


class Colours(unittest.TestCase):
    def test_forms(self):
        want = dict(primary=(255, 128, 0), secondary=(0, 64, 255), surface=(16, 24, 40))
        self.assertEqual(g.colours_from(COLOURS), want)
        self.assertEqual(g.colours_from(["#FF8000", (0, 64, 255), "#101828"]), want)
        self.assertEqual(g.colours_from(dict(GREEN=(255, 128, 0), GRAD_END=(0, 64, 255), BG_2=(16, 24, 40),
                                             RED=(1, 1, 1))), want)
        self.assertEqual(g.colours_from(dict(GREEN=(255, 128, 0), RED=(0, 64, 255), BG_1=(16, 24, 40))), want)
        with self.assertRaises(ValueError):
            g.colours_from(dict(primary="#fff"))

    def test_a_built_themes_colours_are_read(self):
        with tempfile.TemporaryDirectory() as library:
            folder = os.path.join(library, "build", "mountains")
            os.makedirs(folder)
            os.makedirs(os.path.join(library, "build", "installer"))
            with open(os.path.join(folder, "palette.json"), "w", encoding="utf-8") as f:
                json.dump({"format": 1, "slug": "mountains", "values": {"GREEN": [236, 243, 252], "GRAD_END": [1, 2, 3], "BG_2": [4, 5, 6]}}, f)
            self.assertEqual(g.theme_slugs(library), ["mountains"])
            self.assertEqual(g.colours_from("mountains", library), dict(primary=(236, 243, 252), secondary=(1, 2, 3), surface=(4, 5, 6)))
            for bad in ("no-such-theme", "..", "../build/mountains", ""):
                with self.assertRaises(ValueError):
                    g.theme_colours(bad, library)

    def test_led_colours_are_dimmed(self):
        led = g.led_colours(g.colours_from(COLOURS), 0.5)
        self.assertEqual(led["primary"], (128, 64, 0))
        self.assertEqual(max(led["surface"]), g.SURFACE_GLOW)       # lifted to a glow, hue kept
        self.assertLess(led["surface"][0], led["surface"][2])
        self.assertLessEqual(max(g.led_colours(g.colours_from(COLOURS))["primary"]), 255 * g.BRIGHTNESS + 1)
        g.led_colours(dict(primary=(0, 0, 0), secondary=(0, 0, 0), surface=(0, 0, 0)))    # black: no error

    def test_zone_names(self):
        self.assertEqual([g.zone_name(n) for n in (1, 12, 17, 20, 24, 99, 100, 103)],
                         ["one", "twelve", "seventeen", "twenty", "twenty-four", "ninety-nine", "one-hundred",
                          "one-hundred-three"])


class Payloads(unittest.TestCase):
    def check_colour(self, c):
        self.assertEqual(set(c), {"red", "green", "blue"})
        self.assertTrue(all(isinstance(v, int) and 0 <= v <= 255 for v in c.values()))

    def test_metadata(self):
        m = g.metadata_payload()
        self.assertEqual((m["game"], m["game_display_name"], m["developer"]), ("THEME_MANIA", "Theme Mania",
                                                                                "Theme Mania"))
        self.assertTrue(1000 <= m["deinitialize_timer_length_ms"] <= 60000)
        self.assertGreater(m["deinitialize_timer_length_ms"], g.INTERVAL * 1000 * 2)   # one lost send is survived

    def test_bind_and_event_agree(self):
        led = g.led_colours(g.colours_from(COLOURS))
        b, e = g.bind_payload(), g.event_payload(led, 7)
        for p in (b, e):
            self.assertRegex(p["game"], NAME_OK)
            self.assertRegex(p["event"], NAME_OK)
            json.dumps(p)
        self.assertTrue(b["value_optional"])
        self.assertEqual(e["data"]["value"], 7)
        frame = e["data"]["frame"]
        seen = set()
        for h in b["handlers"]:
            if h["device-type"] == "rgb-per-key-zones":
                self.assertEqual(h, {"device-type": "rgb-per-key-zones", "mode": "bitmap"})
                continue
            self.assertEqual(set(h), {"device-type", "zone", "mode", "context-frame-key"})
            self.assertEqual(h["mode"], "context-color")
            self.check_colour(frame[h["context-frame-key"]])       # every handler's colour is in the event
            self.assertNotIn((h["device-type"], h["zone"]), seen)  # no zone is lit twice
            seen.add((h["device-type"], h["zone"]))
        types = {h["device-type"] for h in b["handlers"]}
        self.assertEqual(types, {"rgb-per-key-zones", "keyboard", "mouse", "headset", "indicator"}
                         | {f"rgb-{n}-zone" for n in (1, 2, 3, 5, 8, 12, 17, 24, 103)})
        for n in g.ZONE_COUNTS:
            self.assertEqual(sum(h["device-type"] == f"rgb-{n}-zone" for h in b["handlers"]), n)
        self.assertEqual(len(frame["bitmap"]), 132)
        self.assertTrue(all(len(c) == 3 and all(0 <= v <= 255 for v in c) for c in frame["bitmap"]))

    def test_spread_runs_primary_to_secondary(self):
        led = g.led_colours(g.colours_from(COLOURS))
        frame = g.event_payload(led)["data"]["frame"]
        as_tuple = lambda c: (c["red"], c["green"], c["blue"])     # noqa: E731
        self.assertEqual(as_tuple(frame["z12-1"]), led["primary"])
        self.assertEqual(as_tuple(frame["z12-12"]), led["secondary"])
        self.assertEqual(as_tuple(frame["z103-103"]), led["secondary"])
        bm = frame["bitmap"]
        self.assertEqual(tuple(bm[22]), led["primary"])            # second row, left
        self.assertEqual(tuple(bm[43]), led["secondary"])          # second row, right
        self.assertEqual(bm[22:44], bm[110:132])                   # rows alike below the function row
        self.assertNotEqual(bm[0:22], bm[22:44])

    def test_static_handlers(self):
        led = g.led_colours(g.colours_from(COLOURS))
        hs = g.bind_payload(led)["handlers"]
        self.assertEqual(len(hs), len(g.handlers()))
        for h in hs[1:]:
            self.assertEqual(set(h), {"device-type", "zone", "mode", "color"})
            self.assertEqual(h["mode"], "color")
            self.check_colour(h["color"])
        mouse = {h["zone"]: h["color"] for h in hs if h["device-type"] == "mouse"}
        self.assertEqual(mouse["wheel"], g._static(led["primary"]))
        self.assertEqual(mouse["logo"], g._static(led["secondary"]))


class Keeping(Base):
    def test_first_step_registers_then_sends(self):
        k = self.keeper()
        self.assertEqual(k.step(), g.INTERVAL)
        self.assertEqual(self.gg.endpoints(), ["game_metadata", "bind_game_event", "game_event"])
        self.assertTrue(all(r[2] == "application/json" for r in self.gg.requests))
        self.assertEqual(self.gg.last("game_metadata"), g.metadata_payload())
        self.assertEqual(self.gg.last("bind_game_event"), g.bind_payload())
        self.assertEqual(k.state, "on")
        k.step()
        k.step()
        self.assertEqual(self.gg.endpoints()[3:], ["game_event", "game_event"])   # registered once only
        values = [r[1]["data"]["value"] for r in self.gg.requests if r[0] == "game_event"]
        self.assertEqual(values, [1, 2, 3])
        self.assertEqual(k.sends, 3)

    def test_cadence(self):
        clock, sent, waits = Clock(), [], []
        k = None

        def wait(seconds):
            waits.append(seconds)
            sent.append(clock.now)
            clock.now += seconds
            if len(waits) == 6:
                k._stopping = True

        k = self.keeper(clock=clock, wait=wait)
        k.run()                                                     # in this thread: no real waiting
        self.assertEqual(waits, [10.0] * 6)
        self.assertEqual([b - a for a, b in zip(sent, sent[1:])], [10.0] * 5)
        self.assertEqual(self.gg.endpoints().count("game_event"), 6)
        self.assertLess(g.INTERVAL, 15)                             # inside GameSense's default timeout
        self.assertEqual(k.state, "stopped")

    def test_slow_send_does_not_stretch_the_interval(self):
        clock = Clock()
        k = self.keeper(clock=clock)
        real = g.post

        def slow(*a, **kw):
            clock.now += 1.0                                        # every request takes a second
            return real(*a, **kw)

        g.post = slow
        self.addCleanup(lambda: setattr(g, "post", real))
        self.assertEqual(k.step(), 7.0)                             # three requests: 10 - 3
        self.assertEqual(k.step(), 9.0)

    def test_gg_restart_on_a_new_port(self):
        k = self.keeper()
        k.step()
        old = self.gg
        old.close()
        self.assertEqual(k.step(), g.INTERVAL)                      # GG gone: first quiet retry after 10 s
        self.assertEqual(k.state, "waiting")
        new = FakeGG()
        self.addCleanup(new.close)
        self.assertNotEqual(new.port, old.port)
        self.point_at(new.address)
        self.assertEqual(k.step(), g.INTERVAL)
        self.assertEqual(new.endpoints(), ["game_metadata", "bind_game_event", "game_event"])
        self.assertEqual((k.state, k.failures, k.address), ("on", 0, new.address))

    def test_gg_forgets_us_on_the_same_port(self):
        k = self.keeper()
        k.step()
        self.gg.bound = False                                       # e.g. removed in GG's own window
        k.step()
        self.assertEqual(k.state, "refused")
        k.step()
        self.assertEqual(self.gg.endpoints()[-3:], ["game_metadata", "bind_game_event", "game_event"])
        self.assertEqual(k.state, "on")

    def test_gg_absent_backs_off_quietly(self):
        os.remove(self.props)
        said = []
        k = self.keeper(log=said.append)
        self.assertEqual([k.step() for _ in range(6)], [10.0, 20.0, 40.0, 60.0, 60.0, 60.0])
        self.assertEqual((k.state, k.failures, k.sends), ("waiting", 6, 0))
        self.assertEqual(len(said), 1)                              # said once, not every time
        self.assertEqual(self.gg.requests, [])
        self.point_at(self.gg.address)                              # GG starts
        self.assertEqual(k.step(), g.INTERVAL)
        self.assertEqual(k.state, "on")

    def test_gg_not_listening(self):
        self.gg.close()
        k = self.keeper(timeout=0.5)
        self.assertEqual(k.step(), 10.0)
        self.assertEqual(k.state, "waiting")

    def test_refused_bind(self):
        self.gg.refuse["bind_game_event"] = (400, '{"error":"Too many games registered recently"}')
        k = self.keeper()
        self.assertEqual(k.step(), 10.0)
        self.assertEqual(k.state, "refused")
        self.assertIn("Too many games", k.last_error)
        self.assertNotIn("game_event", self.gg.endpoints())

    def test_change_of_theme(self):
        k = self.keeper()
        k.step()
        k.set_colours(dict(primary="#00FF00", secondary="#FF0000", surface="#202020"))
        k.step()
        self.assertEqual(self.gg.endpoints().count("bind_game_event"), 1)        # no need to bind again
        self.assertEqual(self.gg.last("game_event")["data"]["frame"]["primary"],
                         {"red": 0, "green": round(255 * g.BRIGHTNESS), "blue": 0})

    def test_static_binds_again_on_change(self):
        k = self.keeper(static=True)
        k.step()
        k.step()
        self.assertEqual(self.gg.endpoints().count("bind_game_event"), 1)
        self.assertEqual(self.gg.last("bind_game_event")["handlers"][1]["mode"], "color")
        k.set_colours(dict(primary="#00FF00", secondary="#FF0000", surface="#202020"))
        k.step()
        self.assertEqual(self.gg.endpoints().count("bind_game_event"), 2)

    def test_thread_stop_sends_stop_game(self):
        k = self.keeper(interval=0.05)
        k.start()
        for _ in range(200):
            if k.sends >= 3:
                break
            threading.Event().wait(0.02)
        self.assertGreaterEqual(k.sends, 3)
        self.assertTrue(k.stop())
        self.assertFalse(k.is_alive())
        self.assertEqual(self.gg.requests[-1][:2], ("stop_game", {"game": "THEME_MANIA"}))
        self.assertEqual(k.state, "stopped")

    def test_stops_itself_when_the_app_is_no_longer_running(self):
        alive = [True, True, False]
        k = self.keeper(running=lambda: alive.pop(0), wait=lambda s: None)
        k.run()
        self.assertEqual(self.gg.endpoints().count("game_event"), 2)
        self.assertEqual(self.gg.endpoints()[-1], "stop_game")

    def test_stop_with_gg_absent(self):
        k = self.keeper()
        os.remove(self.props)
        self.assertFalse(k.stop())


class Simple(Base):
    def test_apply_stop_remove(self):
        k = g.apply(COLOURS, running=True, props_path=self.props, interval=0.05)
        self.assertTrue(k.is_alive())
        for _ in range(200):
            if k.sends:
                break
            threading.Event().wait(0.02)
        self.assertIs(g.apply(dict(primary="#00FF00", secondary="#FF0000", surface="#202020")), k)   # same Keeper
        for _ in range(200):
            if self.gg.last("game_event")["data"]["frame"]["primary"]["red"] == 0:
                break
            threading.Event().wait(0.02)
        self.assertEqual(self.gg.last("game_event")["data"]["frame"]["primary"]["red"], 0)
        self.assertTrue(g.stop(self.props))
        self.assertFalse(k.is_alive())
        self.assertEqual(self.gg.endpoints()[-1], "stop_game")
        self.assertTrue(g.remove(self.props))
        self.assertEqual(self.gg.requests[-1][:2], ("remove_game", {"game": "THEME_MANIA"}))
        self.assertEqual(self.gg.endpoints()[-2], "stop_game")

    def test_apply_once(self):
        k = g.apply(COLOURS, running=False, props_path=self.props)
        self.assertFalse(k.is_alive())
        self.assertEqual(self.gg.endpoints(), ["game_metadata", "bind_game_event", "game_event"])
        self.assertIsNone(g._keeper)

    def test_heartbeat(self):
        self.assertFalse(g.heartbeat(self.props))                   # not registered: GG refuses, no error raised
        g.apply(COLOURS, running=False, props_path=self.props)
        self.assertTrue(g.heartbeat(self.props))
        self.assertEqual(self.gg.requests[-1][:2], ("game_heartbeat", {"game": "THEME_MANIA"}))

    def test_nothing_raises_without_gg(self):
        none = os.path.join(self.tmp.name, "none.json")
        self.assertFalse(g.stop(none))
        self.assertFalse(g.remove(none))
        self.assertFalse(g.heartbeat(none))
        s = g.status(none)
        self.assertEqual((s["address"], s["available"], s["props"]), (None, False, None))
        self.assertEqual(g.status(self.props)["available"], True)
        self.assertEqual(self.gg.requests, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
