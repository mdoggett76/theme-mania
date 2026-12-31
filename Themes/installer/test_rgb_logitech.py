"""Tests for rgb_logitech.py.  Run with:  python -I installer/test_rgb_logitech.py

Logitech G HUB's DLL is never loaded: a stand-in object plays it and records every call made to it, with the
thread that made it. No light changes.
"""
import os
import sys
import tempfile
import threading
import unittest

# "python -I" leaves the script's own folder off the path, so add it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rgb_gamesense as g  # noqa: E402
import rgb_logitech as lg  # noqa: E402

COLOURS = dict(primary="#FF8000", secondary="#0040FF", surface="#101828")
LED = g.led_colours(g.colours_from(COLOURS))
PRIMARY, SECONDARY = lg.percent(LED["primary"]), lg.percent(LED["secondary"])


class FakeDll:
    """A stand-in for sdk_legacy_led_x64.dll: notes each call, and answers as it is told to."""

    def __init__(self):
        self.calls = []              # (name, arguments)
        self.threads = []            # the thread each call was made on
        self.answers = {}            # name -> what it returns (default True)
        self.zones = (0, 1)          # the zones this "mouse" has
        self.ready = False

    def __getattr__(self, name):
        if not name.startswith("LogiLed"):
            raise AttributeError(name)

        def call(*args):
            self.calls.append((name, args))
            self.threads.append(threading.current_thread())
            if name == "LogiLedShutdown":
                self.ready = False
                return None
            if name in self.answers:
                answer = self.answers[name]
            elif name == "LogiLedSetLightingForTargetZone":
                answer = args[1] in self.zones
            else:
                answer = True
            if name == "LogiLedInitWithName" and answer:
                self.ready = True
            return answer
        return call

    def names(self):
        return [c[0] for c in self.calls]

    def last(self, name):
        return [c[1] for c in self.calls if c[0] == name][-1]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


SEND = ["LogiLedSetTargetDevice", "LogiLedSetLighting", "LogiLedSetTargetDevice", "LogiLedSetLightingFromBitmap",
        "LogiLedSetTargetDevice"] + ["LogiLedSetLightingForTargetZone"] * len(lg.MOUSE_ZONES)
INIT = ["LogiLedInitWithName", "LogiLedSetTargetDevice", "LogiLedSaveCurrentLighting"]


class Base(unittest.TestCase):
    def setUp(self):
        self.dll = FakeDll()
        self.loaded = []
        self.hub = True
        self.pauses = []
        self.addCleanup(lambda: setattr(lg, "_keeper", None))

    def loader(self, path):
        self.loaded.append(path)
        return self.dll

    def options(self, **kw):
        kw.setdefault("dll_path", r"X:\fake\sdk_legacy_led_x64.dll")
        kw.setdefault("loader", self.loader)
        kw.setdefault("hub_running", lambda: self.hub)
        kw.setdefault("pause", self.pauses.append)
        return kw

    def keeper(self, **kw):
        kw.setdefault("clock", Clock())
        return lg.Keeper(COLOURS, **self.options(**kw))

    def wait_for(self, test, what):
        for _ in range(300):
            if test():
                return
            threading.Event().wait(0.01)
        self.fail("timed out waiting for " + what)


class Finding(unittest.TestCase):
    def test_registry_first_then_the_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg, folder = os.path.join(tmp, "reg.dll"), os.path.join(tmp, "folder.dll")
            for p in (reg, folder):
                open(p, "wb").close()
            self.assertEqual(lg.find_dll(lambda: reg, lambda: [folder]), reg)
            self.assertEqual(lg.find_dll(lambda: None, lambda: [folder]), folder)
            self.assertEqual(lg.find_dll(lambda: os.path.join(tmp, "gone.dll"), lambda: [folder]), folder)
            self.assertIsNone(lg.find_dll(lambda: None, lambda: [os.path.join(tmp, "gone.dll")]))
            self.assertIsNone(lg.find_dll(lambda: "reg.dll", lambda: []))             # not a full path: never loaded
            self.assertIsNone(lg.find_dll(lambda: os.path.join(tmp, "x.txt"), lambda: []))

            def broken():
                raise OSError("no registry")
            self.assertIsNone(lg.find_dll(broken, lambda: [folder]))                  # never raises
            self.assertTrue(lg.available(reg))
            self.assertFalse(lg.available(os.path.join(tmp, "gone.dll")))

    def test_folder_names_match_the_process(self):
        self.assertTrue(all(p.endswith(r"LGHUB\sdks\sdk_legacy_led_x64.dll") for p in lg._folder_paths(64)))
        self.assertTrue(all(p.endswith(r"LGHUB\sdks\sdk_legacy_led_x86.dll") for p in lg._folder_paths(32)))
        self.assertTrue(lg._folder_paths())

    def test_status_loads_nothing(self):
        s = lg.status(r"X:\none\sdk.dll")
        self.assertEqual((s["dll"], s["available"], s["keeper"], s["zones"]), (None, False, None, {}))
        self.assertIn(s["hub_running"], (True, False, None))

    def test_signatures(self):
        self.assertEqual(lg.SIGNATURES["LogiLedSetLighting"][0], (lg.ctypes.c_int,) * 3)
        self.assertEqual(len(lg.SIGNATURES["LogiLedSetLightingForTargetZone"][0]), 5)
        self.assertIsNone(lg.SIGNATURES["LogiLedShutdown"][1])
        self.assertEqual((lg.LOGI_DEVICETYPE_ALL, lg.MOUSE), (7, 3))


