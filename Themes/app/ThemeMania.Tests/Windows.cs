using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Headless;
using static ThemeMania.Tests.Screens;

namespace ThemeMania.Tests;

[Collection("Screens")]
public class Windows(Screens screens) : IDisposable
{
    private readonly TestLibrary _library = new();
    private readonly FakeEngine _engine = new();
    private readonly FakePc _pc = new();
    private readonly FakeDialogs _dialogs = new();

    public void Dispose() => _library.Dispose();

    private async Task<MainWindow> Main(bool tray = false)
    {
        var window = _library.Window(_engine, _pc, _dialogs);
        window.StartUp(tray, []);
        await Until(() => Find<StackPanel>(window, "Rows").Children.Count > 0);
        return window;
    }

    private static T Child<T>(Window owner) where T : Window => owner.OwnedWindows.OfType<T>().Single();

    // ---------------------------------------------------------------- the main window
    [Fact]
    public Task The_main_window_lists_the_themes_and_this_PC() => screens.Run(async () =>
    {
        _pc.Screens = 2;
        var window = await Main();
        await Draw(window, "main");
        Assert.Equal(["Aurora", "Ember", "Storm  (mine)"], Find<ComboBox>(window, "ThemeBox").Items.Select(i => i!.ToString()));
        Assert.Equal("4 of 6 items can take Aurora.", Find<TextBlock>(window, "Status").Text);
        Assert.False(Find<StackPanel>(window, "MineBox").IsVisible);
        Assert.True(Find<StackPanel>(window, "MonitorsBox").IsVisible);
        Find<ComboBox>(window, "ThemeBox").SelectedIndex = 2;
        Assert.True(Find<StackPanel>(window, "MineBox").IsVisible);
        window.Leave();
    });

    [Fact]
    public Task The_screensaver_delay_waits_for_the_screensaver_and_then_changes_at_once() => screens.Run(async () =>
    {
        _pc.Delay = new(false, 5, false, false);                               // another screensaver has five minutes
        var window = await Main();
        var (box, never, note) = (Find<TextBox>(window, "DelayBox"), Find<CheckBox>(window, "NeverCheck"), Find<TextBlock>(window, "DelayNote"));
        Assert.Equal(("5", false, false), (box.Text, never.IsChecked, note.IsVisible));
        void Enter(string text)
        {
            box.Text = text;
            box.RaiseEvent(new Avalonia.Input.KeyEventArgs { RoutedEvent = Avalonia.Input.InputElement.KeyDownEvent, Key = Avalonia.Input.Key.Enter });
        }
        Press(window, "ApplyButton");
        await Until(() => window.Applying == null && window.OwnedWindows.Count > 0);
        Assert.Null(_pc.Delays.Single());                                      // nothing chosen: what Windows has is kept
        window.OwnedWindows[0].Close();

        Enter("15");
        Assert.Equal(15, _library.Settings.ScreensaverDelay);
        Assert.Equal(5, _pc.Delay.Minutes);                                    // not ours: left alone
        Assert.Contains("when you apply", note.Text);
        foreach (var wrong in new[] { "", "0", "abc", "-3", "1.5" })
        {
            Enter(wrong);
            Assert.Equal("15", box.Text);
            Assert.Contains("whole number", note.Text);
        }
        box.Text = "20";                                                       // typed, and Apply pressed straight away
        Press(window, "ApplyButton");
        await Until(() => window.Applying == null && window.OwnedWindows.Count > 0);
        Assert.Equal(20, _pc.Delays.Last());
        window.OwnedWindows[0].Close();

        _pc.Delay = new(true, 20, false, false);                               // now it is ours
        Tick(never);
        Assert.True(_pc.Delay.Never);
        Assert.Equal((0, false, false), (_library.Settings.ScreensaverDelay, box.IsEnabled, note.IsVisible));
        await Draw(window, "main-never");
        Tick(never, false);
        Assert.Equal((20, false, true), (_pc.Delay.Minutes, _pc.Delay.Never, box.IsEnabled));
        Enter("45");
        Assert.Equal(45, _pc.Delay.Minutes);
        await Draw(window, "main-delay");
        _pc.Delay = _pc.Delay with { Minutes = 7 };                            // changed in Windows' own settings
        await window.Refresh();
        Assert.Equal("7", box.Text);
        _pc.Delay = _pc.Delay with { Fixed = true };
        await window.Refresh();
        Assert.Equal((false, false), (box.IsEnabled, never.IsEnabled));
        window.Leave();
    });

