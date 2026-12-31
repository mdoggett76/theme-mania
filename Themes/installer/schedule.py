"""Scheduled theme switching: the rules, as plain functions with no clock, no files and no windows of their own.

    plan(schedule, now, available)   -> Plan(theme, next_time, next_theme, why): which theme should be showing at
                                        `now` (a local date and time), and when it next changes
    decide(desired, current, done, busy=, full_screen=, paused=)   -> what the app should do about it this minute
    sun_times(day, lat, lon)         -> sunrise and sunset for that day, in UTC, worked out here (no lookups)
    clean(schedule)                  -> the schedule with everything unusable removed, as it is saved

A schedule is a dict, kept under "schedule" in the app's part of the settings file (app_settings.py):

    {"mode": "off" | "times" | "sun" | "daily",
     "paused": false,
     "times": [{"time": "08:00", "theme": "glacial"}, {"time": "19:00", "theme": "nightmare"}],
     "sun":   {"day": "glacial", "night": "nightmare", "lat": 51.51, "lon": -0.13, "place": "London"},
     "daily": {"themes": ["glacial", "lava", "aqua"], "start": "2026-12-29"}}

Themes are named by slug. `available` is the slugs installed now: a theme that has gone is passed over (a row for
it is ignored, the daily list skips it), and when nothing usable is left the plan's theme is None: change nothing.

Times are local wall-clock times throughout (what the taskbar clock shows), as naive datetimes. The app asks
"which theme should be showing now?" every half minute rather than sleeping until a worked-out moment, so the
clocks going forward or back cannot make it miss a change or wait an hour too long. Sunrise and sunset are
worked out in UTC and turned into local time by `to_local` (by default, Windows' own rules for the date).
"""
import datetime as dt
import math
import re
from collections import namedtuple

MODES = ("off", "times", "sun", "daily")
MODE_LABELS = (("off", "Off"), ("times", "Change theme at set times"), ("sun", "Follow sunrise and sunset"),
               ("daily", "A different theme each day"))
#: (name, latitude, longitude): north and east are positive. Enough to be near most people; any other place can
#: be typed as numbers.
CITIES = (("London", 51.51, -0.13), ("Edinburgh", 55.95, -3.19), ("Cardiff", 51.48, -3.18), ("Belfast", 54.60, -5.93),
          ("Manchester", 53.48, -2.24), ("Dublin", 53.35, -6.26), ("Paris", 48.86, 2.35), ("Madrid", 40.42, -3.70),
          ("Berlin", 52.52, 13.40), ("Rome", 41.90, 12.50), ("Stockholm", 59.33, 18.07), ("Athens", 37.98, 23.73),
          ("New York", 40.71, -74.01), ("Toronto", 43.65, -79.38), ("Chicago", 41.88, -87.63),
          ("Denver", 39.74, -104.99), ("Los Angeles", 34.05, -118.24), ("Vancouver", 49.28, -123.12),
          ("São Paulo", -23.55, -46.63), ("Cape Town", -33.92, 18.42), ("Dubai", 25.20, 55.27), ("Delhi", 28.61, 77.21),
          ("Singapore", 1.35, 103.82), ("Tokyo", 35.68, 139.69), ("Sydney", -33.87, 151.21), ("Auckland", -36.85, 174.76))

Plan = namedtuple("Plan", "theme next_time next_theme why")
NOTHING = Plan(None, None, None, "")