class Colours(unittest.TestCase):
    def test_colours_are_rgb_gamesense_s(self):
        self.assertIs(lg.colours_from, g.colours_from)
        self.assertIs(lg.led_colours, g.led_colours)
        self.assertEqual(lg.BRIGHTNESS, g.BRIGHTNESS)

    def test_percentages(self):
        self.assertEqual(lg.percent((255, 128, 0)), (100, 50, 0))
        self.assertEqual(lg.percent((0, 1, 254)), (0, 0, 100))
        self.assertEqual(PRIMARY, (90, 45, 0))                      # #FF8000 at the usual 90% brightness
        for c in ((0, 0, 0), (255, 255, 255), (300, -5, 12)):
            self.assertTrue(all(isinstance(v, int) and 0 <= v <= 100 for v in lg.percent(c)))

    def test_bitmap(self):
        bm = lg.bitmap(LED)
        self.assertIsInstance(bm, bytes)
        self.assertEqual(len(bm), 21 * 6 * 4)
        key = lambda row, col: tuple(bm[(row * 21 + col) * 4:(row * 21 + col) * 4 + 4])   # noqa: E731
        r, gr, b = LED["primary"]
        self.assertEqual(key(1, 0), (b, gr, r, 255))                # blue, green, red, alpha
        r, gr, b = LED["secondary"]
        self.assertEqual(key(5, 20), (b, gr, r, 255))
        self.assertEqual(bm[21 * 4:42 * 4], bm[105 * 4:126 * 4])    # rows alike below the function row
        self.assertNotEqual(bm[:21 * 4], bm[21 * 4:42 * 4])