    [Fact]
    public Task Apply_downloads_applies_and_shows_the_result() => screens.Run(async () =>
    {
        _engine.Answers["download"] = (_, happened, _) =>
        {
            happened!("progress", new JsonObject { ["done"] = 1000000.0, ["total"] = 52000000.0 });
            return Task.FromResult<JsonNode?>(true);
        };
        _pc.Open = ["Steam"];
        _pc.Printed = "===== Summary =====\nWindowBlinds   done   \nChrome   by hand   \n\nStill to do by hand:\n  1. Open Chrome\n     and pick the theme\n  2. Press Keep\n\nLog and backups: x\n" +
                      "Prompt line not set for Windows PowerShell: PowerShell may not run scripts";
        var window = await Main();
        Press(window, "ApplyButton");
        await Until(() => window.OwnedWindows.Count > 0);
        Assert.Equal(("aurora", "WindowBlinds,DeskScapes,Icons,Terminal", false, true), _pc.Applied.Single());
        Assert.Contains("Steam is open and must close", _dialogs.Questions.Single());
        Assert.Contains("Downloading Aurora backdrop video, 52 MB…", window.LogText);
        Assert.Equal("aurora", _library.Settings.CurrentTheme);
        Assert.Equal(4, _library.Settings.LastParts.Count);
        var result = Child<ResultWindow>(window);
        await Draw(result, "result");
        result.Close();
        window.Leave();
    });

    [Fact]
    public Task A_failed_download_leaves_its_part_out() => screens.Run(async () =>
    {
        _engine.Refuse("download", "no answer from the server", "other");
        var window = await Main();
        Press(window, "ApplyButton");
        await Until(() => window.OwnedWindows.Count > 0);
        Assert.Equal("WindowBlinds,Icons,Terminal", _pc.Applied.Single().Parts);
        Assert.Equal("", _library.Settings.CurrentTheme);
        Assert.StartsWith("Finished with problems", Find<TextBlock>(window, "Status").Text);
        await Draw(Child<ResultWindow>(window), "result-problems");
        Child<ResultWindow>(window).Close();
        window.Leave();
    });

    // ---------------------------------------------------------------- the notification area and the schedule
    [Fact]
    public Task The_icons_menu_changes_theme_quietly() => screens.Run(async () =>
    {
        _engine.Say("download", true);
        _pc.Admin = false;
        _library.Settings.LastParts = ["WindowBlinds", "Icons"];
        var window = await Main(tray: true);
        Assert.False(window.IsVisible);
        Assert.Contains(window.Menu(), i => i?.Label == "Ember");
        window.Command("theme:ember");
        await Until(() => _pc.Tray!.Said.Count > 0);
        Assert.Equal(("ember", "WindowBlinds", false, false), _pc.Applied.Single());
        Assert.StartsWith("Ember has been applied. Folder and drive icons were left", _pc.Tray!.Said.Single());
        Assert.Contains("Ember applied (chosen from the notification area): WindowBlinds; left out: Icons", _library.Notes);
        Assert.StartsWith("Theme Mania: Ember", _pc.Tray.Tip);
        Assert.True(window.Menu().Single(i => i?.Label == "Ember")!.Ticked);
        window.Leave();
        Assert.True(_pc.Tray.Gone);
    });

    [Fact]
    public Task Only_one_theme_is_applied_at_a_time() => screens.Run(async () =>
    {
        _pc.Hold = new TaskCompletionSource();
        var window = await Main(tray: true);
        var first = window.Switch("ember", "test");
        await Until(() => _pc.Applied.Count > 0);
        Assert.False(await window.Switch("aurora", "test"));
        Assert.Contains("A theme is being applied", _pc.Tray!.Said.Single());
        Assert.False(window.Menu().First()!.Enabled);
        _pc.Hold.SetResult();
        Assert.True(await first);
        window.Leave();
    });

