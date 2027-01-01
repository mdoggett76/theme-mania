using System.Text.Json.Nodes;

namespace ThemeMania.Tests;

/// <summary>What the app does without any window.</summary>
public class Rules : IDisposable
{
    private readonly string _folder = Directory.CreateTempSubdirectory("tm_rules_").FullName;

    public void Dispose() => Directory.Delete(_folder, recursive: true);

    private static DateTime At(int day, int hour, int minute = 0) => new(2026, 6, day, hour, minute, 0);
    private static readonly string[] Themes = ["a", "b", "c"];

    // ---------------------------------------------------------------- the schedule
    [Theory, InlineData("8:00", "08:00"), InlineData("8.30", "08:30"), InlineData("19", "19:00"), InlineData("24:00", null), InlineData("8:60", null), InlineData("x", null), InlineData("", null)]
    public void Times_are_read_as_people_type_them(string typed, string? time) => Assert.Equal(time, Schedule.ParseTime(typed)?.ToString("HH:mm"));

    [Fact]
    public void Set_times_hold_from_one_to_the_next_and_over_midnight()
    {
        var s = new Schedule { Mode = ScheduleMode.Times, Times = [new(new TimeOnly(8, 0), "a"), new(new TimeOnly(19, 0), "b"), new(new TimeOnly(20, 0), "gone")] };
        Assert.Equal("b", s.PlanAt(At(1, 7, 59), Themes).Theme);
        Assert.Equal(new Plan("a", At(1, 19), "b", "08:00"), s.PlanAt(At(1, 8), Themes));
        Assert.Equal(new Plan("b", At(2, 8), "a", "19:00"), s.PlanAt(At(1, 23), Themes));
    }

    [Fact]
    public void A_different_theme_each_day_goes_round()
    {
        var s = new Schedule { Mode = ScheduleMode.Daily, DailyThemes = ["a", "b", "gone"], DailyStart = new DateOnly(2026, 6, 1) };
        Assert.Equal(["a", "b", "a"], new[] { 1, 2, 3 }.Select(d => s.PlanAt(At(d, 12), Themes).Theme));
        Assert.Equal(At(2, 0), s.PlanAt(At(1, 12), Themes).NextTime);
    }

    [Fact]
    public void The_sun_rises_and_sets_when_it_should()
    {
        var (rise, set, _) = Schedule.SunTimes(new DateOnly(2026, 6, 21), 51.51, -0.13);          // London: 04:43 and 21:21 BST
        Assert.InRange((rise!.Value - At(21, 3, 43)).TotalMinutes, -3, 3);
        Assert.InRange((set!.Value - At(21, 20, 21)).TotalMinutes, -3, 3);
        Assert.Equal("day", Schedule.SunTimes(new DateOnly(2026, 6, 21), 78, 15).Polar);
        Assert.Equal("night", Schedule.SunTimes(new DateOnly(2026, 12, 21), 78, 15).Polar);
        var s = new Schedule { Mode = ScheduleMode.Sun, DayTheme = "a", NightTheme = "b", Latitude = 51.51, Longitude = -0.13 };
        Assert.Equal("a", s.PlanAt(At(21, 12), Themes, t => t).Theme);
        Assert.Equal("b", s.PlanAt(At(21, 23), Themes, t => t).Theme);
        Assert.Equal("b", s.PlanAt(At(21, 2), Themes, t => t).Theme);
    }

    [Fact]
    public void The_schedule_leaves_a_theme_chosen_by_hand_alone()
    {
        Assert.Equal(Decision.Wait, Schedule.Decide("a", "b", done: "a"));
        Assert.Equal(Decision.Mark, Schedule.Decide("a", "a", null));
        Assert.Equal(Decision.Retry, Schedule.Decide("a", "b", null, busy: true));
        Assert.Equal(Decision.Postpone, Schedule.Decide("a", "b", null, fullScreen: true));
        Assert.Equal(Decision.Wait, Schedule.Decide("a", "b", null, paused: true));
        Assert.Equal(Decision.Apply, Schedule.Decide("a", "b", null));
    }

    // ---------------------------------------------------------------- the settings file
    [Fact]
    public void The_apps_settings_keep_what_the_engine_wrote()
    {
        var file = Path.Combine(_folder, "settings.json");
        File.WriteAllText(file, "\uFEFF" + """{"version":1,"engine":"claude","app":{"later":5}}""");
        var settings = new AppSettings(file) { CurrentTheme = "aurora", LastParts = ["Steam"] };
        settings.Schedule = new Schedule { Mode = ScheduleMode.Daily, DailyThemes = ["a"] };
        var root = JsonNode.Parse(File.ReadAllText(file))!;
        Assert.Equal("claude", root["engine"]!.GetValue<string>());
        Assert.Equal(5, root["app"]!["later"]!.GetValue<int>());
        var again = new AppSettings(file);
        Assert.Equal("aurora", again.CurrentTheme);
        Assert.Equal(["Steam"], again.LastParts);
        Assert.Equal(ScheduleMode.Daily, again.Schedule.Mode);
        Assert.False(File.Exists(file + ".lock"));
    }

    [Fact]
    public void A_damaged_settings_file_is_set_aside()
    {
        var file = Path.Combine(_folder, "settings.json");
        File.WriteAllText(file, "{oops");
        var settings = new AppSettings(file);
        Assert.Equal("", settings.CurrentTheme);
        settings.CurrentTheme = "ember";
        Assert.Equal("ember", settings.CurrentTheme);
        Assert.Equal("{oops", File.ReadAllText(Path.Combine(_folder, "settings.damaged.json")));
    }

