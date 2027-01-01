using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace ThemeMania;

/// <summary>A change of theme made without asking: from the icon's menu, or by the schedule.</summary>
/// <param name="LeftOut">Parts left as they are because they need administrator rights.</param>
public sealed record QuietChange(string Why, bool Scheduled, IReadOnlyList<string> LeftOut);

/// <summary>
/// The notification area, the schedule and the device lights.
///
/// A theme chosen from the icon's menu, or by the schedule, is applied by the same Apply as the button, quietly: the parts are
/// the ones ticked the last time Apply was pressed (of those that are ready now), nobody is asked anything, an open Steam or
/// Edge is left alone, and the result is a notification and a line in theme_changes.log. Only one
/// theme is ever being applied: a second request is refused, and the schedule looks again later. The same goes while one of the
/// app's own windows is open (the theme creator may be building), and the schedule also waits while a full-screen application
/// has the screen.
///
/// The lights follow the theme last applied, not the one merely selected, and only while the app runs: leaving and unticking
/// give the user's own lighting back.
/// </summary>
public partial class MainWindow
{
    private static readonly TimeSpan LookEvery = TimeSpan.FromSeconds(30);
    private static readonly TimeSpan PostponeFor = TimeSpan.FromMinutes(3), RetryAfter = TimeSpan.FromMinutes(10);
    private const int Tries = 3;
    private static readonly string[] NeedsAdmin = ["Icons"];

    private ITrayIcon? _tray;
    private bool _quitting, _started, _elevate, _toldHidden;
    private string[] _args = [];
    private string? _pending;                    // the theme of a quiet change being got ready
    private string? _done;                       // the theme the schedule last dealt with
    private DateTime? _retryAt;
    private int _failures;
    private string? _postponedFor;
    private readonly DispatcherTimer _lookAtClock = new() { Interval = LookEvery };
    private readonly DispatcherTimer _lookAtLights = new() { Interval = TimeSpan.FromSeconds(2) };

    /// <summary>Ends the program.</summary>
    public Action Quit { get; set; } = () => { };

    /// <summary>The clock (the tests set it).</summary>
    public Func<DateTime> Now { get; set; } = () => DateTime.Now;

    private void SetUpOptions()
    {
        KeepCheck.IsChecked = _settings.KeepInTray;
        AutostartCheck.IsChecked = _pc.StartsWithWindows;
        // Which screens get the backdrop is only asked where there is more than one.
        MonitorsBox.IsVisible = _pc.ScreenCount > 1;
        MonitorsChoice.SelectedIndex = _settings.MainScreenOnly ? 1 : 0;
        LightsCheck.IsChecked = LightsBox.IsVisible = _settings.MatchLighting;
        _lookAtClock.Tick += (_, _) => { LookAtSchedule(); UpdateTip(); };
        _lookAtLights.Tick += (_, _) => Lights("lights_state").Watch();
    }

    /// <summary>Shows the window, or stays in the notification area, and starts looking at the clock.</summary>
    public void StartUp(bool inTray, string[] args)
    {
        _started = true;
        _args = args.Where(a => a != Autostart.Argument).ToArray();
        // Started with Windows, so without administrator rights: opening the window starts it again with them.
        _elevate = inTray && !_pc.IsAdmin && !args.Contains("--no-admin");
        bool icon = (inTray || _settings.KeepInTray) && EnsureTray();
        if (!inTray || !icon) Show();
        _lookAtClock.Start();
        DispatcherTimer.RunOnce(LookAtSchedule, TimeSpan.FromSeconds(3));                // soon after starting: catch up
        RefreshCatalogue().Watch();
        StartLights().Watch();
    }

    private bool HasOpenWindow => OwnedWindows.Count > 0;

    private void HideInTray()
    {
        Hide();
        if (_toldHidden) return;
        _toldHidden = true;
        _tray?.Notify("Theme Mania is still running", "Right-click this icon to change theme, open Theme Mania or exit.");
    }

    public void ShowWindow()
    {
        if (_elevate)
        {
            _elevate = false;
            StopTray();                                                                  // or the new copy would find this one
            if (_pc.RestartAsAdmin(_args))
            {
                Leave();
                return;
            }
            EnsureTray();
        }
        Show();
        if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal;
        Activate();
    }

    /// <summary>Ends the program: gone from the screen at once, then the engine gives the lights back.</summary>
    public void Leave()
    {
        if (_quitting) return;
        _quitting = true;
        _lookAtClock.Stop();
        _lookAtLights.Stop();
        StopTray();
        Hide();
        Quit();
    }