class Keeping(Base):
    def test_first_step_initialises_then_sends(self):
        k = self.keeper()
        self.assertEqual(k.step(), lg.INTERVAL)
        self.assertEqual(self.loaded, [r"X:\fake\sdk_legacy_led_x64.dll"])
        self.assertEqual(self.dll.names(), INIT + SEND)
        self.assertEqual(self.dll.calls[0], ("LogiLedInitWithName", (b"Theme Mania",)))
        self.assertEqual(self.pauses, [lg.SETTLE])                  # the wait after init, before any colour
        self.assertEqual(self.dll.calls[1], ("LogiLedSetTargetDevice", (lg.LOGI_DEVICETYPE_ALL,)))
        self.assertEqual(self.dll.last("LogiLedSetLighting"), PRIMARY)
        targets = [c[1][0] for c in self.dll.calls[3:] if c[0] == "LogiLedSetTargetDevice"]
        self.assertEqual(targets, [7, 4, 7])                        # all, per-key for the picture, all again
        self.assertEqual(self.dll.last("LogiLedSetLightingFromBitmap"), (lg.bitmap(LED),))
        zones = [c[1] for c in self.dll.calls if c[0] == "LogiLedSetLightingForTargetZone"]
        self.assertEqual(zones, [(lg.MOUSE, 1) + PRIMARY, (lg.MOUSE, 0) + SECONDARY, (lg.MOUSE, 2) + SECONDARY])
        self.assertEqual(k.zones, {1: True, 0: True, 2: False})     # a zone the mouse lacks is not a failure
        self.assertEqual((k.state, k.sends, k.failures), ("on", 1, 0))
        k.step()
        k.step()
        self.assertEqual(self.dll.names(), INIT + SEND * 3)         # initialised once only
        self.assertEqual(k.sends, 3)
        for name, args in self.dll.calls:                           # every number sent is a percentage
            if name in ("LogiLedSetLighting", "LogiLedSetLightingForTargetZone"):
                self.assertTrue(all(0 <= v <= 100 for v in args[-3:]), (name, args))

    def test_cadence(self):
        clock, waits = Clock(), []
        k = None

        def wait(seconds):
            waits.append(seconds)
            clock.now += seconds
            if len(waits) == 6:
                k._stopping = True

        k = self.keeper(clock=clock, wait=wait)
        k.run()                                                     # in this thread: no real waiting
        self.assertEqual(waits, [10.0] * 6)
        self.assertEqual(self.dll.names().count("LogiLedSetLighting"), 6)
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])
        self.assertEqual((k.state, k.released), ("stopped", True))

    def test_hub_not_running_backs_off_quietly(self):
        self.dll.answers["LogiLedInitWithName"] = False
        self.hub = False
        said = []
        k = self.keeper(log=said.append)
        self.assertEqual([k.step() for _ in range(6)], [10.0, 20.0, 40.0, 60.0, 60.0, 60.0])
        self.assertEqual((k.state, k.failures, k.sends), ("waiting", 6, 0))
        self.assertEqual(len(said), 1)                              # said once, not every time
        self.assertEqual(self.dll.names(), ["LogiLedInitWithName"] * 6)     # nothing else is called, no shutdown
        self.assertEqual(len(self.loaded), 1)                       # the DLL is loaded once
        del self.dll.answers["LogiLedInitWithName"]                 # G HUB starts
        self.hub = True
        self.assertEqual(k.step(), lg.INTERVAL)
        self.assertEqual((k.state, k.failures), ("on", 0))

    def test_hub_running_but_refusing(self):
        self.dll.answers["LogiLedInitWithName"] = False
        k = self.keeper()
        self.assertEqual(k.step(), 10.0)
        self.assertEqual(k.state, "refused")
        self.assertIn("LogiLedInitWithName", k.last_error)

    def test_hub_restart(self):
        k = self.keeper()
        k.step()
        self.dll.answers["LogiLedSetLighting"] = False              # G HUB has gone: the calls fail
        self.hub = False
        n = len(self.dll.calls)
        self.assertEqual(k.step(), 10.0)
        self.assertEqual(k.state, "waiting")
        self.assertEqual(self.dll.names()[n:], ["LogiLedSetTargetDevice", "LogiLedSetLighting", "LogiLedShutdown"])
        self.dll.answers["LogiLedInitWithName"] = False
        self.assertEqual(k.step(), 20.0)
        self.dll.answers.clear()                                    # G HUB is back
        self.hub = True
        n = len(self.dll.calls)
        self.assertEqual(k.step(), lg.INTERVAL)
        self.assertEqual(self.dll.names()[n:], INIT + SEND)         # initialised afresh, saved afresh
        self.assertEqual((k.state, k.failures), ("on", 0))

    def test_no_dll_and_a_dll_that_will_not_load(self):
        def broken(path):
            raise OSError("not a valid Win32 application")
        k = self.keeper(loader=broken)
        self.assertEqual(k.step(), 10.0)                            # nothing is raised
        self.assertIn("could not be loaded", k.last_error)
        self.assertFalse(k.stop())
        real = lg.find_dll
        lg.find_dll = lambda: None
        self.addCleanup(lambda: setattr(lg, "find_dll", real))
        k = self.keeper(dll_path=None, hub_running=lambda: False)
        self.assertEqual(k.step(), 10.0)
        self.assertEqual((k.state, self.loaded), ("waiting", []))
        self.assertIn("not found", k.last_error)

    def test_a_dll_that_raises_is_survived(self):
        class Bad(FakeDll):
            def __getattr__(self, name):
                if name == "LogiLedSetLighting":
                    def boom(*a):
                        raise OSError("access violation")
                    return boom
                return super().__getattr__(name)
        self.dll = Bad()
        k = self.keeper()
        self.assertEqual(k.step(), 10.0)
        self.assertEqual(k.state, "refused")
        self.assertEqual(self.dll.names()[-1], "LogiLedShutdown")

    def test_change_of_theme(self):
        k = self.keeper()
        k.step()
        k.set_colours(dict(primary="#00FF00", secondary="#FF0000", surface="#202020"))
        k.step()
        self.assertEqual(self.dll.names().count("LogiLedInitWithName"), 1)
        self.assertEqual(self.dll.last("LogiLedSetLighting"), (0, 90, 0))
        self.assertEqual(self.dll.last("LogiLedSetLightingForTargetZone"), (lg.MOUSE, 2, 90, 0, 0))

    def test_stop_restores_then_shuts_down(self):
        k = self.keeper()
        k.step()
        self.assertTrue(k.stop())
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])
        self.assertEqual(k.state, "stopped")
        n = len(self.dll.calls)
        self.assertTrue(k.stop())                                   # a second stop calls nothing
        self.assertEqual(len(self.dll.calls), n)

    def test_stop_before_anything_was_initialised(self):
        k = self.keeper()
        self.assertFalse(k.stop())
        self.assertEqual(self.dll.calls, [])

    def test_everything_is_called_on_the_keeper_s_thread(self):
        k = self.keeper(interval=0.02, clock=lg.time.monotonic)
        k.start()
        self.wait_for(lambda: k.sends >= 3, "three sends")
        k.set_colours(dict(primary="#00FF00", secondary="#FF0000", surface="#202020"))      # from this thread
        self.wait_for(lambda: self.dll.last("LogiLedSetLighting") == (0, 90, 0), "the new colours")
        self.assertTrue(k.stop())                                   # asked from this thread...
        self.assertFalse(k.is_alive())
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])
        self.assertEqual(set(self.dll.threads), {k})                # ...done, like every other call, on the Keeper's
        self.assertNotIn(threading.current_thread(), self.dll.threads)
        self.assertFalse(self.dll.ready)

    def test_stops_itself_when_the_app_is_no_longer_running(self):
        alive = [True, True, False]
        k = self.keeper(running=lambda: alive.pop(0), wait=lambda s: None)
        k.run()
        self.assertEqual(self.dll.names().count("LogiLedSetLighting"), 2)
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])

    def test_a_thread_stuck_in_the_dll_is_left_alone(self):
        gate = threading.Event()

        class Slow(FakeDll):
            def __getattr__(self, name):
                call = super().__getattr__(name)
                if name == "LogiLedSetLighting":
                    def slow(*a):
                        gate.wait(5)
                        return call(*a)
                    return slow
                return call
        self.dll = Slow()
        real = lg.JOIN
        lg.JOIN = 0.1
        self.addCleanup(lambda: setattr(lg, "JOIN", real))
        k = self.keeper()
        k.start()
        self.wait_for(lambda: "LogiLedSaveCurrentLighting" in self.dll.names(), "the init")
        self.assertFalse(k.stop())                                  # it does not call the DLL from this thread
        self.assertNotIn(threading.current_thread(), self.dll.threads)
        gate.set()
        k.join(2)
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])
        self.assertEqual(set(self.dll.threads), {k})