    [Fact]
    public Task The_schedule_waits_for_a_full_screen_program_then_applies_once() => screens.Run(async () =>
    {
        var now = new DateTime(2026, 12, 31, 9, 0, 0);
        var window = await Main(tray: true);
        window.Now = () => now;
        window.SaveSchedule(new Schedule { Mode = ScheduleMode.Times, Times = [new(new TimeOnly(8, 0), "ember"), new(new TimeOnly(19, 0), "aurora")] });
        _pc.Busy = true;
        await window.LookAtSchedule(out var decided);
        Assert.Equal(Decision.Postpone, decided);
        _pc.Busy = false;
        await window.LookAtSchedule(out decided);
        Assert.Null(decided);                                                 // not before the three minutes are over
        now = now.AddMinutes(4);
        await window.LookAtSchedule(out decided);
        Assert.Equal(Decision.Apply, decided);
        Assert.Equal("ember", _library.Settings.CurrentTheme);
        await window.LookAtSchedule(out decided);
        Assert.Equal(Decision.Wait, decided);
        Assert.Contains("schedule, 08:00", _library.Notes);
        window.Leave();
    });

    [Fact]
    public Task The_schedule_gives_up_after_three_tries() => screens.Run(async () =>
    {
        var now = new DateTime(2026, 12, 31, 9, 0, 0);
        _pc.Code = 1;
        var window = await Main(tray: true);
        window.Now = () => now;
        window.SaveSchedule(new Schedule { Mode = ScheduleMode.Daily, DailyThemes = ["ember"], DailyStart = new DateOnly(2026, 12, 1) });
        for (int i = 0; i < 5; i++, now = now.AddMinutes(11)) await window.LookAtSchedule(out _);
        Assert.Equal(3, _pc.Applied.Count);
        Assert.Contains("stopped trying Ember", _library.Notes);
        window.Leave();
    });

    [Theory, InlineData(ScheduleMode.Off), InlineData(ScheduleMode.Times), InlineData(ScheduleMode.Sun), InlineData(ScheduleMode.Daily)]
    public Task The_schedule_window_gives_back_what_it_was_given(ScheduleMode mode) => screens.Run(async () =>
    {
        var schedule = new Schedule
        {
            Mode = mode, Times = [new(new TimeOnly(7, 30), "aurora"), new(new TimeOnly(20, 0), "ember")], DayTheme = "aurora", NightTheme = "ember",
            Latitude = 53.48, Longitude = -2.24, Place = "Manchester", DailyThemes = ["aurora", "ember"], DailyStart = new DateOnly(2026, 1, 1),
        };
        var window = new ScheduleWindow([("aurora", "Aurora"), ("ember", "Ember")], schedule, inTray: false, () => new DateTime(2026, 12, 31, 9, 0, 0));
        window.Show();
        await Draw(window, "schedule-" + mode.ToString().ToLowerInvariant());
        Assert.Equal(schedule.Write().ToJsonString(), window.Collect().Write().ToJsonString());
        if (mode == ScheduleMode.Sun)
        {
            Find<TextBox>(window, "LatitudeBox").Text = "91";
            Press(window, "SaveButton");
            Assert.True(window.IsVisible);
            Assert.StartsWith("Choose a city", Find<TextBlock>(window, "Problem").Text);
        }
        window.Close();
    });

    [Fact]
    public void The_lights_are_put_in_words()
    {
        static JsonObject Report(string state, string steel, string logitech) =>
            new() { ["state"] = state, ["makes"] = new JsonObject { ["SteelSeries"] = steel, ["Logitech"] = logitech } };
        Assert.Equal(("", false), MainWindow.LightWords(Report("stopped", "stopped", "stopped"), true));
        var (words, warning) = MainWindow.LightWords(Report("on", "on", "absent"), true);
        Assert.StartsWith("SteelSeries: on. The lights follow the theme only while", words);
        Assert.False(warning);
        (words, warning) = MainWindow.LightWords(Report("refused", "absent", "refused"), true);
        Assert.StartsWith("Logitech: G HUB refused it. To allow it: in G HUB", words);
        Assert.True(warning);
    }

