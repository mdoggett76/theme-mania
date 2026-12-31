using System.Globalization;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania;

public enum ScheduleMode { Off, Times, Sun, Daily }

/// <summary>A time of day and the theme that starts then.</summary>
public sealed record TimedTheme(TimeOnly Time, string Theme);

/// <summary>Which theme should be showing, and when that next changes. A null theme: leave the PC as it is.</summary>
public sealed record Plan(string? Theme, DateTime? NextTime, string? NextTheme, string Why)
{
    public static readonly Plan Nothing = new(null, null, null, "");
}

/// <summary>What the schedule does this minute.</summary>
public enum Decision
{
    /// <summary>Nothing to do: off, paused, or this part of the schedule has already been dealt with (so a theme the user
    /// chose by hand since then is left alone until the schedule next changes).</summary>
    Wait,
    /// <summary>The right theme is already showing: note it as dealt with.</summary>
    Mark,
    /// <summary>Another theme is being applied at this moment: look again shortly.</summary>
    Retry,
    /// <summary>A full-screen application has the screen: look again in a few minutes.</summary>
    Postpone,
    /// <summary>Switch now.</summary>
    Apply,
}

/// <summary>
/// Scheduled theme switching: the rules, with no clock, no files and no windows of their own.
///
/// Themes are named by slug. A theme that is no longer installed is passed over, and when nothing usable is left the plan's
/// theme is null. Times are local wall-clock times. The app asks "which theme should be showing now?" every half minute
/// rather than sleeping until a worked-out moment, so the clocks going forward or back cannot make it miss a change.
/// Sunrise and sunset are worked out here, in UTC (no lookups), and turned into local time by Windows' own rules.
/// </summary>
public sealed partial record Schedule
{
    public ScheduleMode Mode { get; init; }
    public bool Paused { get; init; }
    public IReadOnlyList<TimedTheme> Times { get; init; } = [];
    public string DayTheme { get; init; } = "";
    public string NightTheme { get; init; } = "";
    public double? Latitude { get; init; }
    public double? Longitude { get; init; }
    public string Place { get; init; } = "";
    public IReadOnlyList<string> DailyThemes { get; init; } = [];
    public DateOnly? DailyStart { get; init; }

    public static readonly (ScheduleMode Mode, string Words)[] ModeLabels =
    [
        (ScheduleMode.Off, "Off"), (ScheduleMode.Times, "Change theme at set times"),
        (ScheduleMode.Sun, "Follow sunrise and sunset"), (ScheduleMode.Daily, "A different theme each day"),
    ];

    /// <summary>Enough to be near most people; any other place can be typed as numbers. North and east are positive.</summary>
    public static readonly (string Name, double Latitude, double Longitude)[] Cities =
    [
        ("London", 51.51, -0.13), ("Edinburgh", 55.95, -3.19), ("Cardiff", 51.48, -3.18), ("Belfast", 54.60, -5.93),
        ("Manchester", 53.48, -2.24), ("Dublin", 53.35, -6.26), ("Paris", 48.86, 2.35), ("Madrid", 40.42, -3.70),
        ("Berlin", 52.52, 13.40), ("Rome", 41.90, 12.50), ("Stockholm", 59.33, 18.07), ("Athens", 37.98, 23.73),
        ("New York", 40.71, -74.01), ("Toronto", 43.65, -79.38), ("Chicago", 41.88, -87.63),
        ("Denver", 39.74, -104.99), ("Los Angeles", 34.05, -118.24), ("Vancouver", 49.28, -123.12),
        ("São Paulo", -23.55, -46.63), ("Cape Town", -33.92, 18.42), ("Dubai", 25.20, 55.27), ("Delhi", 28.61, 77.21),
        ("Singapore", 1.35, 103.82), ("Tokyo", 35.68, 139.69), ("Sydney", -33.87, 151.21), ("Auckland", -36.85, 174.76),
    ];