    // -------------------------------------------------- the icon
    private bool EnsureTray()
    {
        _tray ??= _pc.ShowTrayIcon(Tip(), Menu, key => Dispatcher.UIThread.Post(() => Command(key)), () => Dispatcher.UIThread.Post(ShowWindow));
        return _tray != null;
    }

    private void StopTray()
    {
        _tray?.Dispose();
        _tray = null;
    }

    private Dictionary<string, string> Names => _themes.ToDictionary(t => t.Slug, t => t.Name);

    /// <summary>The icon's menu. Called on the icon's thread, so it only reads.</summary>
    public IReadOnlyList<TrayItem?> Menu()
    {
        var current = _settings.CurrentTheme;
        var schedule = _settings.Schedule;
        bool free = Applying == null && _pending == null;
        List<TrayItem?> items = [.. _themes.Select(t => new TrayItem(t.Name, "theme:" + t.Slug, t.Slug == current, free))];
        items.AddRange([null, new TrayItem("Open Theme Mania", "open")]);
        if (schedule.Mode != ScheduleMode.Off) items.Add(new TrayItem("Pause schedule", "pause", schedule.Paused));
        if (_updates?.ReadyVersion is { } version) items.Add(new TrayItem($"Restart into version {version}", "update", Enabled: free));
        items.AddRange([null, new TrayItem("Exit", "exit")]);
        return items;
    }

    public void Command(string key)
    {
        if (key.StartsWith("theme:")) Switch(key[6..], "chosen from the notification area").Watch();
        else if (key == "open") ShowWindow();
        else if (key == "update") RestartToUpdate();
        else if (key == "exit") Leave();
        else if (key == "pause")
        {
            var schedule = _settings.Schedule;
            _settings.Schedule = schedule with { Paused = !schedule.Paused };
            _settings.Note(schedule.Paused ? "schedule resumed" : "schedule paused", Now());
            UpdateTip();
        }
    }

    private string Tip()
    {
        var names = Names;
        var words = "Theme Mania" + (names.TryGetValue(_settings.CurrentTheme, out var name) ? ": " + name : "");
        var schedule = _settings.Schedule;
        return schedule.Mode == ScheduleMode.Off ? words : words + "\n" + schedule.Describe(Now(), names);
    }

    private void UpdateTip() => _tray?.SetTip(Tip());

    /// <summary>A notification from the icon when there is one; the main window's status line as well.</summary>
    private void Announce(string text, bool warning = false)
    {
        _tray?.Notify("Theme Mania", text, warning);
        Status.Say(text, warning ? "Bad" : "Good");
    }

    // -------------------------------------------------- changing theme quietly
    /// <summary>
    /// The parts a quiet change applies: those ticked last time that are ready now (all the ready ones when Apply has never
    /// been pressed), less any that need administrator rights the app does not have.
    /// </summary>
    public static (IReadOnlyList<string> Parts, IReadOnlyList<string> LeftOut) ChooseParts(IEnumerable<string> ready, IReadOnlyCollection<string> last, bool admin)
    {
        var parts = ready.Where(p => last.Count == 0 || last.Contains(p)).ToList();
        var left = parts.Where(p => !admin && NeedsAdmin.Contains(p)).ToList();
        return (parts.Except(left).ToList(), left);
    }

    /// <summary>A quiet change to a theme. False when it could not start or did not work; the user is told why.</summary>
    public async Task<bool> Switch(string slug, string why, bool scheduled = false)
    {
        var theme = _themes.FirstOrDefault(t => t.Slug == slug);
        var refusal = theme == null ? $"That theme ({slug}) is not installed any more."
            : Applying != null || _pending != null ? "A theme is being applied at the moment. Try again when it has finished."
            : HasOpenWindow ? "Close the window that is open in Theme Mania first, then choose the theme again." : null;    // the theme creator may be building
        if (refusal != null)
        {
            Announce(refusal, warning: true);
            return false;
        }
        _pending = slug;
        string? problem;
        try
        {
            var ready = (await _pc.Check(slug)).Where(r => r.Ready).Select(r => r.Part).ToList();
            var (parts, left) = ChooseParts(ready, _settings.LastParts, _pc.IsAdmin);
            problem = parts.Count == 0 ? "none of the items ticked last time can take it" : Applying != null ? "another theme was being applied" : null;
            if (problem == null) return await Apply(new ApplyJob(theme!, parts, new QuietChange(why, scheduled, left)));
        }
        catch (Exception e)
        {
            Log.Write(e);
            problem = $"this PC could not be checked ({e.Message})";
        }
        finally { _pending = null; }
        _settings.Note($"{theme!.Name} was NOT applied ({why}): {problem}", Now());
        Announce($"{theme.Name} was not applied: {problem}.", warning: true);
        if (scheduled) Scheduled(theme, false);
        return false;
    }

