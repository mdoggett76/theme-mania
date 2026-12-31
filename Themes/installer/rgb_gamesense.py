"""SteelSeries RGB lighting in a theme's colours, through SteelSeries GG's GameSense SDK.

    python -I installer/rgb_gamesense.py status
    python -I installer/rgb_gamesense.py apply <slug> [--seconds N] [--static] [--brightness 0.75]
    python -I installer/rgb_gamesense.py stop
    python -I installer/rgb_gamesense.py remove

THE LIGHTS FOLLOW THE THEME ONLY WHILE THEME MANIA IS RUNNING (in the notification area).
That is how GameSense works, not a choice made here: GameSense lighting belongs to a running "game". GG shows a
game's lighting only while that game keeps sending events or heartbeats, and goes back to the user's own GG
lighting about 15 seconds after they stop (here 30 seconds, see DEINITIALIZE_MS). Nothing is written to the
devices or to the user's GG lighting profiles, so quitting Theme Mania, or calling stop(), gives the user's own
lighting back. A theme's colours cannot be left on the devices by a program that has exited.

How it works
    GG writes the address of its local web server (the port changes every time GG starts) to
    %PROGRAMDATA%\\SteelSeries\\GG\\coreProps.json as "address": "127.0.0.1:<port>". Everything is a JSON POST
    to that address:
        /game_metadata      registers the game THEME_MANIA ("Theme Mania", developer "Theme Mania")
        /bind_game_event    registers one event, THEME, with a lighting handler for each kind of device
        /game_event         sends the event; its data carries the colours (this is also the keep-alive)
        /game_heartbeat     keep-alive that changes nothing (heartbeat(); the Keeper sends the event instead)
        /stop_game          ends the game now: devices return to the user's GG lighting
        /remove_game        removes the game, its event and bindings from GG altogether
    The handlers are the same for every theme: each takes its colour from the event's data ("context-color"
    handlers, and a 22 x 6 colour bitmap for per-key keyboards), so changing theme only changes what is sent and
    nothing has to be bound again. `static=True` builds plain fixed-colour handlers instead (the oldest and most
    widely supported form), which are bound again whenever the colours change.

What the user may have to do in GG
    The SDK documentation says only that a registered game appears "as a GameSense App inside of SteelSeries
    Engine", and that the user can override an event's default handlers there. It says nothing about priority
    between apps or about switching an app on. Tested on the owner's PC (29 Dec 2026): nothing had to be switched
    on; the lights failed to change only while GG could not see the keyboard (a KVM switch in legacy mode hid
    it). If another GameSense app (a game, Discord, the audio visualiser) is sending events at
    the same time, the lights may not follow the theme. That part is GG's behaviour and is not documented.

Used from the app
    keeper = rgb_gamesense.apply("mountains")      # or a theme_maker Palette, seeds, or three colours
    ...
    rgb_gamesense.apply("lava")                    # theme changed: the same Keeper carries on with new colours
    ...
    rgb_gamesense.stop()                           # on exit: the user's own GG lighting comes back

Standard library only.
"""
import argparse
import http.client
import json
import os
import socket
import sys
import threading
import time

GAME = "THEME_MANIA"                 # A-Z, 0-9, hyphen and underscore only (GameSense rule)
EVENT = "THEME"
DISPLAY_NAME = "Theme Mania"
DEVELOPER = "Theme Mania"
INTERVAL = 10.0                      # seconds between keep-alives; GameSense's default timeout is 15
DEINITIALIZE_MS = 30000              # how long GG keeps our lighting after the last event (allowed: 1000-60000)
MAX_BACKOFF = 60.0                   # longest wait between tries while GG is not running
TIMEOUT = 2.0                        # seconds allowed for one request to GG
BIND_TIMEOUT = 20.0                  # the one-off bind is large: the real GG took 3 s to answer it
BRIGHTNESS = 0.90                    # accents are sent at this fraction of full brightness
SURFACE_GLOW = 56                    # the surface colour's brightest channel, as lit on a device (0-255)
BITMAP_COLUMNS, BITMAP_ROWS = 22, 6  # the per-key keyboard bitmap GameSense defines