    // ---------------------------------------------------------------- the library after an update
    private void Ship(string version, params string[] files)
    {
        var shipped = Path.Combine(_folder, "shipped");
        if (Directory.Exists(shipped)) Directory.Delete(shipped, true);
        foreach (var file in files)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(shipped, file))!);
            File.WriteAllText(Path.Combine(shipped, file), version);
        }
    }

    [Fact]
    public void An_update_replaces_shipped_files_and_leaves_the_users_own()
    {
        string shipped = Path.Combine(_folder, "shipped"), library = Path.Combine(_folder, "library");
        Ship("1", "Setup-Theme.ps1", "old/gone.txt", "build/aurora/theme.json");
        Assert.Empty(Library.Sync(shipped, library, "1"));
        Assert.False(Library.NeedsSync(library, "1"));
        Directory.CreateDirectory(Path.Combine(library, "themes", "my-storm"));
        File.WriteAllText(Path.Combine(library, "themes", "my-storm", "user_theme.json"), "mine");
        Ship("2", "Setup-Theme.ps1", "build/aurora/theme.json");
        Assert.Empty(Library.Sync(shipped, library, "2"));
        Assert.False(Directory.Exists(Path.Combine(library, "old")));
        Assert.Equal("2", File.ReadAllText(Path.Combine(library, "Setup-Theme.ps1")));
        Assert.Equal("mine", File.ReadAllText(Path.Combine(library, "themes", "my-storm", "user_theme.json")));
    }

    // ---------------------------------------------------------------- what the setup prints
    [Fact]
    public void The_check_is_read_whatever_comes_before_it()
    {
        var rows = Pc.ReadCheck("""a warning {"parts":[{"part":"Steam","installed":true,"ready":false,"note":"x"},{"part":"WindowBlinds","label":"Frames","installed":true,"ready":true}]}""");
        Assert.Equal(["WindowBlinds", "Steam"], rows.Select(r => r.Part));
        Assert.Equal(new PartRow("Steam", "Steam", true, false, "x"), rows[1]);
        Assert.Single(Pc.ReadCheck("""{"parts":{"part":"Steam"}}"""));
    }

    [Fact]
    public void The_result_reads_the_table_and_the_steps()
    {
        var result = RunResult.Read("x\n======= Summary =======\nPart  Status  Note\n----  ------  ----\nSteam   failed   no such\n  folder here\nChrome  by hand\nEdge  skipped  not installed\n\n" +
                                    "Still to do by hand:\n  1. One\n     more\n  2. Two\n\nLog and backups: y");
        Assert.Equal("no such folder here", result.Results[0].Note);
        Assert.Equal(["Steam"], result.Failed);
        Assert.Equal(["Chrome"], result.ByHand);
        Assert.Equal(["One\nmore", "Two"], result.Steps);
        Assert.False(result.Headline("Aurora", true, []).Good);
    }

    [Fact]
    public void A_backdrop_two_parts_share_is_downloaded_once()
    {
        using var library = new TestLibrary();
        var theme = ThemeInfo.Built(library.Folder)[0];
        var files = new ThemeFiles(library.Folder);
        var (file, parts) = files.Missing(theme, ["DeskScapes", "Screensaver", "Steam"]).Single();
        Assert.Equal("backdrop video", file.What);
        Assert.Equal(["DeskScapes", "Screensaver"], parts);
        Assert.Empty(files.Missing(theme, "Steam"));
    }
}

/// <summary>The app's side of the conversation with the engine, with the real engine.</summary>
public sealed class EngineTalk : IDisposable
{
    private readonly string? _library = Paths.FindLibrary();
    private readonly string _folder = Directory.CreateTempSubdirectory("tm_engine_").FullName;

    public void Dispose() => Directory.Delete(_folder, recursive: true);

    [Fact]
    public async Task The_engine_answers_refuses_and_stops()
    {
        Assert.NotNull(_library);
        Environment.SetEnvironmentVariable("THEME_MANIA_SETTINGS", Path.Combine(_folder, "settings.json"));
        using var engine = new Engine(_library);
        var creator = (await engine.Ask("creator"))!;
        Assert.Contains(".png", creator["picture_types"]!.AsArray().Select(t => t!.GetValue<string>()));
        var palette = new Palette((await engine.Ask("expand", new { seeds = FakeEngine.Seeds }))!["palette"]!.AsObject());
        foreach (var name in new[] { "BG_0", "BG_1", "BG_2", "BG_3", "BG_4", "GREEN", "GREEN_HI", "GRAD_END", "TEXT", "TEXT_2", "TITLE_TEXT", "TEXT_ON_RED", "TEXT_ON_GREEN", "LINE",
                     "LINE_DIM", "RED", "SKIN_SELECTION", "PREVIEW_BG" }) _ = palette[name];
        Assert.True((await Assert.ThrowsAsync<EngineException>(() => engine.Ask("check_name", new { name = "?" }))).IsPlain);
        Assert.Equal("other", (await Assert.ThrowsAsync<EngineException>(() => engine.Ask("no_such_call"))).Kind);          // whether or not there is a Python here

        // a loop that plays until it is stopped
        var picture = Path.Combine(_folder, "p.png");
        new Builder.Picture(64, 36, [.. Enumerable.Repeat<byte>(90, 64 * 36 * 3)]).SavePng(picture);
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(30));
        int frames = 0;
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => engine.Ask("play_motion", new { path = picture, effects = new[] { "drift" }, seconds = 4 },
            (name, _) => { if (name == "frame" && Interlocked.Increment(ref frames) == 3) stop.Cancel(); }, stop.Token));
        Assert.True(frames >= 3);

        // what Python answers, where there is one with the packages it needs
        JsonNode hello;
        try { hello = (await engine.Ask("hello"))!; }
        catch (EngineException e) when (e.Kind == "other") { return; }
        Assert.NotEmpty(hello["providers"]!.AsArray());
    }
}
