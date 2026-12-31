"""Logitech RGB lighting in a theme's colours, through Logitech G HUB's LED Illumination SDK.

    python -I installer/rgb_logitech.py status
    python -I installer/rgb_logitech.py apply <slug> [--seconds N] [--brightness 0.75]
    python -I installer/rgb_logitech.py stop

THE LIGHTS FOLLOW THE THEME ONLY WHILE THEME MANIA IS RUNNING (in the notification area).
As with SteelSeries (rgb_gamesense.py) that is how the SDK works: the lighting belongs to the program that has
the SDK initialised. LogiLedShutdown "restores the last saved lighting", and G HUB takes the lights back when
the program goes away. Nothing is written to the devices or to the user's G HUB profiles.

How it works
    G HUB installs a small DLL ("Legacy Logitech LED SDK Wrapper DLL") that passes the calls on to G HUB:
        C:\\Program Files\\LGHUB\\sdks\\sdk_legacy_led_x64.dll   (and _x86.dll)
    and records it in the registry at
        HKLM\\SOFTWARE\\Classes\\CLSID\\{a6519e67-7632-4375-afdf-caa889744403}\\ServerBinary
    (the 64-bit view names the x64 DLL, the 32-bit view the x86 one). It is loaded with ctypes and called so:
        LogiLedInitWithName("Theme Mania")      take the lights (G HUB must be running); False when it cannot
        LogiLedSetTargetDevice(ALL)             monochrome, RGB and per-key devices alike
        LogiLedSaveCurrentLighting()            so that the user's lighting can be given back
        LogiLedSetLighting(r, g, b)             every device: the primary accent (percentages, 0-100)
        LogiLedSetLightingFromBitmap(bytes)     per-key keyboards: 21 x 6 keys, 4 bytes each (blue, green, red,
                                                alpha), the gradient from left to right
        LogiLedSetLightingForTargetZone(Mouse, zone, r, g, b)    see MOUSE_ZONES
        LogiLedRestoreLighting(), LogiLedShutdown()              on stop: the user's own lighting comes back
    The colours are sent again every INTERVAL seconds. That costs nothing, brings a mouse that woke up or was
    plugged in back into line, and is how a restarted G HUB is noticed (the calls start to return False): the
    SDK is then shut down and initialised again, at growing intervals while G HUB is away.

One thread
    Every call into the DLL (loading it included) is made on the Keeper's own thread, and stop() only asks that
    thread to restore and shut down. Logitech's documentation does not say whether the SDK is tied to the
    thread that initialised it; other wrappers treat it as not safe to call from two threads at once. One
    thread is right under either reading. The SDK serves one program at a time: when a second program
    initialises it, "the latest one will take over control".

What the user may have to do
    G HUB's settings must allow programs to use the SDK: the tick box "Allow games and applications to control
    illumination" (Logitech Gaming Software called it "Allow games to control illumination"). The name comes
    from users' reports of G HUB, not from Logitech's reference, and the wording may differ between versions.
    Tested on the owner's PC (29 Dec 2026, G HUB 43.8.44, a Lightspeed mouse): the mouse changed only after
    "Windows Settings" was turned off in G HUB under the device's LIGHTSYNC settings; no option named "Allow
    games and applications to control illumination" was reported there.
    Windows 11's Dynamic Lighting (Settings > Personalisation > Dynamic Lighting) takes the LEDs away from
    G HUB altogether while it is switched on for the device; then nothing sent here shows.

What is known and what is assumed is set out beside each constant below. Standard library only; the colours
and their brightness are rgb_gamesense's (colours_from, led_colours), so both makes of device match.

Used from the app
    keeper = rgb_logitech.apply("mountains")       # or a theme_maker Palette, seeds, or three colours
    rgb_logitech.apply("lava")                     # theme changed: the same Keeper carries on with new colours
    rgb_logitech.stop()                            # on exit: the user's own G HUB lighting comes back
"""
import argparse
import ctypes
import os
import struct
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:             # "python -I" leaves the script's own folder off the path
    sys.path.insert(0, HERE)