    // ---------------------------------------------------------------- the other windows
    [Fact]
    public Task The_prompt_help_opens_from_the_row() => screens.Run(async () =>
    {
        var window = new PromptHelpWindow("Windows PowerShell");
        window.Show();
        await Draw(window, "prompt-help");
        window.Close();
    });

    [Fact]
    public Task The_splash_and_a_message_are_drawn() => screens.Run(async () =>
    {
        var splash = new SplashWindow("3.0.0");
        splash.Show();
        await Draw(splash, "splash");
        splash.Close();
        var message = new MessageWindow("Delete this theme?", "Delete Storm?\n\nThis cannot be undone here.", true, "No");
        message.Show();
        await Draw(message, "message");
        message.Close();
        var colour = new ColourWindow("Primary colour", Avalonia.Media.Colors.SteelBlue);
        colour.Show();
        Assert.Equal(Avalonia.Media.Colors.SteelBlue, colour.Chosen);
        colour.MouseDown(new Avalonia.Point(318, 21), Avalonia.Input.MouseButton.Left);       // the top right corner: the colour at its strongest
        await Draw(colour, "colour");
        Assert.Equal(207, colour.Chosen.ToHsv().H, 1.5);
        Assert.InRange(colour.Chosen.ToHsv().S, 0.98, 1);
        colour.Close();
    });

    private sealed class NewerVersion : Mania.Common.Updates.IUpdateSource
    {
        public int Applied;
        public bool IsInstalled => true;
        public string? CurrentVersion => "3.1.0";
        public Task<string?> FindAsync() => Task.FromResult<string?>("3.2.0");
        public Task DownloadAsync(Action<int>? percent) => Task.CompletedTask;
        public void ApplyAndRestart() { }
        public void ApplyAfterExit() => Applied++;
    }

    [Fact]
    public Task The_update_settings_are_kept_and_an_update_found_is_offered() => screens.Run(async () =>
    {
        var source = new NewerVersion();
        var settings = new Mania.Common.Updates.UpdateSettings(new(Path.Combine(_library.Folder, "shared")), "theme-mania");
        using var updates = new Mania.Common.Updates.ProgramUpdates(source, settings);
        var main = _library.Window(_engine, _pc, _dialogs);
        bool quit = false;
        (main.Updates, main.Quit) = (updates, () => quit = true);
        main.StartUp(true, []);
        main.ShowWindow();
        Press(main, "UpdatesButton");
        var window = Child<UpdatesWindow>(main);
        Find<CheckBox>(window, "StartupCheck").IsChecked = false;
        Find<ComboBox>(window, "ScheduleBox").SelectedIndex = 3;
        Press(window, "CheckButton");
        await Until(() => Find<Button>(window, "InstallButton").IsVisible);
        await Draw(window, "updates");
        Assert.Null(updates.ReadyVersion);                            // nothing is downloaded before it is asked for
        await updates.LookAsync();                                    // what the schedule does
        await Until(() => Find<Button>(main, "UpdateReady").IsVisible);
        Assert.Contains("3.2.0", _pc.Tray!.Said.Single());

        main.Command("update");                                       // refused while a window is open
        Assert.Equal((0, false), (source.Applied, quit));
        Press(window, "SaveButton");
        Assert.Equal(new Mania.Common.Updates.UpdateChoices(false, Mania.Common.Updates.UpdateSchedule.Monthly), settings.Choices);
        await Until(() => main.OwnedWindows.Count == 0);
        await Draw(main, "update-offered");
        Assert.Contains(main.Menu(), i => i?.Key == "update");
        main.Command("update");
        Assert.Equal((1, true), (source.Applied, quit));
    });

    [Fact]
    public Task Check_now_offers_to_download_and_install() => screens.Run(async () =>
    {
        var source = new NewerVersion();
        using var updates = new Mania.Common.Updates.ProgramUpdates(source, new(new(Path.Combine(_library.Folder, "shared")), "theme-mania"));
        var main = _library.Window(_engine, _pc, _dialogs);
        bool quit = false;
        (main.Updates, main.Quit) = (updates, () => quit = true);
        main.StartUp(false, []);
        Press(main, "UpdatesButton");
        var window = Child<UpdatesWindow>(main);
        Press(window, "CheckButton");
        await Until(() => Find<Button>(window, "InstallButton").IsVisible);
        Assert.Equal("Download and install", Find<Button>(window, "InstallButton").Content);
        Press(window, "InstallButton");
        await Until(() => quit);
        Assert.Equal(1, source.Applied);
    });

