using System.Text;
using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;
using Avalonia.Threading;

namespace ThemeMania;

/// <summary>The last step: the summary, the build with its log, and what happens when the window closes.</summary>
public partial class CreatorWindow
{
    private readonly StringBuilder _log = new();
    private bool _building, _buildTried, _closeWhenStopped, _sure;
    private string? _slug;                        // of the name as it is now
    private string? _created;                     // a new theme this window has written (deleted again if it is never built)
    private string? _built;                       // the finished theme
    private CancellationTokenSource? _stopBuild;

    private void EnterBuild()
    {
        SumName.Text = NameBox.Text + (Description.Length > 0 ? "\n" + Description : "");
        SumBackdrop.Text = DescribeBackdrop();
        SumColours.Children.Clear();
        foreach (var (key, _, _) in SeedLabels)
        {
            var box = new Border { Width = 26, Height = 20, CornerRadius = new CornerRadius(3), BorderThickness = new Thickness(1), Background = new SolidColorBrush(Color.Parse(_corrected[key]!.GetValue<string>())) };
            box.UseResource(Border.BorderBrushProperty, "ControlBorder");
            SumColours.Children.Add(box);
        }
        BuildHint.Text = "Building makes the window skin, cursor, icons, sounds, app themes and the backdrop video. " +
            (HasMotion || Kind == BackdropKind.Video ? "A backdrop with motion or from a video takes the longest: allow several minutes. " : "It takes a few minutes. ") +
            "You can keep using the PC meanwhile. Nothing on this PC changes until you choose Apply in the main window.";
        NextButton.Content = _buildTried ? "Build again" : "Build theme";
        if (_fresh && !_buildTried)
            BuildStep.Say("This theme has been imported. Press Build theme to make it ready to apply; press Back first if you want to change anything.", "Ink");
        NextButton.Focus();
    }

    private void LogLine(string line)
    {
        _log.Append(line).Append('\n');
        BuildLog.Text = _log.ToString();
        BuildLog.CaretIndex = BuildLog.Text.Length;
    }

    private async Task Build()
    {
        _building = true;                         // at once, so that a second press does nothing
        NextButton.IsEnabled = false;
        var problem = await CheckName() ?? await CheckBackdrop();
        if (problem != null)
        {
            _building = false;
            NextButton.IsEnabled = true;
            Status.Say(problem, "Warn");
            return;
        }
        if (_created != null && _created != _slug)                // renamed after a build that failed
        {
            await DeleteQuietly(_created);
            _created = null;
        }
        _buildTried = true;
        BackButton.IsEnabled = false;
        CancelButton.Content = "Stop";
        _log.Clear();
        BuildLog.Text = "";
        BuildBar.Value = 0;
        Status.Say("");
        BuildStep.Say("Writing the theme…", "Ink");
        var args = new JsonObject
        {
            ["name"] = NameBox.Text, ["seeds"] = _seeds.DeepClone(), ["backdrop"] = Backdrop().Backdrop, ["description"] = Description,
            ["tags"] = _tags?.DeepClone(), ["replace"] = _editing != null || _created != null,
        };
        using var stop = _stopBuild = new CancellationTokenSource();
        JsonNode? result = null;
        string? failure = null;
        try { result = await _engine.Ask("make_theme", args, BuildEvent, stop.Token); }
        catch (OperationCanceledException) { failure = "The build was stopped. Press Back to change something, or Build again."; }
        catch (EngineException e)
        {
            failure = e.Words;
            if (!e.IsPlain) LogLine(e.Message);
        }
        _stopBuild = null;
        _building = false;
        CancelButton.Content = "Cancel";
        CancelButton.IsEnabled = NextButton.IsEnabled = true;

        var missing = result?["missing"]!.AsArray().Select(m => m!.GetValue<string>()).ToList() ?? [];
        if (missing.Any(m => m.EndsWith(".wba") || m == "theme.json"))
            failure = "The build ended, but the window skin was not made, so the theme cannot be applied. The details are in the log below.";
        if (failure != null)
        {
            BackButton.IsEnabled = true;
            NextButton.Content = "Build again";
            BuildStep.Say(failure, "Warn");
        }
        else
        {
            _built = result!["slug"]!.GetValue<string>();
            _created = null;                      // it is a finished theme now: closing keeps it
            _fresh = false;
            NextButton.Content = "Close";
            CancelButton.IsEnabled = BackButton.IsEnabled = false;       // to change it now, use Edit… in the main window
            BuildBar.Value = 100;
            BuildStep.Say($"✓ {NameBox.Text} is built. Close this window and it is selected in the theme list, ready for Apply. Nothing on this PC has been changed yet." +
                (missing.Count > 0 ? $" Some parts were not made ({string.Join(", ", missing.Select(m => m.Split('/', '\\')[^1]))}); see the log." : "") +
                (result["contrast_ok"] is JsonValue ok && ok.TryGetValue(out bool readable) && !readable ? " The readability check found something to look at; see the end of the log." : ""),
                missing.Count > 0 ? "Warn" : "Good");
            NextButton.Focus();
        }
        if (_closeWhenStopped)
        {
            _sure = true;
            Close();
        }
    }