    // ====================================================================== reading and writing
    /// <summary>"8:00", "08:00", "8.30" or "19"; null when it is not a time of day.</summary>
    public static TimeOnly? ParseTime(string? text)
    {
        var m = TimePattern().Match(text ?? "");
        if (!m.Success) return null;
        int hour = int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture);
        int minute = m.Groups[2].Success ? int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) : 0;
        return hour < 24 && minute < 60 ? new TimeOnly(hour, minute) : null;
    }

    [GeneratedRegex(@"^\s*([0-9]{1,2})(?:\s*[:.]\s*([0-9]{2}))?\s*$")]
    private static partial Regex TimePattern();

    /// <summary>A latitude or longitude typed by hand ("51.5", "-0.13", "51,5"); null when it is not one in range.</summary>
    public static double? ParseNumber(string? text, double limit) =>
        double.TryParse((text ?? "").Trim().Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out double v)
        && double.IsFinite(v) && Math.Abs(v) <= limit ? v : null;

    private static string Text(JsonNode? node) => node is JsonValue v ? v.TryGetValue(out string? s) ? s ?? "" : v.ToString() : "";

    /// <summary>The schedule as it is saved. An unknown mode becomes "off"; rows and numbers that make no sense are dropped.</summary>
    public static Schedule Read(JsonNode? saved)
    {
        var s = saved as JsonObject;
        var sun = s?["sun"] as JsonObject;
        var daily = s?["daily"] as JsonObject;
        var times = from row in (s?["times"] as JsonArray)?.OfType<JsonObject>() ?? []
                    let time = ParseTime(Text(row["time"]))
                    let theme = Text(row["theme"])
                    where time != null && theme.Length > 0
                    select new TimedTheme(time.Value, theme);
        return new Schedule
        {
            Mode = Text(s?["mode"]) switch { "times" => ScheduleMode.Times, "sun" => ScheduleMode.Sun, "daily" => ScheduleMode.Daily, _ => ScheduleMode.Off },
            Paused = s?["paused"] is JsonValue p && p.TryGetValue(out bool paused) && paused,
            Times = times.OrderBy(t => t.Time).ToList(),
            DayTheme = Text(sun?["day"]), NightTheme = Text(sun?["night"]), Place = Text(sun?["place"]),
            Latitude = ParseNumber(Text(sun?["lat"]), 90), Longitude = ParseNumber(Text(sun?["lon"]), 180),
            DailyThemes = (daily?["themes"] as JsonArray)?.Select(Text).Where(t => t.Length > 0).ToList() ?? [],
            DailyStart = DateOnly.TryParseExact(Text(daily?["start"]), "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var d) ? d : null,
        };
    }

    public JsonObject Write() => new()
    {
        ["mode"] = Mode.ToString().ToLowerInvariant(),
        ["paused"] = Paused,
        ["times"] = new JsonArray(Times.Select(t => (JsonNode)new JsonObject { ["time"] = t.Time.ToString("HH:mm", CultureInfo.InvariantCulture), ["theme"] = t.Theme }).ToArray()),
        ["sun"] = new JsonObject { ["day"] = DayTheme, ["night"] = NightTheme, ["lat"] = Latitude, ["lon"] = Longitude, ["place"] = Place },
        ["daily"] = new JsonObject
        {
            ["themes"] = new JsonArray(DailyThemes.Select(t => (JsonNode)t).ToArray()),
            ["start"] = DailyStart?.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture) ?? "",
        },
    };

    /// <summary>Why this schedule cannot be used as it stands, in plain words (empty: it can).</summary>
    public string Problem => Mode switch
    {
        ScheduleMode.Times when Times.Count == 0 => "Add at least one time and theme.",
        ScheduleMode.Sun when Latitude == null || Longitude == null =>
            "Choose a city, or type a latitude between -90 and 90 and a longitude between -180 and 180.",
        ScheduleMode.Sun when DayTheme.Length == 0 || NightTheme.Length == 0 => "Choose a theme for the day and a theme for the night.",
        ScheduleMode.Daily when DailyThemes.Count == 0 => "Tick at least one theme.",
        _ => "",
    };

    // ====================================================================== the sun
    private static double Radians(double degrees) => degrees * Math.PI / 180;
    private static double Degrees(double radians) => radians * 180 / Math.PI;

    /// <summary>The sun's declination (degrees) and the equation of time (minutes) at a Julian day (NOAA's method).</summary>
    private static (double Declination, double Equation) Sun(double julian)
    {
        double t = (julian - 2451545.0) / 36525.0;
        double l0 = Radians((280.46646 + t * (36000.76983 + t * 0.0003032)) % 360);
        double m = Radians(357.52911 + t * (35999.05029 - 0.0001537 * t));
        double e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t);
        double c = Math.Sin(m) * (1.914602 - t * (0.004817 + 0.000014 * t)) + Math.Sin(2 * m) * (0.019993 - 0.000101 * t)
                   + Math.Sin(3 * m) * 0.000289;
        double omega = Radians(125.04 - 1934.136 * t);
        double lon = Radians(Degrees(l0) + c - 0.00569 - 0.00478 * Math.Sin(omega));
        double eps = Radians(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * Math.Cos(omega));
        double y = Math.Pow(Math.Tan(eps / 2), 2);
        double eq = 4 * Degrees(y * Math.Sin(2 * l0) - 2 * e * Math.Sin(m) + 4 * e * y * Math.Sin(m) * Math.Cos(2 * l0)
                                - 0.5 * y * y * Math.Sin(4 * l0) - 1.25 * e * e * Math.Sin(2 * m));
        return (Degrees(Math.Asin(Math.Sin(eps) * Math.Sin(lon))), eq);
    }

    /// <summary>
    /// Sunrise and sunset in UTC for a calendar day at a place. Where the sun does not rise or does not set that day both are
    /// null, and Polar is "night" or "day". They are when the sun's upper edge is on the horizon, with the usual allowance for
    /// the air bending the light: good to a minute or two away from the poles.
    /// </summary>
    public static (DateTime? Rise, DateTime? Set, string? Polar) SunTimes(DateOnly day, double latitude, double longitude)
    {
        var midnight = day.ToDateTime(TimeOnly.MinValue);
        double julian = day.DayNumber + 1 + 1721424.5;
        var found = new DateTime[2];
        for (int which = 0; which < 2; which++)
        {
            double minutes = 720.0 - 4 * longitude;           // start from midday by the sun, then look twice more
            for (int look = 0; look < 3; look++)
            {
                var (decl, eq) = Sun(julian + minutes / 1440.0);
                double cos = Math.Cos(Radians(90.833)) / (Math.Cos(Radians(latitude)) * Math.Cos(Radians(decl)))
                             - Math.Tan(Radians(latitude)) * Math.Tan(Radians(decl));
                if (cos > 1) return (null, null, "night");
                if (cos < -1) return (null, null, "day");
                minutes = 720.0 - 4 * longitude - eq + (which == 0 ? -4 : 4) * Degrees(Math.Acos(cos));
            }
            found[which] = midnight.AddMinutes(minutes);
        }
        return (found[0], found[1], null);
    }

    /// <summary>A UTC date and time as this PC's local time, by Windows' own rules for that date.</summary>
    public static DateTime PcTime(DateTime utc) =>
        DateTime.SpecifyKind(DateTime.SpecifyKind(utc, DateTimeKind.Utc).ToLocalTime(), DateTimeKind.Unspecified);

    private static List<(DateTime When, bool Rise)> SunEvents(DateOnly day, double latitude, double longitude,
        Func<DateTime, DateTime> toLocal, int from, int to)
    {
        var events = new List<(DateTime, bool)>();
        for (int n = from; n <= to; n++)
            if (SunTimes(day.AddDays(n), latitude, longitude) is { Rise: { } rise, Set: { } set })
            {
                events.Add((toLocal(rise), true));
                events.Add((toLocal(set), false));
            }
        events.Sort((a, b) => a.Item1.CompareTo(b.Item1));
        return events;
    }

    // ====================================================================== which theme, and when it changes
    /// <summary>
    /// Which theme should be showing at `now` (local time) and when that next changes. A paused schedule still has a plan
    /// (the Schedule window shows it); <see cref="Decide"/> is what holds it back.
    /// </summary>
    public Plan PlanAt(DateTime now, IEnumerable<string> available, Func<DateTime, DateTime>? toLocal = null)
    {
        var have = available.ToHashSet();
        return Mode switch
        {
            ScheduleMode.Times => PlanTimes(now, have),
            ScheduleMode.Sun => PlanSun(now, have, toLocal ?? PcTime),
            ScheduleMode.Daily => PlanDaily(now, have),
            _ => Plan.Nothing,
        };
    }

    private Plan PlanTimes(DateTime now, HashSet<string> have)
    {
        // two rows for the same minute: the later one counts
        var rows = Times.Where(t => have.Contains(t.Theme)).GroupBy(t => t.Time).Select(g => g.Last()).OrderBy(t => t.Time).ToList();
        if (rows.Count == 0) return Plan.Nothing;
        var at = new TimeOnly(now.Hour, now.Minute);
        var current = rows.LastOrDefault(r => r.Time <= at) ?? rows[^1];          // before today's first time, yesterday's last holds
        string why = current.Time.ToString("HH:mm", CultureInfo.InvariantCulture);
        var coming = rows.Where(r => r.Time > at).Select(r => (When: now.Date + r.Time.ToTimeSpan(), r.Theme))
            .Concat(rows.Select(r => (When: now.Date.AddDays(1) + r.Time.ToTimeSpan(), r.Theme)));
        foreach (var (when, theme) in coming)
            if (theme != current.Theme) return new Plan(current.Theme, when, theme, why);     // the same theme again changes nothing
        return new Plan(current.Theme, null, null, why);
    }

    private Plan PlanDaily(DateTime now, HashSet<string> have)
    {
        var themes = DailyThemes.Where(have.Contains).ToList();
        if (themes.Count == 0) return Plan.Nothing;
        if (themes.Count == 1) return new Plan(themes[0], null, null, "today's theme");
        int days = DateOnly.FromDateTime(now).DayNumber - (DailyStart ?? new DateOnly(2026, 1, 1)).DayNumber;
        int i = (days % themes.Count + themes.Count) % themes.Count;
        return new Plan(themes[i], now.Date.AddDays(1), themes[(i + 1) % themes.Count], "today's theme");
    }

    private Plan PlanSun(DateTime now, HashSet<string> have, Func<DateTime, DateTime> toLocal)
    {
        if (Latitude is not { } lat || Longitude is not { } lon) return Plan.Nothing;
        string Pick(bool rise) => rise ? DayTheme : NightTheme;
        var today = DateOnly.FromDateTime(now);
        var events = SunEvents(today, lat, lon, toLocal, -1, 1);
        var past = events.Where(e => e.When <= now).ToList();
        var coming = events.Where(e => e.When > now).ToList();
        bool up = past.Count > 0 ? past[^1].Rise
            : coming.Count > 0 ? !coming[0].Rise                                  // still waiting for the first one
            : SunTimes(today, lat, lon).Polar == "day";                           // midnight sun or polar night
        for (int n = 2; coming.Count == 0 && n < 200; n++)                        // look ahead for the day the sun comes back
            coming = SunEvents(today, lat, lon, toLocal, n, n).Where(e => e.When > now).ToList();
        string? theme = have.Contains(Pick(up)) ? Pick(up) : null;
        string why = up ? "since sunrise" : "since sunset";
        foreach (var (when, rise) in coming)
            if (rise != up && have.Contains(Pick(rise)) && Pick(rise) != theme) return new Plan(theme, when, Pick(rise), why);
        return new Plan(theme, null, null, why);
    }

    /// <summary>
    /// What to do this minute, given the plan's theme, the theme on the PC now and the theme the schedule last dealt with
    /// (null when the app has just started or the schedule was changed).
    /// </summary>
    public static Decision Decide(string? desired, string current, string? done, bool busy = false, bool fullScreen = false, bool paused = false) =>
        paused || string.IsNullOrEmpty(desired) || desired == done ? Decision.Wait
        : desired == current ? Decision.Mark
        : busy ? Decision.Retry
        : fullScreen ? Decision.Postpone
        : Decision.Apply;

    // ====================================================================== in words
    /// <summary>One or two sentences for the Schedule window and the notification area: what is showing and what comes next.</summary>
    public string Describe(DateTime now, IReadOnlyDictionary<string, string> names, IEnumerable<string>? available = null,
        Func<DateTime, DateTime>? toLocal = null)
    {
        if (Mode == ScheduleMode.Off) return "The schedule is off.";
        var p = PlanAt(now, available ?? names.Keys, toLocal);
        if (p.Theme == null && p.NextTime == null) return "None of the themes in the schedule is installed, so nothing will change.";
        string Name(string? slug) => names.GetValueOrDefault(slug ?? "", slug ?? "");
        var words = p.Theme != null ? $"Now: {Name(p.Theme)} ({p.Why})." : "Now: no change (that theme is not installed).";
        if (p.NextTime is { } next)
        {
            string day = next.Date == now.Date ? "" : next.Date == now.Date.AddDays(1) ? " tomorrow"
                : next.ToString(" 'on' dd MMMM", CultureInfo.InvariantCulture);
            words += $" Next: {Name(p.NextTheme)} at {next.ToString("HH:mm", CultureInfo.InvariantCulture)}{day}.";
        }
        return Paused ? "Paused. " + words : words;
    }
}