# ====================================================================== tidying what is saved
def parse_time(text):
    """'8:00', '08:00', '8.30', '19' -> (hour, minute); None when it is not a time of day."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*", str(text or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return (h, mi) if h < 24 and mi < 60 else None


def time_text(hm):
    return "%02d:%02d" % tuple(hm)


def parse_number(text, lo, hi):
    """A latitude or longitude typed by hand ('51.5', '-0.13', '51,5'); None when it is not one in range."""
    try:
        v = float(str(text).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and lo <= v <= hi else None


def clean(schedule):
    """The schedule in its saved shape: unknown modes become "off", bad rows and numbers are dropped."""
    s = schedule if isinstance(schedule, dict) else {}
    mode = s.get("mode") if s.get("mode") in MODES else "off"
    rows = []
    for r in s.get("times") or []:
        hm = parse_time(r.get("time")) if isinstance(r, dict) else None
        if hm and r.get("theme"):
            rows.append({"time": time_text(hm), "theme": str(r["theme"])})
    rows.sort(key=lambda r: r["time"])
    sun = s.get("sun") if isinstance(s.get("sun"), dict) else {}
    daily = s.get("daily") if isinstance(s.get("daily"), dict) else {}
    start = str(daily.get("start") or "")
    try:
        dt.date.fromisoformat(start)
    except ValueError:
        start = ""
    return {"mode": mode, "paused": bool(s.get("paused")), "times": rows,
            "sun": {"day": str(sun.get("day") or ""), "night": str(sun.get("night") or ""),
                    "lat": parse_number(sun.get("lat"), -90, 90), "lon": parse_number(sun.get("lon"), -180, 180),
                    "place": str(sun.get("place") or "")},
            "daily": {"themes": [str(t) for t in daily.get("themes") or [] if t], "start": start}}


def problems(schedule):
    """Why this schedule cannot be used as it stands, in plain words (empty: it can)."""
    s = clean(schedule)
    if s["mode"] == "times" and not s["times"]:
        return "Add at least one time and theme."
    if s["mode"] == "sun":
        if s["sun"]["lat"] is None or s["sun"]["lon"] is None:
            return "Choose a city, or type a latitude between -90 and 90 and a longitude between -180 and 180."
        if not s["sun"]["day"] or not s["sun"]["night"]:
            return "Choose a theme for the day and a theme for the night."
    if s["mode"] == "daily" and not s["daily"]["themes"]:
        return "Tick at least one theme."
    return ""


# ====================================================================== the sun
def _sun(jd):
    """the sun's declination (degrees) and the equation of time (minutes) at Julian day `jd` (NOAA's method)"""
    t = (jd - 2451545.0) / 36525.0
    l0 = math.radians((280.46646 + t * (36000.76983 + t * 0.0003032)) % 360)
    m = math.radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    c = (math.sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t)) + math.sin(2 * m) * (0.019993 - 0.000101 * t)
         + math.sin(3 * m) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * t)
    lon = math.radians(math.degrees(l0) + c - 0.00569 - 0.00478 * math.sin(omega))
    eps = math.radians(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
                       + 0.00256 * math.cos(omega))
    decl = math.asin(math.sin(eps) * math.sin(lon))
    y = math.tan(eps / 2) ** 2
    eq = 4 * math.degrees(y * math.sin(2 * l0) - 2 * e * math.sin(m) + 4 * e * y * math.sin(m) * math.cos(2 * l0)
                          - 0.5 * y * y * math.sin(4 * l0) - 1.25 * e * e * math.sin(2 * m))
    return math.degrees(decl), eq


def sun_times(day, lat, lon):
    """(sunrise, sunset, polar) for the calendar day `day` at that place, as UTC datetimes without a time zone.

    North and east are positive. Where the sun does not rise or does not set that day, both times are None and
    `polar` is "night" or "day"; otherwise `polar` is None. Sunrise and sunset are when the sun's upper edge is on
    the horizon, with the usual allowance for the air bending the light (the centre 0.833 degrees below it): good
    to a minute or two away from the poles.
    """
    midnight = dt.datetime(day.year, day.month, day.day)
    jd0 = day.toordinal() + 1721424.5                     # the Julian day at 00:00 UTC
    out = []
    for sign in (-1, 1):                                  # sunrise, then sunset
        minutes = 720.0 - 4 * lon                         # start from midday by the sun, then look twice more
        for _ in range(3):
            decl, eq = _sun(jd0 + minutes / 1440.0)
            cos_h = (math.cos(math.radians(90.833)) / (math.cos(math.radians(lat)) * math.cos(math.radians(decl)))
                     - math.tan(math.radians(lat)) * math.tan(math.radians(decl)))
            if cos_h > 1:
                return None, None, "night"
            if cos_h < -1:
                return None, None, "day"
            minutes = 720.0 - 4 * lon - eq + sign * 4 * math.degrees(math.acos(cos_h))
        out.append(midnight + dt.timedelta(minutes=minutes))
    return out[0], out[1], None


def os_local(utc):
    """A UTC date and time as this PC's local time, by Windows' own rules for that date (summer time included)."""
    return utc.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)


def sun_events(day, lat, lon, to_local=None, days=(-1, 0, 1)):
    """[(local time, "sunrise" | "sunset")] for the days around `day`, in order."""
    to_local = to_local or os_local
    events = []
    for n in days:
        rise, sset, _polar = sun_times(day + dt.timedelta(days=n), lat, lon)
        if rise:
            events += [(to_local(rise), "sunrise"), (to_local(sset), "sunset")]
    return sorted(events)


# ====================================================================== which theme, and when it changes
def plan(schedule, now, available, to_local=None):
    """Which theme should be showing at `now` (local time) and when that next changes.

    Plan.theme is None when the schedule is off or nothing usable is installed: leave the PC as it is.
    Plan.next_time is None when there is no further change to wait for. A paused schedule still has a plan (the
    Schedule window shows it); decide() is what holds a paused schedule back.
    """
    s = clean(schedule)
    have = set(available or ())
    if s["mode"] == "times":
        return _plan_times(s["times"], now, have)
    if s["mode"] == "sun":
        return _plan_sun(s["sun"], now, have, to_local)
    if s["mode"] == "daily":
        return _plan_daily(s["daily"], now, have)
    return NOTHING


def _plan_times(rows, now, have):
    rows = [(parse_time(r["time"]), r["theme"]) for r in rows if r["theme"] in have]
    rows = sorted(dict(rows).items())                    # two rows for the same minute: the later one counts
    if not rows:
        return NOTHING
    at = (now.hour, now.minute)
    past = [r for r in rows if r[0] <= at]
    hm, theme = past[-1] if past else rows[-1]           # before today's first time, yesterday's last still holds
    today = dt.datetime(now.year, now.month, now.day)
    coming = ([(today + dt.timedelta(hours=h, minutes=m), t) for (h, m), t in rows if (h, m) > at]
              + [(today + dt.timedelta(days=1, hours=h, minutes=m), t) for (h, m), t in rows])
    for when, t in coming:
        if t != theme:                                   # (the same theme again changes nothing: look further)
            return Plan(theme, when, t, time_text(hm))
    return Plan(theme, None, None, time_text(hm))


def _plan_daily(daily, now, have):
    themes = [t for t in daily["themes"] if t in have]
    if not themes:
        return NOTHING
    try:
        start = dt.date.fromisoformat(daily["start"])
    except ValueError:
        start = dt.date(2026, 1, 1)
    i = (now.date() - start).days % len(themes)
    if len(themes) == 1:
        return Plan(themes[0], None, None, "today's theme")
    midnight = dt.datetime(now.year, now.month, now.day) + dt.timedelta(days=1)
    return Plan(themes[i], midnight, themes[(i + 1) % len(themes)], "today's theme")


def _plan_sun(sun, now, have, to_local):
    if sun["lat"] is None or sun["lon"] is None:
        return NOTHING
    pick = {"sunrise": sun["day"], "sunset": sun["night"]}
    events = sun_events(now.date(), sun["lat"], sun["lon"], to_local)
    past = [e for e in events if e[0] <= now]
    coming = [e for e in events if e[0] > now]
    if past:
        last = past[-1][1]
    elif coming:
        last = "sunset" if coming[0][1] == "sunrise" else "sunrise"     # still waiting for the first one
    else:                                                # no sunrise or sunset for days: midnight sun or polar night
        last = "sunrise" if sun_times(now.date(), sun["lat"], sun["lon"])[2] == "day" else "sunset"
    if not coming:                                       # look further ahead for the day the sun comes back
        for n in range(2, 200):
            coming = [e for e in sun_events(now.date(), sun["lat"], sun["lon"], to_local, days=(n,)) if e[0] > now]
            if coming:
                break
    theme = pick[last] if pick[last] in have else None
    why = "since sunrise" if last == "sunrise" else "since sunset"
    for when, kind in coming:
        if kind != last and pick[kind] in have and pick[kind] != theme:
            return Plan(theme, when, pick[kind], why)
    return Plan(theme, None, None, why)


def decide(desired, current, done, *, busy=False, full_screen=False, paused=False):
    """What to do this minute, given the plan's theme (`desired`), the theme on the PC now (`current`) and the
    theme the schedule last dealt with (`done`: None when the app has just started or the schedule was changed).

        "wait"      nothing to do: off, paused, or this part of the schedule has already been dealt with (so a
                    theme the user chose by hand since then is left alone until the schedule next changes)
        "mark"      the right theme is already showing: note it as dealt with
        "retry"     another theme is being applied at this moment: look again shortly
        "postpone"  a full-screen application has the screen: look again in a few minutes
        "apply"     switch to `desired` now
    """
    if paused or not desired or desired == done:
        return "wait"
    if desired == current:
        return "mark"
    if busy:
        return "retry"
    if full_screen:
        return "postpone"
    return "apply"


# ====================================================================== in words
def describe(schedule, now, available, names=None, to_local=None):
    """One or two sentences for the Schedule window and the tray icon: what is showing and what comes next."""
    s = clean(schedule)
    names = names or {}
    if s["mode"] == "off":
        return "The schedule is off."
    p = plan(s, now, available, to_local)
    if not p.theme and not p.next_time:
        return "None of the themes in the schedule is installed, so nothing will change."
    words = f"Now: {names.get(p.theme, p.theme)} ({p.why})." if p.theme else "Now: no change (that theme is not installed)."
    if p.next_time:
        day = "" if p.next_time.date() == now.date() else (
            " tomorrow" if p.next_time.date() == now.date() + dt.timedelta(days=1) else p.next_time.strftime(" on %d %B"))
        words += f" Next: {names.get(p.next_theme, p.next_theme)} at {p.next_time.strftime('%H:%M')}{day}."
    if s["paused"]:
        words = "Paused. " + words
    return words