HERE = os.path.dirname(os.path.abspath(__file__))
_LOCAL = ("127.0.0.1", "localhost", "::1")
ZONE_COUNTS = (1, 2, 3, 5, 8, 12, 17, 24, 103)       # the rgb-N-zone device types GameSense defines


class GameSenseError(Exception):
    """GG answered, but refused the request. `status` is the HTTP status, `detail` what GG said."""

    def __init__(self, endpoint, status, detail):
        super().__init__(f"GG refused {endpoint} ({status}): {detail}")
        self.endpoint, self.status, self.detail = endpoint, status, detail


class NotRunning(Exception):
    """GG is not installed, not running, or not answering."""


# ====================================================================== finding GG
def props_paths():
    """Where coreProps.json may be: GG first, then the older SteelSeries Engine 3 (the path the SDK documents)."""
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return [os.path.join(base, "SteelSeries", "GG", "coreProps.json"),
            os.path.join(base, "SteelSeries", "SteelSeries Engine 3", "coreProps.json")]


def read_address(props_path=None):
    """GG's current "host:port", read afresh from coreProps.json, or None when GG is not there.
    Only an address on this PC is accepted."""
    for path in ([props_path] if props_path else props_paths()):
        try:
            with open(path, encoding="utf-8-sig") as f:
                address = json.load(f).get("address")
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(address, str):
            continue
        host, _, port = address.strip().rpartition(":")
        if host.strip("[]") in _LOCAL and port.isdigit() and 0 < int(port) < 65536:
            return address.strip()
    return None


def _split(address):
    host, _, port = address.rpartition(":")
    return host.strip("[]"), int(port)


def available(props_path=None, timeout=1.0):
    """True when GG is present and its GameSense server accepts a connection. Sends nothing to GG."""
    address = read_address(props_path)
    if not address:
        return False
    try:
        with socket.create_connection(_split(address), timeout=timeout):
            return True
    except OSError:
        return False


def installed(props_path=None):
    """True when GG has left its address on this PC, running now or not (a Keeper then waits for it)."""
    return read_address(props_path) is not None


def post(address, endpoint, payload, timeout=TIMEOUT):
    """One JSON POST to GG. Raises NotRunning when GG cannot be reached, GameSenseError when it refuses."""
    host, port = _split(address)
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    conn = http.client.HTTPConnection(host, port, timeout=timeout)       # direct: no proxy is ever used
    try:
        conn.request("POST", "/" + endpoint, body=body, headers={"Content-Type": "application/json"})
        reply = conn.getresponse()
        text = reply.read().decode("utf-8", "replace")
    except (OSError, http.client.HTTPException) as e:
        raise NotRunning(f"GG did not answer at {address}: {e}") from None
    finally:
        conn.close()
    if reply.status != 200:
        raise GameSenseError(endpoint, reply.status, text.strip()[:300])
    return text


# ====================================================================== colours
def _rgb(c):
    """(r, g, b) from "#RRGGBB", "#RGB" or a sequence of three numbers."""
    if isinstance(c, str):
        h = c.strip().lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) != 6:
            raise ValueError(f"not a colour: {c!r}")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (max(0, min(255, int(v))) for v in tuple(c)[:3])
    return r, g, b


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def find_library():
    """The folder holding themes\\: the one the app names, beside the packaged engine, or this repository (as theme_maker._find_library)."""
    named = os.environ.get("THEME_MANIA_LIBRARY")
    if named and os.path.exists(os.path.join(named, "Setup-Theme.ps1")):
        return named
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(sys.executable)
        for base in (exe, os.path.dirname(exe), os.path.join(exe, "library")):
            if os.path.exists(os.path.join(base, "Setup-Theme.ps1")):
                return base
    return os.path.dirname(HERE)


def theme_slugs(library=None):
    themes = os.path.join(library or find_library(), "themes")
    try:
        return sorted(d for d in os.listdir(themes) if os.path.isfile(os.path.join(themes, d, "theme.py")))
    except OSError:
        return []