    [Fact]
    public Task The_AI_settings_save_only_what_changed() => screens.Run(async () =>
    {
        var window = new AiSettingsWindow(_engine, _pc, _dialogs);
        window.Show();
        await Until(() => Find<TextBlock>(window, "CardTitle").Text == "CLAUDE");
        await Draw(window, "ai-settings");
        var openai = Find<StackPanel>(window, "Engines").Children.OfType<RadioButton>().Single(b => (string)b.Tag! == "openai");
        openai.IsChecked = true;
        Press(window, "CheckButton");
        Assert.StartsWith("Paste your API key first", Find<TextBlock>(window, "Status").Text);
        Find<TextBox>(window, "KeyBox").Text = " sk-2 ";
        _engine.Say("ai_models", new[] { "small", "large" });
        Press(window, "FindButton");
        await Until(() => Find<TextBlock>(window, "Status").Text?.Contains("2 models found") == true);
        await Draw(window, "ai-settings-openai");
        Press(window, "OkButton");
        await Until(() => !window.IsVisible);
        var saved = _engine.Last("save_ai_settings");
        Assert.Equal("""{"services":{"openai":{"key":"sk-2"}},"engine":"openai"}""", saved.ToJsonString());
    });

    [Fact]
    public Task The_preview_says_when_the_video_is_not_here() => screens.Run(async () =>
    {
        _engine.Say("preview", new
        {
            parts = new { still = (string?)null, video = (string?)null, video_mb = 52, missing = new[] { "its icons", "its Start button" } },
            palette = FakeEngine.Palette, files = new { task = Array.Empty<string>(), desk = Array.Empty<string>() }, ffmpeg = true,
        });
        var window = new PreviewWindow(_engine, ThemeInfo.Built(_library.Folder)[0], canApply: true);
        window.Show();
        await Until(() => Find<TextBlock>(window, "Note").Text?.StartsWith("The backdrop has not been downloaded yet (52 MB; it") == true);
        Assert.Contains("its Start button (a plain one stands in)", Find<TextBlock>(window, "Note").Text);
        await Draw(window, "preview");
        window.Close();
    });

