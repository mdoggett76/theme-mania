using ThemeMania.Builder.Library;
using System.ComponentModel;
using System.Text;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Threading;

namespace ThemeMania;

/// <summary>A theme being applied.</summary>
/// <param name="Quiet">From the notification area or the schedule: nobody is asked anything and no window opens at the end.</param>
public sealed record ApplyJob(ThemeInfo Theme, IReadOnlyList<string> Parts, QuietChange? Quiet);

/// <summary>
/// The main window: the list of themes, the apps on this PC that can take the chosen one, and Apply with its log.
/// This part has the list, the checks and Apply; MainWindow.Creator.cs the user's own themes, MainWindow.Tray.cs the
/// notification area, the schedule and the lights.
/// </summary>
public partial class MainWindow : ManiaWindow
{
    /// <summary>These can't be applied without their download.</summary>
    private static readonly string[] Essential = ["DeskScapes", "Sounds", "Screensaver"];

    private readonly string _library;
    private readonly AppSettings _settings;
    private readonly IEngine _engine;
    private readonly Pc _pc;
    private readonly Dialogs _dialogs;
    private readonly ThemeFiles _files;
    private readonly Dictionary<string, CheckBox> _ticks = [];
    private readonly StringBuilder _log = new();
    private Dictionary<string, string> _labels = [];
    private IReadOnlyList<PartRow> _rows = [];
    private bool _filling;
    private int _check;

    public MainWindow(string library, Release release, AppSettings settings, IEngine engine, Pc pc, Dialogs dialogs)
    {
        (_library, _settings, _engine, _pc, _dialogs) = (library, settings, engine, pc, dialogs);
        _files = new ThemeFiles(library);
        InitializeComponent();
        VersionText.Text = release.Label;
        _themes = ThemeInfo.Built(library);
        if (_themes.Count == 0) throw new InvalidDataException("No built themes were found in " + Path.Combine(library, "build") + ".");
        SetUpOptions();
        ShowThemes(null);
        SizeChanged += (_, _) => ShareHeight();
    }

    private IReadOnlyList<ThemeInfo> _themes;

    /// <summary>The theme chosen in the list.</summary>
    public ThemeInfo Selected { get; private set; } = null!;

    /// <summary>The Apply that is running; null when none is.</summary>
    public ApplyJob? Applying { get; private set; }

    /// <summary>The theme files that could not be downloaded in this run.</summary>
    private readonly List<string> _missed = [];

    public string LogText => _log.ToString();

    // -------------------------------------------------- the list
    private void ShowThemes(string? select)
    {
        _filling = true;
        ThemeBox.ItemsSource = _themes;
        ThemeBox.SelectedItem = _themes.FirstOrDefault(t => t.Slug == select) ?? _themes[0];
        _filling = false;
        Select((ThemeInfo)ThemeBox.SelectedItem);
    }