def theme_colours(slug, library=None):
    """A theme's primary accent, gradient end and surface, read from themes\\<slug>\\theme.py the way the engine
    reads it (GREEN, GRAD_END or else RED, BG_2). The file is run but nothing is written beside it."""
    slug = str(slug).strip().lower()
    path = os.path.join(library or find_library(), "themes", slug, "theme.py")
    if not slug or os.path.basename(slug) != slug or not os.path.isfile(path):
        raise ValueError(f"There is no theme called '{slug}'. Themes: {', '.join(theme_slugs(library)) or 'none'}")
    with open(path, encoding="utf-8-sig") as f:
        source = f.read()
    names = {"__name__": f"theme_{slug}", "__file__": path}
    exec(compile(source, path, "exec"), names)          # as engine\theme.py loads it; no .pyc is written
    return colours_from(names)


def colours_from(source, library=None):
    """dict(primary, secondary, surface) of (r, g, b) from any of:
        a theme slug ("mountains");
        a palette by the engine's names (a theme_maker Palette, a theme module or its dict):
            GREEN, GRAD_END (or RED), BG_2 (or BG_1);
        seeds or plain colours: primary, secondary, surface, each "#RRGGBB" or (r, g, b);
        a sequence of three colours: primary, secondary, surface."""
    if isinstance(source, str):
        return theme_colours(source, library)
    if not isinstance(source, dict) and not isinstance(source, (list, tuple)):
        source = vars(source)                            # a theme module
    if isinstance(source, (list, tuple)):
        if len(source) != 3:
            raise ValueError("give three colours: primary, secondary, surface")
        source = dict(zip(("primary", "secondary", "surface"), source))

    def pick(*keys):
        for k in keys:
            if source.get(k) is not None:
                return _rgb(source[k])
        raise ValueError(f"the colours have none of: {', '.join(keys)}")

    return dict(primary=pick("primary", "GREEN"), secondary=pick("secondary", "GRAD_END", "RED"),
                surface=pick("surface", "BG_2", "BG_1"))