from rgb_gamesense import (BRIGHTNESS, _mix, _spread, colours_from, led_colours,  # noqa: E402
                           theme_colours, theme_slugs)

NAME = b"Theme Mania"                # shown by G HUB as the program in control (const char[], per the SDK header)
CLSID = "{a6519e67-7632-4375-afdf-caa889744403}"
REG_KEY = "SOFTWARE\\Classes\\CLSID\\" + CLSID + "\\ServerBinary"
HUB_PROCESS = "lghub_agent.exe"      # G HUB's background program, the part the DLL talks to (seen on this PC)
INTERVAL = 10.0                      # seconds between sends
MAX_BACKOFF = 60.0                   # longest wait between tries while G HUB is not there
SETTLE = 0.5                         # wait after init: "do not call LogiLedSetLighting immediately after init"
JOIN = 3.0                           # how long stop() waits for the Keeper's thread to give the lights back

# From the SDK's header (LogitechLEDLib.h, SDK 9.00), as published in generated bindings of it:
LOGI_DEVICETYPE_MONOCHROME, LOGI_DEVICETYPE_RGB, LOGI_DEVICETYPE_PERKEY_RGB = 1, 2, 4
LOGI_DEVICETYPE_ALL = 7
KEYBOARD, MOUSE, MOUSEMAT, HEADSET, SPEAKER = 0, 3, 4, 8, 14         # LogiLed::DeviceType
BITMAP_COLUMNS, BITMAP_ROWS, BITMAP_BYTES_PER_KEY = 21, 6, 4         # LOGI_LED_BITMAP_*: 504 bytes in all

# Which colour goes to which zone of a mouse. ASSUMED, to be settled by a look at a real mouse: the header gives
# no zone numbers, the one published example lights mouse zone 1, and Logitech's zone tables (from memory) have
# zone 0 as the "primary" light (wheel or DPI lights) and zone 1 as the logo. The whole-device colour sent
# first is the primary accent, so a mouse with a single light, or with zones numbered otherwise, is still lit
# in a colour of the theme whatever this table says.
MOUSE_ZONES = ((1, "primary"), (0, "secondary"), (2, "secondary"))

# name -> (argument types, result type). Signatures from the header; every one of these names is among the
# DLL's exports on this PC (read from its export table without loading it).
SIGNATURES = {
    "LogiLedInitWithName": ((ctypes.c_char_p,), ctypes.c_bool),
    "LogiLedSetTargetDevice": ((ctypes.c_int,), ctypes.c_bool),
    "LogiLedSaveCurrentLighting": ((), ctypes.c_bool),
    "LogiLedSetLighting": ((ctypes.c_int,) * 3, ctypes.c_bool),
    "LogiLedSetLightingFromBitmap": ((ctypes.c_char_p,), ctypes.c_bool),
    "LogiLedSetLightingForTargetZone": ((ctypes.c_int,) * 5, ctypes.c_bool),
    "LogiLedRestoreLighting": ((), ctypes.c_bool),
    "LogiLedShutdown": ((), None),
}


class NotRunning(Exception):
    """G HUB is not installed, not running, or did not take the request."""


# ====================================================================== finding G HUB
def _registry_path(wow64_32=None):
    """The DLL G HUB registered for a process of this (or the given) word size, or None."""
    try:
        import winreg
    except ImportError:
        return None
    if wow64_32 is None:
        wow64_32 = struct.calcsize("P") == 4
    view = winreg.KEY_WOW64_32KEY if wow64_32 else winreg.KEY_WOW64_64KEY
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REG_KEY, 0, winreg.KEY_READ | view) as key:
            value, kind = winreg.QueryValueEx(key, None)
    except OSError:
        return None
    return value if kind == winreg.REG_SZ and isinstance(value, str) and value.strip() else None