class Simple(Base):
    def test_apply_and_stop(self):
        k = lg.apply(COLOURS, **self.options(interval=0.02))
        self.assertTrue(k.is_alive())
        self.wait_for(lambda: k.sends, "the first send")
        self.assertIs(lg.apply(dict(primary="#00FF00", secondary="#FF0000", surface="#202020")), k)    # same Keeper
        self.wait_for(lambda: self.dll.last("LogiLedSetLighting") == (0, 90, 0), "the new colours")
        self.assertEqual(lg.status(r"X:\none.dll")["keeper"], "on")
        self.assertTrue(lg.stop())
        self.assertFalse(k.is_alive())
        self.assertEqual(self.dll.names()[-2:], ["LogiLedRestoreLighting", "LogiLedShutdown"])
        self.assertEqual(self.dll.names().count("LogiLedInitWithName"), 1)
        self.assertEqual(set(self.dll.threads), {k})
        self.assertFalse(lg.stop())                                 # nothing left to stop

    def test_apply_once_holds_without_sending_again(self):
        k = lg.apply(COLOURS, running=False, **self.options(interval=0.01))
        self.wait_for(lambda: k.sends, "the send")
        threading.Event().wait(0.1)
        self.assertEqual((k.sends, k.is_alive()), (1, True))
        self.assertTrue(lg.stop())
        self.assertEqual(self.dll.names(), INIT + SEND + ["LogiLedRestoreLighting", "LogiLedShutdown"])

    def test_a_replaced_keeper_shuts_down_first(self):
        k1 = lg.apply(COLOURS, **self.options(interval=0.02))
        self.wait_for(lambda: k1.sends, "the first send")
        k2 = lg.apply(COLOURS, **self.options(interval=0.02, brightness=0.5))
        self.assertIsNot(k1, k2)
        self.wait_for(lambda: k2.sends, "the second keeper's send")
        names = self.dll.names()
        self.assertLess(names.index("LogiLedShutdown"), len(names) - 1 - names[::-1].index("LogiLedInitWithName"))
        lg.stop()
        self.assertFalse(self.dll.ready)

    def test_nothing_raises_without_g_hub(self):
        self.assertFalse(lg.stop())
        self.dll.answers["LogiLedInitWithName"] = False
        k = lg.apply(COLOURS, **self.options(interval=0.02, hub_running=lambda: False))
        self.wait_for(lambda: k.failures, "a failed try")
        self.assertEqual(k.state, "waiting")
        self.assertFalse(lg.stop())                                 # nothing was held, nothing to give back
        self.assertNotIn("LogiLedShutdown", self.dll.names())
        with self.assertRaises(ValueError):
            lg.apply(dict(primary="#fff"))                          # bad colours are the caller's mistake, as before

    def test_command_line_stop_and_bad_theme(self):
        self.assertEqual(lg.main(["stop"]), 0)
        self.assertEqual(lg.main(["apply", "no-such-theme"]), 2)
        self.assertEqual(self.dll.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