    /// <summary>An Apply of either kind has ended.</summary>
    private void ApplyDone(ApplyJob job, bool ok, RunResult result)
    {
        if (ok)
        {
            _settings.CurrentTheme = job.Theme.Slug;
            ApplyLights().Watch();
        }
        if (job.Quiet is not { } quiet)
        {
            _settings.LastParts = job.Parts;                                             // the next quiet change uses the same
            UpdateTip();
            return;
        }
        var name = job.Theme.Name;
        var extra = quiet.LeftOut.Count == 0 ? "" : " Folder and drive icons were left as they were: they need administrator rights (open Theme Mania and press Apply to change them).";
        if (ok)
        {
            _settings.Note($"{name} applied ({quiet.Why}): {string.Join(", ", job.Parts)}" + (quiet.LeftOut.Count > 0 ? $"; left out: {string.Join(", ", quiet.LeftOut)}" : ""), Now());
            // Steps only the user can do (Chrome takes a theme by hand) are no failure: noted, and never asked about here.
            for (int n = 0; n < result.Steps.Count; n++)
                _settings.Note($"  to finish by hand {n + 1}: {string.Join(' ', result.Steps[n].Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries))}", Now());
            var byHand = result.Steps.Count == 0 ? "" : $" {(result.Steps.Count == 1 ? "One step is" : $"{result.Steps.Count} steps are")} left to do by hand: they are in " +
                "theme_changes.log, and shown after Apply in Theme Mania.";
            Announce($"{name} has been applied." + byHand + extra);
        }
        else
        {
            _settings.Note($"{name} finished with problems ({quiet.Why}); see the log in Theme Mania", Now());
            Announce($"{name} could not be applied completely. Open Theme Mania to see the log." + extra, warning: true);
        }
        if (quiet.Scheduled) Scheduled(job.Theme, ok);
        UpdateTip();
    }

    // -------------------------------------------------- the schedule
    private void Scheduled(ThemeInfo theme, bool ok)
    {
        if (!ok && ++_failures < Tries)
        {
            _retryAt = Now() + RetryAfter;
            return;
        }
        if (!ok) _settings.Note($"the schedule has stopped trying {theme.Name} until its next change", Now());
        (_done, _failures, _retryAt) = (theme.Slug, 0, null);
    }

    private void LookAtSchedule() => LookAtSchedule(out _);

    /// <summary>One look at the clock: does the schedule want another theme now?</summary>
    public Task LookAtSchedule(out Decision? decided)
    {
        decided = null;
        try
        {
            var schedule = _settings.Schedule;
            var now = Now();
            if (_quitting || schedule.Mode == ScheduleMode.Off || now < _retryAt) return Task.CompletedTask;
            _retryAt = null;
            var plan = schedule.PlanAt(now, _themes.Select(t => t.Slug));
            decided = Schedule.Decide(plan.Theme, _settings.CurrentTheme, _done, Applying != null || _pending != null || HasOpenWindow,
                plan.Theme != null && plan.Theme != _done && _pc.ScreenIsBusy, schedule.Paused);
            switch (decided)
            {
                case Decision.Mark:
                    _done = plan.Theme;
                    break;
                case Decision.Postpone:
                    _retryAt = now + PostponeFor;
                    if (_postponedFor == plan.Theme) break;                              // one line in the log, not one every three minutes
                    _postponedFor = plan.Theme;
                    _settings.Note($"{Names.GetValueOrDefault(plan.Theme!, plan.Theme!)} is due ({plan.Why}) but a full-screen application is in use: waiting", now);
                    break;
                case Decision.Apply:
                    _postponedFor = null;
                    return Switch(plan.Theme!, "schedule, " + plan.Why, scheduled: true);
            }
        }
        catch (Exception e) { Log.Write(e); }                                            // the schedule must never take the app down
        return Task.CompletedTask;
    }

    private async void Schedule_Click(object? sender, RoutedEventArgs e)
    {
        var window = new ScheduleWindow(_themes.Select(t => (t.Slug, t.Name)).ToList(), _settings.Schedule, _settings.KeepInTray, Now);
        if (await window.ShowDialog<Schedule?>(this) is { } saved) SaveSchedule(saved);
    }

    public void SaveSchedule(Schedule schedule)
    {
        _settings.Schedule = schedule;
        (_done, _retryAt, _failures, _postponedFor) = (null, null, 0, null);
        _settings.Note("schedule saved: " + Schedule.ModeLabels.First(m => m.Mode == schedule.Mode).Words, Now());
        UpdateTip();
        if (_started) DispatcherTimer.RunOnce(LookAtSchedule, TimeSpan.FromMilliseconds(500));      // what should be showing now, straight away
    }