    private void ThemeBox_SelectionChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (!_filling && ThemeBox.SelectedItem is ThemeInfo theme) Select(theme);
    }

    private void Select(ThemeInfo theme)
    {
        Selected = theme;
        Look.Wear(Application.Current!, theme);
        Look.TitleBar(this);
        Still.Source = Ui.Picture(theme.Still, 600);
        NoStill.IsVisible = Still.Source == null;
        MineBox.IsVisible = theme.Mine;
        ShowCredits(theme);
        Refresh().Watch();
    }

    private void ShowCredits(ThemeInfo theme)
    {
        Credits.Children.Clear();
        CreditsScroll.Offset = default;
        if (theme.Credits.Count == 0) return;
        Credits.Children.Add(Ui.Text("Credits", "head"));
        Credits.Children.Add(Ui.Text(theme.CreditNote, "hint"));
        void Link(string words, string url)
        {
            var link = new Button { Classes = { "link" }, Margin = new Thickness(0, 4, 0, 0), Content = new TextBlock { Text = words, FontSize = 12, TextWrapping = Avalonia.Media.TextWrapping.Wrap } };
            ToolTip.SetTip(link, url);
            link.Click += (_, _) => _pc.OpenPage(url);
            Credits.Children.Add(link);
        }
        foreach (var c in theme.Credits) Link($"{c.What}: “{c.Title}” by {c.Author}", c.Url);
        if (theme.LicenceUrl.Length > 0) Link("Licence: CC BY 4.0", theme.LicenceUrl);
    }

    // -------------------------------------------------- what this PC has
    private void Refresh_Click(object? sender, RoutedEventArgs e) => Refresh().Watch();

    /// <summary>Asks Setup-Theme.ps1 which parts are installed and ready for the chosen theme.</summary>
    public async Task Refresh(bool keepStatus = false)
    {
        if (Applying != null) return;
        ShowDelay();
        int mine = ++_check;
        if (!keepStatus) Status.Say("Checking this PC…");
        RefreshButton.IsEnabled = false;
        var theme = Selected;
        try
        {
            var rows = await _pc.Check(theme.Slug);
            if (mine != _check) return;                                        // another theme has been chosen meanwhile
            ShowRows(rows);
            if (!keepStatus) Status.Say($"{rows.Count(r => r.Ready)} of {rows.Count} items can take {theme.Name}.");
        }
        catch (Exception e)
        {
            if (mine != _check) return;
            Log.Write(e);
            if (!keepStatus) Status.Say($"Couldn't check this PC: {e.Message}", "Bad");
        }
        RefreshButton.IsEnabled = Applying == null;
    }

    private void ShowRows(IReadOnlyList<PartRow> rows)
    {
        // What the user unticked stays unticked; a part that has become ready starts ticked.
        var before = _ticks.Where(t => t.Value.IsEnabled).ToDictionary(t => t.Key, t => t.Value.IsChecked == true);
        _ticks.Clear();
        Rows.Children.Clear();
        _rows = rows;
        _labels = rows.ToDictionary(r => r.Part, r => r.Label);
        foreach (var row in rows)
        {
            var tick = new CheckBox { Content = row.Label, IsEnabled = row.Ready, IsChecked = row.Ready && before.GetValueOrDefault(row.Part, true) };
            _ticks[row.Part] = tick;
            var (state, colour) = row.Ready ? ("Installed", "Good") : row.Installed ? ("Not ready", "Warn") : ("Not installed", "Muted");
            var stands = Ui.Text(state, "head", colour);
            var line = new Grid { ColumnDefinitions = new ColumnDefinitions("230,100,*"), MinHeight = 26 };
            line.Children.Add(tick);
            Grid.SetColumn(stands, 1);
            stands.VerticalAlignment = VerticalAlignment.Center;
            line.Children.Add(stands);
            var note = Note(row);
            Grid.SetColumn(note, 2);
            note.VerticalAlignment = VerticalAlignment.Center;
            line.Children.Add(note);
            AutomationProperties.SetHelpText(tick, $"{state}. {row.Note}");
            Rows.Children.Add(line);
        }
        ShareHeight();
    }

    private Control Note(PartRow row)
    {
        // Windows Terminal, where PowerShell's execution policy would leave the coloured prompt line out: a link to the
        // explanation, before anything is applied.
        if (row is { Part: "Terminal", Ready: true, PromptBlocked.Length: > 0 })
        {
            var words = Ui.Text(PromptHelp.RowNote + (row.Note.Length > 0 ? $" ({row.Note})" : ""), "hint", "Warn");
            words.TextDecorations = Avalonia.Media.TextDecorations.Underline;
            var link = new Button { Classes = { "link" }, Content = words };
            link.Click += (_, _) => new PromptHelpWindow(row.PromptBlocked).ShowDialog(this).Watch();
            return link;
        }
        var note = row.Note;
        if (row.Ready && _files.Missing(Selected, row.Part) is { Count: > 0 } todo)
        {
            var size = $"downloads {Megabytes(todo.Sum(f => f.Size))} MB";
            note = note.Length > 0 ? $"{note}; {size}" : "D" + size[1..];
        }
        return Ui.Text(note, "hint", row is { Installed: true, Ready: false } ? "Warn" : null);
    }

    /// <summary>The list is as tall as its rows up to the room the window has, less what the log needs. Beyond that it scrolls.</summary>
    private void ShareHeight() => Middle.MaxHeight = Math.Max(300, Bounds.Height - 436);

    private static string Megabytes(double bytes) => (bytes / 1e6).ToString("0");

    // -------------------------------------------------- Apply
    private void Apply_Click(object? sender, RoutedEventArgs e) => Apply().Watch();

    private Task Apply() => Apply(new ApplyJob(Selected, _ticks.Where(t => t.Value.IsChecked == true).Select(t => t.Key).ToList(), null));

    private void Print(string text)
    {
        _log.Append(text).Append('\n');
        bool wasAtEnd = LogBox.CaretIndex >= (LogBox.Text?.Length ?? 0);
        LogBox.Text = _log.ToString();
        if (wasAtEnd) LogBox.CaretIndex = LogBox.Text.Length;                  // follows the output, unless the user is reading back
    }

    /// <summary>
    /// The Apply button; the notification area and the schedule come here too, with what to apply. Returns when it has all
    /// ended: true when it worked, false when it didn't or could not start.
    /// </summary>
    public async Task<bool> Apply(ApplyJob job)
    {
        if (job.Parts.Count == 0 || Applying != null) return false;
        TakeDelay();
        Applying = job;
        _check++;                                                              // a check still running is out of date now
        _missed.Clear();
        ApplyButton.IsEnabled = RefreshButton.IsEnabled = false;
        _log.Clear();
        LogBox.Text = "";
        LogBox.CaretIndex = 0;
        var name = job.Theme.Name;
        Status.Say($"Applying {name}… (Explorer may restart)", "Good");
        bool ok = false;
        try
        {
            bool close = false;
            // Quietly, an open app is left alone and its part skipped.
            if (job.Quiet == null && await Task.Run(() => _pc.OpenPrograms(job.Parts)) is { Count: > 0 } open)
                close = await _dialogs.Ask(this, "Close apps?",
                    $"{string.Join(", ", open)} {(open.Count == 1 ? "is" : "are")} open and must close while the theme is put in place. Each restarts by itself " +
                    "afterwards.\n\nIf a game or download is running in Steam, choose No.\n\nClose them now?");
            var parts = await Download(job);
            if (parts.Count > 0)
            {
                Status.Say($"Applying {name}… (Explorer may restart)", "Good");
                int code = await _pc.Apply(job.Theme.Slug, parts, _settings.MainScreenOnly, DelayToApply, close, Print);
                ok = code == 0 && _missed.Count == 0;
            }
        }
        catch (Exception e)
        {
            Log.Write(e);
            Print(e.Message);
        }
        Applying = null;
        ApplyButton.IsEnabled = true;
        Status.Say(ok ? "Done. See the log for any clicks left to do." : "Finished with problems. See the log.", ok ? "Good" : "Bad");
        Refresh(keepStatus: true).Watch();
        var result = RunResult.Read(LogText);
        ApplyDone(job, ok, result);
        if (job.Quiet == null && IsVisible) new ResultWindow(name, ok, result, [.. _missed], _labels).ShowDialog(this).Watch();
        return ok;
    }

    /// <summary>Fetches the theme files these parts still need. Returns the parts that can go ahead.</summary>
    private async Task<IReadOnlyList<string>> Download(ApplyJob job)
    {
        var parts = job.Parts.ToList();
        var todo = _files.Missing(job.Theme, job.Parts);
        foreach (var ((file, users), n) in todo.Select((t, i) => (t, i + 1)))
        {
            var label = $"{job.Theme.Name} {file.What}" + (todo.Count > 1 ? $" ({n} of {todo.Count})" : "");
            Print($"Downloading {label}, {Megabytes(file.Size)} MB…");
            try
            {
                await _engine.Ask("download", new { slug = job.Theme.Slug, item = file.Item }, (_, p) =>
                    Status.Say($"Downloading {label}… {Megabytes(p["done"]!.GetValue<double>())} of {Megabytes(p["total"]!.GetValue<double>())} MB", "Good"));
                Print("  downloaded and checked.");
            }
            catch (Exception e) when (e is EngineException or OperationCanceledException)
            {
                Log.Write($"download failed: {label}: {e.Message}");
                Print($"  couldn't download it ({e.Message}). Check the internet connection and Apply again.");
                _missed.Add($"{file.What} ({(users.Any(Essential.Contains) ? "not applied" : "the rest of the item was applied")})");
                parts.RemoveAll(p => users.Contains(p) && Essential.Contains(p));
            }
        }
        if (todo.Count > 0) Print("");
        return parts;
    }

    // -------------------------------------------------- closing
    protected override void OnClosing(WindowClosingEventArgs e)
    {
        base.OnClosing(e);
        if (e.Cancel || _quitting || e.CloseReason is WindowCloseReason.ApplicationShutdown or WindowCloseReason.OSShutdown) return;
        e.Cancel = true;
        TakeDelay();
        if (_settings.KeepInTray && EnsureTray()) HideInTray();
        else Leave();
    }
}