    // ---------------------------------------------------------------- the theme creator
    [Fact]
    public Task A_theme_is_made_from_name_to_build() => screens.Run(async () =>
    {
        var picture = Path.Combine(_library.Folder, "sea.png");
        File.WriteAllText(picture, "");
        _dialogs.File = picture;
        _engine.Answers["make_theme"] = (_, happened, _) =>
        {
            happened!("created", new JsonObject { ["slug"] = "my-sea" });
            happened("progress", new JsonObject { ["done"] = 2, ["total"] = 9, ["text"] = "Making the cursor" });
            happened("log", new JsonObject { ["line"] = "cursor.cur" });
            return Task.FromResult<JsonNode?>(new JsonObject { ["slug"] = "my-sea", ["missing"] = new JsonArray(), ["contrast_ok"] = true });
        };
        var main = await Main();
        Press(main, "CreateButton");
        await Until(() => main.OwnedWindows.Count > 0);
        var window = Child<CreatorWindow>(main);
        string? Title() => Find<TextBlock>(window, "StepTitle").Text;

        Press(window, "NextButton");
        await Until(() => Find<TextBlock>(window, "Status").Text?.StartsWith("Give the theme a name") == true);
        Find<TextBox>(window, "NameBox").Text = "Sea";
        await Draw(window, "creator-name");
        Press(window, "NextButton");
        await Until(() => Title() == "Step 2 of 4: Colours");
        await Until(() => Find<Button>(window, "AskButton").IsEnabled);
        _engine.Say("seeds_from_ai", new Dictionary<string, object>(FakeEngine.Seeds.ToDictionary(s => s.Key, s => (object)s.Value)) { ["primary"] = "#00ff88", ["summary"] = "Green water.", ["description"] = "A green sea" });
        Find<TextBox>(window, "AiBox").Text = "a green sea";
        Press(window, "AskButton");
        await Until(() => Find<TextBlock>(window, "AiStatus").Text == "Green water.");
        Assert.Equal("A green sea", Find<TextBox>(window, "DescriptionBox").Text);
        await Draw(window, "creator-colours");

        Press(window, "NextButton");
        await Until(() => Title() == "Step 3 of 4: Backdrop");
        Press(window, "NextButton");
        await Until(() => Find<TextBlock>(window, "Status").Text == "Choose a picture first.");
        Find<RadioButton>(window, "MotionKind").IsChecked = true;
        Press(window, "PictureButton");
        await Until(() => Find<TextBlock>(window, "PictureNote").Text == "sea.png (3840 × 2160)");
        Press(window, "NextButton");
        await Until(() => Find<TextBlock>(window, "Status").Text?.StartsWith("Tick at least one kind of motion") == true);
        Tick((CheckBox)Find<Avalonia.Controls.Primitives.UniformGrid>(window, "Effects").Children[1]);
        await Draw(window, "creator-backdrop");
        Press(window, "NextButton");
        await Until(() => Title() == "Step 4 of 4: Build");
        Assert.Equal("Your picture sea.png with gentle motion (rain) in a 20 second loop.", Find<TextBlock>(window, "SumBackdrop").Text);

        Press(window, "NextButton");
        await Until(() => Find<TextBlock>(window, "BuildStep").Text?.StartsWith("✓ Sea is built.") == true);
        await Draw(window, "creator-build");
        var made = _engine.Last("make_theme");
        Assert.Equal("#00ff88", made["seeds"]!["primary"]!.GetValue<string>());
        Assert.Equal("""["rain"]""", made["backdrop"]!["effects"]!.ToJsonString());
        Assert.False(made["replace"]!.GetValue<bool>());
        _library.Add("my-sea", "Sea");
        window.Close();                                                       // as the X does
        await Until(() => main.Selected.Slug == "my-sea");
        Assert.False(_engine.Was("delete_theme"));
        main.Leave();
    });

    [Fact]
    public Task A_stopped_build_leaves_nothing_behind() => screens.Run(async () =>
    {
        _engine.Answers["make_theme"] = async (_, happened, cancel) =>
        {
            happened!("created", new JsonObject { ["slug"] = "my-storm" });
            await Task.Delay(Timeout.Infinite, cancel);
            return null;
        };
        _engine.Say("load_theme", new
        {
            name = "Storm", description = "", seeds = FakeEngine.Seeds, source = Path.Combine(_library.Folder, "theme_files.json"),
            backdrop = new { kind = "picture", effects = Array.Empty<string>() },
        });
        var window = await CreatorWindow.Open(_engine, _pc, _dialogs, "my-storm", imported: true, atBuild: true);
        window.Show();
        Press(window, "NextButton");
        await Until(() => Find<Button>(window, "CancelButton").Content as string == "Stop" && _engine.Was("make_theme"));
        window.Close();
        await Until(() => !window.IsVisible);
        Assert.Equal("The theme is still being built.\n\nStop the build and close?", _dialogs.Questions.Single());
        await Until(() => _engine.Was("delete_theme"));
        Assert.Equal("my-storm", _engine.Last("delete_theme")["slug"]!.GetValue<string>());
    });

    [Fact]
    public Task Importing_a_theme_the_user_already_has_asks_first() => screens.Run(async () =>
    {
        _engine.On("import_theme", args => args["replace"]!.GetValue<bool>() ? "my-storm" : throw new EngineException("theme", "You already have a theme called Storm."));
        _engine.Refuse("load_theme", "That theme could not be read.");
        var main = await Main();
        _dialogs.Yes = false;
        await main.Import("x.tmtheme");
        Assert.Single(_engine.Asked, a => a.Call == "import_theme");
        _dialogs.Yes = true;
        await main.Import("x.tmtheme");
        Assert.Equal(["That theme could not be read."], _dialogs.Told);
        main.Leave();
    });
}