    // -------------------------------------------------- the options
    private void Keep_Click(object? sender, RoutedEventArgs e)
    {
        _settings.KeepInTray = KeepCheck.IsChecked == true;
        if (!_started) return;
        if (_settings.KeepInTray) EnsureTray();
        else StopTray();
    }

    private async void Autostart_Click(object? sender, RoutedEventArgs e)
    {
        bool on = AutostartCheck.IsChecked == true;
        try { await _pc.StartWithWindows(on); }
        catch (Exception problem)
        {
            AutostartCheck.IsChecked = _pc.StartsWithWindows;
            await Tell($"The Startup shortcut could not be {(on ? "made" : "removed")}:\n\n{problem.Message}", warning: true);
            return;
        }
        if (!on || KeepCheck.IsChecked == true) return;
        KeepCheck.IsChecked = true;                                                      // started in the notification area, it should stay there
        Keep_Click(null, e);
    }

    private void Monitors_SelectionChanged(object? sender, SelectionChangedEventArgs e)
    {
        bool main = MonitorsChoice.SelectedIndex == 1;
        if (main != _settings.MainScreenOnly) _settings.MainScreenOnly = main;
    }

    // -------------------------------------------------- device lighting (SteelSeries, Logitech)
    private async Task StartLights()
    {
        try
        {
            if (!_settings.MatchLighting && (await _engine.Ask("lights_there"))?.GetValue<bool>() != true) return;
            LightsBox.IsVisible = true;
            await ApplyLights();
        }
        catch (Exception e) when (e is EngineException or OperationCanceledException) { Log.Write("lighting: " + e.Message); }
    }

    private async Task ApplyLights()
    {
        if (!_settings.MatchLighting) return;
        if (_settings.CurrentTheme is { Length: > 0 } theme) await Lights("lights_apply", new { slug = theme });
        else LightsStatus.Say("The lights will change the next time a theme is applied.");
    }

    private async void Lights_Click(object? sender, RoutedEventArgs e)
    {
        _settings.MatchLighting = LightsCheck.IsChecked == true;
        if (_settings.MatchLighting) await ApplyLights();
        else await Lights("lights_stop", new { remove = true });
    }

    private async Task Lights(string call, object? args = null)
    {
        try
        {
            var report = (await _engine.Ask(call, args))!.AsObject();
            var (words, warning) = LightWords(report, _settings.MatchLighting);
            if (_settings.CurrentTheme.Length > 0 || !_settings.MatchLighting) LightsStatus.Say(words, warning ? "Warn" : "Muted");
        }
        catch (Exception e) when (e is EngineException or OperationCanceledException)
        {
            Log.Write("lighting: " + e.Message);
            LightsStatus.Say("could not be started", "Warn");
        }
        // The programs that own the lights come and go: the status is kept up to date while they are followed.
        if (_quitting) return;
        if (_settings.MatchLighting && _settings.CurrentTheme.Length > 0) _lookAtLights.Start();
        else _lookAtLights.Stop();
    }

    /// <summary>The status line: each make that is there by name, then what the user should know.</summary>
    public static (string Words, bool Warning) LightWords(JsonObject report, bool wanted)
    {
        var whole = report["state"]?.GetValue<string>();
        if (!wanted || whole == "stopped") return ("", false);
        if (whole == "error") return ("That theme's colours could not be read for the lights.", true);
        List<string> said = [], hints = [];
        bool on = false, warning = false;
        foreach (var (make, node) in report["makes"]!.AsObject())
        {
            var state = node?.GetValue<string>();
            bool logitech = make == "Logitech";
            var program = logitech ? "G HUB" : "SteelSeries GG";
            var words = state switch
            {
                "starting" => "starting…", "on" => "on", "waiting" => $"waiting for {program}",
                "refused" => $"{program} refused it" + (logitech ? "" : " (restart SteelSeries GG, then tick this box again)"),
                "error" => "could not be started", _ => null,                             // absent or stopped: nothing to say of it
            };
            if (words == null) continue;
            said.Add($"{make}: {words}.");
            on |= state == "on";
            warning |= state is "waiting" or "refused" or "error";
            if (logitech && state is ("on" or "refused")) hints.Add("in G HUB, open the device’s LIGHTSYNC settings and turn off “Windows Settings”");
            else if (state == "on") hints.Add("check that SteelSeries GG shows the device");
        }
        if (on) said.Add("The lights follow the theme only while Theme Mania is running.");
        if (hints.Count > 0) said.Add((on ? "If they do not change: " : "To allow it: ") + string.Join("; ", hints) + ".");
        return (string.Join(" ", said), warning);
    }
}