    private void BuildEvent(string name, JsonObject data)
    {
        if (name == "created")
        {
            if (_editing == null) _created = data["slug"]!.GetValue<string>();
        }
        else if (name == "log") LogLine(data["line"]!.GetValue<string>());
        else if (name == "progress")
        {
            int done = data["done"]!.GetValue<int>(), total = data["total"]!.GetValue<int>();
            var text = data["text"]!.GetValue<string>();
            BuildBar.Value = 100.0 * done / Math.Max(1, total);
            if (_stopBuild is { IsCancellationRequested: false }) BuildStep.Say(done >= total ? text : $"Step {done + 1} of {total}: {text}…", "Ink");
        }
    }

    private async Task DeleteQuietly(string slug)
    {
        try { await _engine.Ask("delete_theme", new { slug }); }
        catch (Exception e) when (e is EngineException or OperationCanceledException) { Log.Write($"{slug} could not be deleted: {e.Message}"); }
    }

    // ====================================================================== closing
    /// <summary>Cancel closes the window; while a build runs it is the Stop button, and only stops the build.</summary>
    private void Cancel_Click(object? sender, RoutedEventArgs e)
    {
        if (_stopBuild != null) StopBuild();
        else if (!_building) Close();
    }

    private void StopBuild()
    {
        CancelButton.IsEnabled = false;
        BuildStep.Say("Stopping the build…", "Ink");
        _stopBuild?.Cancel();
    }

    protected override void OnClosing(WindowClosingEventArgs e)
    {
        base.OnClosing(e);
        if (e.Cancel || e.CloseReason is WindowCloseReason.ApplicationShutdown or WindowCloseReason.OSShutdown) return;
        if (!_building && (_sure || (_built == null && _step == 0))) return;
        e.Cancel = true;
        if (_built != null)                       // the X or Escape: the answer is still the theme that was built
        {
            _sure = true;
            Dispatcher.UIThread.Post(Close);
            return;
        }
        AskThenClose().Watch();
    }

    private async Task AskThenClose()
    {
        if (_building)                            // the X or Escape during a build: stop it, then close
        {
            if (_stopBuild is not { } stop) return;
            if (stop.IsCancellationRequested) _closeWhenStopped = true;
            else if (await _dialogs.Ask(this, "Theme Mania", "The theme is still being built.\n\nStop the build and close?"))
            {
                _closeWhenStopped = true;
                if (_building) StopBuild();
                else
                {
                    _sure = true;                 // it ended while the question was open
                    Close();
                }
            }
            return;
        }
        if (!await _dialogs.Ask(this, "Theme Mania", "Close the theme creator?\n\nWhat you have chosen so far will not be kept.")) return;
        _sure = true;
        Close();
    }

    /// <summary>However the window is closed, the answer it gives is the theme that was built.</summary>
    private new void Close() => Close(_built);

    protected override async void OnClosed(EventArgs e)
    {
        _isClosed = true;
        _soon.Stop();
        StopPlaying();
        base.OnClosed(e);
        // A new theme that was never finished: nothing half-made is left behind.
        if (_built == null && (_created ?? (_fresh ? _editing : null)) is { } leftover) await DeleteQuietly(leftover);
        try { Directory.Delete(_temp, recursive: true); }
        catch (Exception problem) when (problem is IOException or UnauthorizedAccessException) { }
    }
}