def _folder_paths(bits=None):
    """Where the DLL is in a default installation: <Program Files>\\LGHUB\\sdks\\."""
    bits = bits or struct.calcsize("P") * 8
    name = "sdk_legacy_led_x64.dll" if bits == 64 else "sdk_legacy_led_x86.dll"
    out = []
    for var in ("ProgramW6432", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            p = os.path.join(base, "LGHUB", "sdks", name)
            if p not in out:
                out.append(p)
    return out or [os.path.join(r"C:\Program Files", "LGHUB", "sdks", name)]


def find_dll(registry=_registry_path, folders=_folder_paths):
    """The full path of G HUB's LED SDK DLL for this process (64- or 32-bit), or None. The registry value first,
    then G HUB's own folder. Only a file that exists, by a full path, is ever returned (and so ever loaded)."""
    try:
        candidates = [registry()] + list(folders())
    except Exception:  # noqa: BLE001
        candidates = []
    for p in candidates:
        if p and os.path.isabs(p) and p.lower().endswith(".dll") and os.path.isfile(p):
            return p
    return None


def hub_running(process=HUB_PROCESS):
    """True when G HUB's background program is running (a look at the list of processes; G HUB is not spoken
    to). None when that cannot be told."""
    try:
        from ctypes import wintypes

        class Entry(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                        ("szExeFile", ctypes.c_wchar * 260)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
        k.Process32FirstW.argtypes = k.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
        k.CloseHandle.argtypes = (wintypes.HANDLE,)
        snap = k.CreateToolhelp32Snapshot(0x2, 0)                       # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return None
        try:
            e = Entry()
            e.dwSize = ctypes.sizeof(Entry)
            more = k.Process32FirstW(snap, ctypes.byref(e))
            while more:
                if e.szExeFile.lower() == process.lower():
                    return True
                more = k.Process32NextW(snap, ctypes.byref(e))
            return False
        finally:
            k.CloseHandle(snap)
    except Exception:  # noqa: BLE001
        return None


def available(dll_path=None):
    """True when G HUB's LED SDK is installed on this PC. Loads nothing and sends nothing: G HUB may still be
    closed, in which case the Keeper waits for it (see Keeper.state and status())."""
    return bool(dll_path and os.path.isfile(dll_path)) if dll_path else find_dll() is not None


installed = available


def load(path):
    """Loads the DLL (by its full path) and declares the functions used. Raises NotRunning when that fails."""
    try:
        dll = ctypes.CDLL(path)
        for name, (args, result) in SIGNATURES.items():
            fn = getattr(dll, name)
            fn.argtypes, fn.restype = args, result
    except (OSError, AttributeError) as e:
        raise NotRunning(f"G HUB's lighting DLL could not be loaded ({path}): {e}") from None
    return dll


# ====================================================================== colours
def percent(colour):
    """(r, g, b) 0-255 -> the SDK's percentages, 0-100."""
    return tuple(max(0, min(100, round(v * 100 / 255))) for v in colour)


def bitmap(led):
    """The per-key keyboard picture: 21 x 6 keys, row by row from the top left, four bytes a key (blue, green,
    red, alpha). As rgb_gamesense.bitmap: the gradient runs left to right, primary to gradient end, and the top
    (function) row leans towards the surface."""
    row = _spread(led, BITMAP_COLUMNS)
    top = [_mix(c, led["surface"], 0.45) for c in row]
    out = bytearray()
    for r in range(BITMAP_ROWS):
        for red, green, blue in (top if r == 0 else row):
            out += bytes((blue, green, red, 255))
    return bytes(out)


# ====================================================================== the keeper
class Keeper(threading.Thread):
    """Keeps the Logitech devices in a theme's colours for as long as it runs.

    Its thread loads the DLL, initialises the SDK, sends the colours every `interval` seconds (10) and, when
    asked to stop, restores the user's lighting and shuts the SDK down: every call into the DLL is made on this
    one thread. While G HUB is closed, or refuses, it tries again quietly at growing intervals (10, 20, 40, then
    every 60 seconds) and never raises. When G HUB restarts the calls fail; the SDK is shut down and initialised
    again.

    The lights therefore follow the theme only while the program owning this Keeper (Theme Mania, in the
    notification area) is running.

    colours      anything colours_from() accepts
    running      optional callable; the Keeper stops by itself (releasing the lights) once it returns False
    once         send once and then only hold the lights until stop(): nothing is sent again
    dll_path     the DLL to load (default: find_dll())
    loader       for tests: loader(path) gives the object whose LogiLed... functions are called
    hub_running  for tests: is G HUB's background program running (tells "waiting" from "refused")
    clock, wait, pause   for tests: clock() gives seconds; wait(seconds) pauses between sends; pause(seconds)
                 is the short wait after init
    """

    def __init__(self, colours, *, interval=INTERVAL, brightness=BRIGHTNESS, running=None, once=False,
                 dll_path=None, loader=load, hub_running=hub_running, clock=time.monotonic, wait=None,
                 pause=time.sleep, settle=SETTLE, log=None):
        super().__init__(name="rgb-logitech", daemon=True)
        self.interval, self.brightness, self.once = float(interval), brightness, bool(once)
        self.dll_path, self.settle = dll_path, settle
        self._loader, self._hub_running = loader, hub_running
        self._running, self._clock, self._pause, self._log = running, clock, pause, log
        self._wait = wait or self._default_wait
        self._lock = threading.Lock()
        self._signal = threading.Event()
        self._stopping = False
        self._restore = True
        self._led = led_colours(colours_from(colours), brightness)
        self._dll = None
        self._ready = False          # the SDK is initialised (by this Keeper, on its thread)
        self._owner = None           # the thread that makes the DLL calls
        self.failures = 0            # tries in a row that did not get through
        self.sends = 0               # times G HUB has taken the colours
        self.state = "starting"      # "starting", "on", "waiting" (G HUB not running), "refused", "stopped"
        self.last_error = ""
        self.zones = {}              # mouse zone -> did G HUB take the colour for it (as last sent)
        self.released = False        # the user's lighting was given back

    # ---- colours
    def set_colours(self, colours, brightness=None):
        """Change theme: the next send, which is made straight away, carries the new colours."""
        if brightness is not None:
            self.brightness = brightness
        led = led_colours(colours_from(colours), self.brightness)
        with self._lock:
            self._led = led
        self._signal.set()

    # ---- the DLL, on one thread only
    def _open(self):
        if self._dll is None:
            path = self.dll_path or find_dll()
            if not path:
                raise NotRunning("G HUB's lighting DLL was not found")
            self.dll_path = path
            try:
                self._dll = self._loader(path)
            except NotRunning:
                raise
            except Exception as e:  # noqa: BLE001
                raise NotRunning(f"G HUB's lighting DLL could not be loaded: {e}") from None
        dll = self._dll
        if not self._ready:
            if not dll.LogiLedInitWithName(NAME):
                raise NotRunning("G HUB did not let Theme Mania take the lights (LogiLedInitWithName failed)")
            self._ready = True
            self._say("G HUB accepted Theme Mania")
            if self.settle:
                self._pause(self.settle)
            dll.LogiLedSetTargetDevice(LOGI_DEVICETYPE_ALL)
            dll.LogiLedSaveCurrentLighting()
        return dll

    def _send(self, dll, led):
        dll.LogiLedSetTargetDevice(LOGI_DEVICETYPE_ALL)
        if not dll.LogiLedSetLighting(*percent(led["primary"])):
            raise NotRunning("G HUB stopped answering (LogiLedSetLighting failed)")
        dll.LogiLedSetTargetDevice(LOGI_DEVICETYPE_PERKEY_RGB)            # the picture: per-key keyboards only
        dll.LogiLedSetLightingFromBitmap(bitmap(led))
        dll.LogiLedSetTargetDevice(LOGI_DEVICETYPE_ALL)
        # a zone the mouse does not have is simply not lit: its result is noted, not treated as a failure
        self.zones = {zone: bool(dll.LogiLedSetLightingForTargetZone(MOUSE, zone, *percent(led[which])))
                      for zone, which in MOUSE_ZONES}

    def _close(self, restore=True):
        """Gives the lights back and shuts the SDK down (on the thread that initialised it). True if it did."""
        if not self._ready or self._dll is None:
            return False
        self._ready = False
        try:
            if restore:
                self._dll.LogiLedRestoreLighting()
            self._dll.LogiLedShutdown()
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)
            return False
        return True

    # ---- one send
    def step(self):
        """Initialise if needed, send the colours once, and return how many seconds to wait before the next."""
        started = self._clock()
        if self._owner is None:
            self._owner = threading.current_thread()
        with self._lock:
            led = self._led
        try:
            self._send(self._open(), led)
        except Exception as e:  # noqa: BLE001  (whatever the DLL does, nothing is raised into the app)
            self._close(restore=False)                   # start afresh next time
            self.failures += 1
            try:
                there = self._hub_running()
            except Exception:  # noqa: BLE001
                there = None
            state = "refused" if there else "waiting"
            if state != self.state or str(e) != self.last_error:
                self._say(str(e))
            self.state, self.last_error = state, str(e)
            return min(self.interval * 2 ** (self.failures - 1), max(MAX_BACKOFF, self.interval))
        self.failures, self.state, self.last_error = 0, "on", ""
        self.sends += 1
        return max(0.0, started + self.interval - self._clock())

    def run(self):
        self._owner = threading.current_thread()
        try:
            while not self._stopping:
                if self._running is not None and not self._running():
                    break
                delay = self.step()
                if self._stopping:
                    break
                if self.once and self.state == "on":
                    delay = None                         # hold the lights; wake only for stop() or new colours
                self._wait(delay)
        finally:
            self.released = self._close(restore=self._restore)
            self.state = "stopped"

    def _default_wait(self, seconds):
        self._signal.wait(seconds)
        self._signal.clear()

    def _say(self, text):
        if self._log:
            try:
                self._log(text)
            except Exception:  # noqa: BLE001
                pass

    def stop(self, release=True):
        """End the Keeper: its thread restores the user's lighting (LogiLedRestoreLighting; skipped when release
        is False) and shuts the SDK down, which itself restores the last saved lighting. True if that was done."""
        self._restore = bool(release)
        self._stopping = True
        self._signal.set()
        me = threading.current_thread()
        if self.is_alive() and me is not self:
            self.join(JOIN)
            if self.is_alive():                          # still inside the DLL: never call it from a second thread
                self.last_error = "G HUB did not answer in time; the lights return when Theme Mania exits"
                return False
        elif self._owner is None or self._owner is me:   # never started as a thread: this thread made the calls
            self.released = self._close(restore=self._restore) or self.released
        self.state = "stopped"
        return self.released


# ====================================================================== the simple interface
_keeper = None
_keeper_lock = threading.Lock()


def apply(palette_or_colours, *, running=True, **options):
    """Light the Logitech devices in a theme's colours and keep them so. Returns the Keeper.

    palette_or_colours   a theme slug, a theme_maker Palette, seeds, or three colours (see colours_from)
    running              True (default): start, or carry on with, the background Keeper.
                         A callable: the same, and the Keeper stops by itself once it returns False.
                         False: send once and hold the lights, sending nothing again, until stop() or the end
                         of the program. For a quick look, not for use.
    options              passed to Keeper (interval, brightness, dll_path, log ...)

    The lights follow the theme only while Theme Mania is running: G HUB gives a program the lights only while
    that program has the SDK initialised. Call stop() on exit. It never raises because G HUB is absent: the
    Keeper waits quietly for it (see Keeper.state and available())."""
    global _keeper
    with _keeper_lock:
        if _keeper is not None and _keeper.is_alive() and not options and running is not False:
            _keeper.set_colours(palette_or_colours)
            return _keeper
        if _keeper is not None:
            _keeper.stop()                               # the SDK serves one user at a time: shut down first
        _keeper = Keeper(palette_or_colours, running=running if callable(running) else None,
                         once=running is False, **options)
        _keeper.start()
        return _keeper


def stop():
    """Stop following the theme: the Keeper restores the user's own G HUB lighting and shuts the SDK down.
    Safe to call when nothing is running or G HUB is absent. True if the lights were given back."""
    global _keeper
    with _keeper_lock:
        k, _keeper = _keeper, None
    try:
        return k.stop() if k is not None else False
    except Exception:  # noqa: BLE001
        return False


def status(dll_path=None):
    """Facts for a status display. The DLL is not loaded and nothing is sent to G HUB."""
    path = dll_path if dll_path and os.path.isfile(dll_path) else (None if dll_path else find_dll())
    k = _keeper
    return {"dll": path, "available": path is not None, "hub_running": hub_running(),
            "keeper": k.state if k is not None else None, "last_error": k.last_error if k is not None else "",
            "zones": dict(k.zones) if k is not None else {}}


# ====================================================================== command line
def main(argv=None):
    ap = argparse.ArgumentParser(description="Logitech lighting in a theme's colours, through Logitech G HUB. "
                                 "The lights follow the theme only while this keeps running.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="is G HUB's lighting SDK there, and is G HUB running (sends nothing)")
    a = sub.add_parser("apply", help="light the devices in a theme's colours until Ctrl+C")
    a.add_argument("slug")
    a.add_argument("--seconds", type=float, default=None, help="stop by itself after this long")
    a.add_argument("--brightness", type=float, default=BRIGHTNESS, help="0.05 to 1 (default %(default)s)")
    sub.add_parser("stop", help="explains: the lights go back when the program that set them stops")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        s = status()
        print("LED SDK DLL    :", s["dll"] or "not found (G HUB is not installed)")
        print("G HUB running  :", {True: "yes", False: "no", None: "cannot tell"}[s["hub_running"]])
        print("Themes         :", ", ".join(theme_slugs()) or "none found")
        return 0 if s["available"] and s["hub_running"] else 1
    if args.cmd == "stop":
        stop()
        print("Nothing to stop from here: Logitech lighting set by a program goes back to your G HUB lighting "
              "when that program stops (close Theme Mania, or untick its lighting option).")
        return 0

    try:
        colours = theme_colours(args.slug)
    except ValueError as e:
        print(e)
        return 2
    print("Colours: " + ", ".join(f"{k} #{'%02X%02X%02X' % v}" for k, v in colours.items()))
    keeper = Keeper(colours, brightness=args.brightness, log=lambda t: print(" ", t))
    keeper.start()
    print("Lighting follows the theme while this runs."
          + (f" Stopping in {args.seconds:g} seconds." if args.seconds else " Press Ctrl+C to stop."))
    end = None if args.seconds is None else time.monotonic() + args.seconds
    try:
        while end is None or time.monotonic() < end:
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    zones, sends, state, error = dict(keeper.zones), keeper.sends, keeper.state, keeper.last_error
    released = keeper.stop()
    print(f"Stopped after {sends} send(s); last state: {state}." + (f" {error}." if error else ""))
    if zones:
        print("Mouse zones G HUB took a colour for: "
              + ", ".join(f"{z} ({dict(MOUSE_ZONES)[z]}) {'yes' if ok else 'no'}" for z, ok in sorted(zones.items())))
    print("The devices are back on your G HUB lighting." if released else
          "G HUB was not holding Theme Mania's lighting when this stopped.")
    return 0 if sends else 1


if __name__ == "__main__":
    sys.exit(main())