def led_colours(colours, brightness=BRIGHTNESS):
    """The colours as they are sent to the lights: the two accents dimmed to `brightness` (0-1), and the surface,
    which is nearly black on screen, lifted to a faint glow of its own hue so that it shows at all."""
    b = max(0.05, min(1.0, float(brightness)))
    surface = colours["surface"]
    top = max(surface)
    glow = tuple(round(v * SURFACE_GLOW / top) for v in surface) if top else (SURFACE_GLOW // 3,) * 3
    return dict(primary=_mix((0, 0, 0), colours["primary"], b), secondary=_mix((0, 0, 0), colours["secondary"], b),
                surface=glow)


def _spread(led, n):
    """n colours running evenly from the primary accent to the gradient end."""
    return [_mix(led["primary"], led["secondary"], i / (n - 1) if n > 1 else 0.0) for i in range(n)]


def _static(c):
    return {"red": c[0], "green": c[1], "blue": c[2]}


# ====================================================================== zones and handlers
_ONES = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def zone_name(n):
    """GameSense's name for zone n of an rgb-N-zone device: "one" ... "twenty-four" ... "one-hundred-three"."""
    if not 1 <= n <= 199:
        raise ValueError(n)
    if n >= 100:
        return "one-hundred" + ("-" + zone_name(n - 100) if n > 100 else "")
    if n < 20:
        return _ONES[n - 1]
    return _TENS[n // 10 - 2] + ("-" + _ONES[n % 10 - 1] if n % 10 else "")


def _slots(led):
    """Every (device type, zone, frame key, colour) the event lights, except the per-key keyboard.

    keyboard (zoned keyboards)   main keys primary, function keys halfway, keypad gradient end, macro keys surface
    mouse                        wheel primary, logo gradient end, base surface
    headset, indicator           primary
    rgb-1-zone                   primary
    rgb-N-zone (N = 2 ... 103)   zone one primary, running evenly to the gradient end at the last zone
                                 (mousepads, light strips, zoned keyboards, monitors and other zoned devices)
    """
    mid = _mix(led["primary"], led["secondary"], 0.5)
    out = [("keyboard", "main-keyboard", "primary", led["primary"]),
           ("keyboard", "function-keys", "middle", mid),
           ("keyboard", "keypad", "secondary", led["secondary"]),
           ("keyboard", "macro-keys", "surface", led["surface"]),
           ("mouse", "wheel", "primary", led["primary"]),
           ("mouse", "logo", "secondary", led["secondary"]),
           ("mouse", "base", "surface", led["surface"]),
           ("headset", "earcups", "primary", led["primary"]),
           ("indicator", "one", "primary", led["primary"])]
    for n in ZONE_COUNTS:
        for i, c in enumerate(_spread(led, n)):
            out.append((f"rgb-{n}-zone", zone_name(i + 1), "primary" if n == 1 else f"z{n}-{i + 1}", c))
    return out


def bitmap(led):
    """The per-key keyboard picture: 132 [r, g, b] colours, 22 columns by 6 rows, row by row from the top left.
    The gradient runs left to right, primary to gradient end; the top (function) row leans towards the surface."""
    row = _spread(led, BITMAP_COLUMNS)
    top = [_mix(c, led["surface"], 0.45) for c in row]
    return [list(c) for r in range(BITMAP_ROWS) for c in (top if r == 0 else row)]


def handlers(led=None):
    """The event's handlers. With no colours: theme-independent handlers that take their colour from the event's
    data (mode "context-color"). With `led` colours (see led_colours): fixed-colour handlers (mode "color").
    Either way the per-key keyboard is a "bitmap" handler fed by the event's data."""
    out = [{"device-type": "rgb-per-key-zones", "mode": "bitmap"}]
    for device, zone, key, colour in _slots(led or led_colours(dict(primary=(0, 0, 0), secondary=(0, 0, 0),
                                                                    surface=(0, 0, 0)))):
        h = {"device-type": device, "zone": zone}
        if led:
            h.update(mode="color", color=_static(colour))
        else:
            h.update(mode="context-color")
            h["context-frame-key"] = key
        out.append(h)
    return out


def metadata_payload():
    return {"game": GAME, "game_display_name": DISPLAY_NAME, "developer": DEVELOPER,
            "deinitialize_timer_length_ms": DEINITIALIZE_MS}


def bind_payload(led=None):
    """What is sent to /bind_game_event. value_optional: the handlers run on every event, whatever its value."""
    return {"game": GAME, "event": EVENT, "min_value": 0, "max_value": 100, "icon_id": 0, "value_optional": True,
            "handlers": handlers(led)}


def event_payload(led, value=1):
    """What is sent to /game_event: every colour by its frame key, and the keyboard bitmap."""
    frame = {key: _static(colour) for _device, _zone, key, colour in _slots(led)}
    frame["bitmap"] = bitmap(led)
    return {"game": GAME, "event": EVENT, "data": {"value": int(value), "frame": frame}}


# ====================================================================== the keeper
class Keeper(threading.Thread):
    """Keeps the devices in a theme's colours for as long as it runs.

    GameSense lighting lasts only while events keep arriving, so this thread sends the event every `interval`
    seconds (10; GG lets go after DEINITIALIZE_MS without one). It reads coreProps.json before every send, so
    when GG restarts on a new port it registers again there; while GG is not running it tries again quietly at
    growing intervals (10, 20, 40, then every 60 seconds) and never raises. stop() ends it and sends stop_game,
    which returns the devices to the user's own GG lighting.

    The lights therefore follow the theme only while the program owning this Keeper (Theme Mania, in the
    notification area) is running.

    colours      anything colours_from() accepts
    running      optional callable; the Keeper stops by itself (releasing the lights) once it returns False
    static       bind fixed-colour handlers instead of ones that read the colour from each event
    clock, wait  for tests: clock() gives seconds; wait(seconds) pauses between sends
    """

    def __init__(self, colours, *, interval=INTERVAL, brightness=BRIGHTNESS, static=False, running=None,
                 props_path=None, timeout=TIMEOUT, clock=time.monotonic, wait=None, log=None):
        super().__init__(name="rgb-gamesense", daemon=True)
        self.interval, self.brightness, self.static = float(interval), brightness, bool(static)
        self.props_path, self.timeout = props_path, timeout
        self._running, self._clock, self._log = running, clock, log
        self._wait = wait or self._default_wait
        self._lock = threading.Lock()
        self._signal = threading.Event()
        self._stopping = False
        self._led = led_colours(colours_from(colours), brightness)
        self._bound = None           # the GG address the game and event are registered at, with which handlers
        self._value = 0
        self.failures = 0            # tries in a row that did not get through
        self.sends = 0               # events GG has accepted
        self.state = "starting"      # "starting", "on", "waiting" (GG not running), "refused", "stopped"
        self.last_error = ""
        self.address = None

    # ---- colours
    def set_colours(self, colours, brightness=None):
        """Change theme: the next send, which is made straight away, carries the new colours."""
        if brightness is not None:
            self.brightness = brightness
        led = led_colours(colours_from(colours), self.brightness)
        with self._lock:
            self._led = led
        self._signal.set()

    # ---- one keep-alive
    def step(self):
        """Register if needed, send the event once, and return how many seconds to wait before the next step."""
        started = self._clock()
        with self._lock:
            led = self._led
        address = read_address(self.props_path)
        self.address = address
        try:
            if not address:
                raise NotRunning("GG's coreProps.json was not found")
            want = (address, json.dumps(led, sort_keys=True) if self.static else None)
            if self._bound != want:
                post(address, "game_metadata", metadata_payload(), self.timeout)
                post(address, "bind_game_event", bind_payload(led if self.static else None),
                     max(self.timeout, BIND_TIMEOUT))
                self._bound = want
                self._say(f"registered with GG at {address}")
            self._value = self._value % 100 + 1
            post(address, "game_event", event_payload(led, self._value), self.timeout)
        except (NotRunning, GameSenseError) as e:
            self._bound = None                       # whatever went wrong, register again next time
            self.failures += 1
            state = "refused" if isinstance(e, GameSenseError) else "waiting"
            if state != self.state or str(e) != self.last_error:
                self._say(str(e))
            self.state, self.last_error = state, str(e)
            return min(self.interval * 2 ** (self.failures - 1), max(MAX_BACKOFF, self.interval))
        self.failures, self.state, self.last_error = 0, "on", ""
        self.sends += 1
        return max(0.0, started + self.interval - self._clock())

    def run(self):
        while not self._stopping:
            if self._running is not None and not self._running():
                self._release()
                break
            delay = self.step()
            if self._stopping:
                break
            self._wait(delay)
        self.state = "stopped"

    def _default_wait(self, seconds):
        self._signal.wait(seconds)
        self._signal.clear()

    def _say(self, text):
        if self._log:
            try:
                self._log(text)
            except Exception:
                pass

    def _release(self):
        address = read_address(self.props_path)
        try:
            if address:
                post(address, "stop_game", {"game": GAME}, self.timeout)
                return True
        except (NotRunning, GameSenseError) as e:
            self.last_error = str(e)
        return False

    def stop(self, release=True):
        """End the Keeper. With release (the default) GG is told to stop the game now, so the devices go back to
        the user's own GG lighting at once instead of after the timeout. True if GG took the stop_game."""
        self._stopping = True
        self._signal.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(self.timeout * 4 + 1)
        self.state = "stopped"
        return self._release() if release else False


# ====================================================================== the simple interface
_keeper = None
_keeper_lock = threading.Lock()


def apply(palette_or_colours, *, running=True, **options):
    """Light the SteelSeries devices in a theme's colours and keep them so. Returns the Keeper.

    palette_or_colours   a theme slug, a theme_maker Palette, seeds, or three colours (see colours_from)
    running              True (default): start, or carry on with, the background Keeper.
                         A callable: the same, and the Keeper stops by itself once it returns False.
                         False: register and send once only, with no thread; GG lets go of the lights about
                         30 seconds later. For a quick look, not for use.
    options              passed to Keeper (interval, brightness, static, props_path, log ...)

    The lights follow the theme only while Theme Mania is running (in the notification area): GameSense shows a
    program's lighting only while that program keeps sending. Call stop() on exit. It never raises because GG is
    absent: the Keeper waits quietly for GG to appear (see Keeper.state and available())."""
    global _keeper
    with _keeper_lock:
        if running is False:
            k = Keeper(palette_or_colours, **options)
            k.step()
            return k
        if _keeper is not None and _keeper.is_alive() and not options:
            _keeper.set_colours(palette_or_colours)
            return _keeper
        if _keeper is not None:
            _keeper.stop(release=False)                  # replaced: no flash of the user's lighting in between
        _keeper = Keeper(palette_or_colours, running=running if callable(running) else None, **options)
        _keeper.start()
        return _keeper


def stop(props_path=None):
    """Stop following the theme: ends the Keeper and sends stop_game, so the devices return to the user's own GG
    lighting. Safe to call when nothing is running or GG is absent. True if GG took the stop_game."""
    global _keeper
    with _keeper_lock:
        k, _keeper = _keeper, None
    if k is not None:
        return k.stop(release=True)
    address = read_address(props_path)
    try:
        return bool(address) and post(address, "stop_game", {"game": GAME}) is not None
    except (NotRunning, GameSenseError):
        return False


def heartbeat(props_path=None):
    """One game_heartbeat: keeps the current lighting alive without changing it. True if GG took it."""
    address = read_address(props_path)
    try:
        return bool(address) and post(address, "game_heartbeat", {"game": GAME}) is not None
    except (NotRunning, GameSenseError):
        return False


def remove(props_path=None):
    """Unregister completely: stops, then removes the game THEME_MANIA, its event and its bindings from GG, so it
    no longer appears among GG's apps. True if GG removed it (False also when it was never registered)."""
    stop(props_path)
    address = read_address(props_path)
    try:
        return bool(address) and post(address, "remove_game", {"game": GAME}) is not None
    except (NotRunning, GameSenseError):
        return False


def status(props_path=None):
    """Facts for a status display. Sends nothing to GG (it only opens and closes a connection)."""
    address = read_address(props_path)
    k = _keeper
    return {"props": next((p for p in ([props_path] if props_path else props_paths()) if os.path.isfile(p)), None),
            "address": address, "available": available(props_path) if address else False,
            "keeper": k.state if k is not None else None, "last_error": k.last_error if k is not None else ""}


# ====================================================================== command line
def main(argv=None):
    ap = argparse.ArgumentParser(description="SteelSeries lighting in a theme's colours, through SteelSeries GG. "
                                 "The lights follow the theme only while this keeps running.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="is GG there and answering (sends nothing)")
    a = sub.add_parser("apply", help="light the devices in a theme's colours until Ctrl+C")
    a.add_argument("slug")
    a.add_argument("--seconds", type=float, default=None, help="stop by itself after this long")
    a.add_argument("--brightness", type=float, default=BRIGHTNESS, help="0.05 to 1 (default %(default)s)")
    a.add_argument("--static", action="store_true", help="bind fixed-colour handlers (fallback)")
    sub.add_parser("stop", help="give the devices back to the user's GG lighting")
    sub.add_parser("remove", help="remove Theme Mania from GG's apps")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        s = status()
        print("coreProps.json :", s["props"] or "not found (GG is not installed or has never run)")
        print("GG address     :", s["address"] or "none")
        print("GG answering   :", "yes" if s["available"] else "no")
        print("Themes         :", ", ".join(theme_slugs()) or "none found")
        return 0 if s["available"] else 1
    if args.cmd == "stop":
        ok = stop()
        print("GG was told to stop Theme Mania's lighting." if ok else "Nothing to stop (GG absent or not registered).")
        return 0
    if args.cmd == "remove":
        ok = remove()
        print("Theme Mania was removed from GG." if ok else "Not removed (GG absent or Theme Mania not registered).")
        return 0

    try:
        colours = theme_colours(args.slug)
    except ValueError as e:
        print(e)
        return 2
    print("Colours: " + ", ".join(f"{k} #{'%02X%02X%02X' % v}" for k, v in colours.items()))
    keeper = Keeper(colours, brightness=args.brightness, static=args.static, log=lambda t: print(" ", t))
    keeper.start()
    print("Lighting follows the theme while this runs."
          + (f" Stopping in {args.seconds:g} seconds." if args.seconds else " Press Ctrl+C to stop."))
    end = None if args.seconds is None else time.monotonic() + args.seconds
    try:
        while end is None or time.monotonic() < end:
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    released = keeper.stop()
    print(f"Stopped after {keeper.sends} event(s). "
          + ("The devices are back on your GG lighting." if released else "GG did not take the stop request; "
             "the lights return by themselves within 30 seconds."))
    return 0 if keeper.sends else 1


if __name__ == "__main__":
    sys.exit(main())
