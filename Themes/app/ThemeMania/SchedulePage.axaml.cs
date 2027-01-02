using System.Globalization;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Layout;

namespace ThemeMania;

/// <summary>A choice in a list: what it stands for, and its words.</summary>
public sealed record Choice(string Key, string Words)
{
    public override string ToString() => Words;
}

/// <summary>
/// Settings > Schedule: change the theme by itself, at set times, with the sun, or a different one each day. The rules (which
/// theme when, sunrise and sunset) are in Schedule.cs; this is only the page.
/// </summary>
public partial class SchedulePage : UserControl
{
    private const int MaxRows = 8;
    private const string Elsewhere = "Somewhere else (type it below)";

    private sealed record TimeRow(Control Line, TextBox Time, ComboBox Theme);

    private readonly IReadOnlyList<(string Slug, string Name)> _themes;
    private readonly Schedule _saved;
    private readonly Func<DateTime> _now;
    private readonly Dictionary<string, string> _names;
    private readonly List<TimeRow> _rows = [];
    private readonly List<(string Slug, CheckBox Tick)> _daily = [];
    private readonly bool _ready;
    private bool _setting;
    private string _kept = "";                   // the page as it was last kept

    public SchedulePage(IReadOnlyList<(string Slug, string Name)> themes, Schedule saved, bool inTray, Func<DateTime>? now = null)
    {
        (_themes, _saved, _now) = (themes, saved, now ?? (() => DateTime.Now));
        _names = themes.ToDictionary(t => t.Slug, t => t.Name);
        foreach (var slug in saved.Times.Select(t => t.Theme).Concat([saved.DayTheme, saved.NightTheme]).Where(s => s.Length > 0))
            _names.TryAdd(slug, slug + " (not installed)");
        InitializeComponent();
        (InTray, Mode) = (inTray, saved.Mode);
        foreach (var (mode, words) in Schedule.ModeLabels)
        {
            var button = new RadioButton { Content = words, GroupName = "mode", IsChecked = mode == saved.Mode };
            button.IsCheckedChanged += (_, _) => 
            {
                if (button.IsChecked != true) return;
                Mode = mode;
                ShowPage();
            };
            Modes.Children.Add(button);
        }
        PauseCheck.IsChecked = saved.Paused;

        foreach (var t in saved.Times) AddRow(t.Time.ToString("HH:mm", CultureInfo.InvariantCulture), t.Theme);
        if (saved.Times.Count == 0 && themes.Count > 0)
        {
            AddRow("08:00", themes[0].Slug);
            AddRow("19:00", themes[Math.Min(1, themes.Count - 1)].Slug);
        }

        Fill(DayBox, saved.DayTheme);
        Fill(NightBox, saved.NightTheme);
        PlaceBox.ItemsSource = Schedule.Cities.Select(c => c.Name).Append(Elsewhere).ToList();
        bool known = saved is { Latitude: not null, Longitude: not null };
        PlaceBox.SelectedItem = !known ? Schedule.Cities[0].Name : Schedule.Cities.Any(c => c.Name == saved.Place) ? saved.Place : Elsewhere;
        if (known) (LatitudeBox.Text, LongitudeBox.Text) = (Words(saved.Latitude!.Value), Words(saved.Longitude!.Value));

        foreach (var (slug, name) in themes)
        {
            var tick = new CheckBox { Content = name, IsChecked = saved.DailyThemes.Contains(slug) };
            tick.Click += (_, _) => Say();
            _daily.Add((slug, tick));
            DailyGrid.Children.Add(tick);
        }
        _ready = true;
        ShowPage();
        _kept = Written;
    }

    /// <summary>Whether Theme Mania is kept in the notification area: if not, the page says what that means.</summary>
    public bool InTray { set => NotInTray.IsVisible = !value; }

    private static string Words(double number) => number.ToString("0.######", CultureInfo.InvariantCulture);

    private void Fill(ComboBox box, string theme)
    {
        var choices = _themes.Select(t => new Choice(t.Slug, t.Name)).ToList();
        if (theme.Length > 0 && choices.All(c => c.Key != theme)) choices.Add(new Choice(theme, _names[theme]));
        box.ItemsSource = choices;
        box.SelectedItem = choices.FirstOrDefault(c => c.Key == theme);
    }

    private static string Chosen(ComboBox box) => (box.SelectedItem as Choice)?.Key ?? "";

    // -------------------------------------------------- the rows of "at set times"
    private void Add_Click(object? sender, RoutedEventArgs e) => AddRow("", "").Time.Focus();

    private TimeRow AddRow(string time, string theme)
    {
        var entry = new TextBox { Text = time, Width = 76 };
        AutomationProperties.SetName(entry, "Time");
        var box = new ComboBox { Width = 280 };
        AutomationProperties.SetName(box, "Theme from this time");
        Fill(box, theme);
        var remove = new Button { Classes = { "small" }, Content = "Remove", VerticalAlignment = VerticalAlignment.Center };
        var row = new TimeRow(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 10, Children = { entry, box, remove } }, entry, box);
        entry.TextChanged += (_, _) => Say();
        box.SelectionChanged += (_, _) => Say();
        remove.Click += (_, _) =>
        {
            _rows.Remove(row);
            TimeRows.Children.Remove(row.Line);
            RowsChanged();
        };
        _rows.Add(row);
        TimeRows.Children.Add(row.Line);
        RowsChanged();
        return row;
    }

    private void RowsChanged()
    {
        AddButton.IsEnabled = _rows.Count < MaxRows;
        Say();
    }

    // -------------------------------------------------- reading the page
    private ScheduleMode Mode { get; set; }

    /// <summary>The schedule as the page has it now, without the rows that make no sense.</summary>
    public Schedule Collect()
    {
        var ticked = _daily.Where(d => d.Tick.IsChecked == true).Select(d => d.Slug).ToList();
        return new Schedule
        {
            Mode = Mode, Paused = PauseCheck.IsChecked == true,
            Times = _rows.Select(r => (Time: Schedule.ParseTime(r.Time.Text), Theme: Chosen(r.Theme))).Where(r => r.Time != null && r.Theme.Length > 0)
                .Select(r => new TimedTheme(r.Time!.Value, r.Theme)).OrderBy(r => r.Time).ToList(),
            DayTheme = Chosen(DayBox), NightTheme = Chosen(NightBox),
            Latitude = Schedule.ParseNumber(LatitudeBox.Text, 90), Longitude = Schedule.ParseNumber(LongitudeBox.Text, 180),
            Place = PlaceBox.SelectedItem is string place && place != Elsewhere ? place : "",
            DailyThemes = ticked,
            DailyStart = _saved.DailyStart is { } start && ticked.SequenceEqual(_saved.DailyThemes) ? start : DateOnly.FromDateTime(_now()),
        };
    }

    // -------------------------------------------------- what happens as things change
    private void ShowPage()
    {
        if (!_ready) return;
        var mode = Mode;
        OffPage.IsVisible = mode == ScheduleMode.Off;
        TimesPage.IsVisible = mode == ScheduleMode.Times;
        SunPage.IsVisible = mode == ScheduleMode.Sun;
        DailyPage.IsVisible = mode == ScheduleMode.Daily;
        PauseCheck.IsEnabled = mode != ScheduleMode.Off;
        Say();
    }

    private void Changed(object? sender, SelectionChangedEventArgs e) => Say();

    private void Pause_Click(object? sender, RoutedEventArgs e) => Say();

    private void Place_SelectionChanged(object? sender, SelectionChangedEventArgs e)
    {
        if (!_setting && Schedule.Cities.FirstOrDefault(c => c.Name == PlaceBox.SelectedItem as string) is { Name: not null } city)
        {
            _setting = true;
            (LatitudeBox.Text, LongitudeBox.Text) = (Words(city.Latitude), Words(city.Longitude));
            _setting = false;
        }
        Say();
    }

    private void Numbers_TextChanged(object? sender, TextChangedEventArgs e)
    {
        double? lat = Schedule.ParseNumber(LatitudeBox.Text, 90), lon = Schedule.ParseNumber(LongitudeBox.Text, 180);
        if (_setting || !_ready) return;
        _setting = true;
        PlaceBox.SelectedItem = Schedule.Cities.FirstOrDefault(c => c.Latitude == lat && c.Longitude == lon).Name ?? Elsewhere;
        _setting = false;
        Say();
    }

    private void Say()
    {
        if (!_ready) return;
        var schedule = Collect();
        var now = _now();
        Summary.Text = schedule.Describe(now, _names, _themes.Select(t => t.Slug));
        if (schedule.Latitude is not { } lat || schedule.Longitude is not { } lon)
        {
            SunToday.Say("Type a latitude between -90 and 90 and a longitude between -180 and 180.", "Warn");
            return;
        }
        var (rise, set, polar) = Schedule.SunTimes(DateOnly.FromDateTime(now), lat, lon);
        SunToday.Say(polar == "day" ? "The sun does not set there today." : polar == "night" ? "The sun does not rise there today."
            : $"Today there: sunrise {Schedule.PcTime(rise!.Value).ToString("HH:mm", CultureInfo.InvariantCulture)}, " +
              $"sunset {Schedule.PcTime(set!.Value).ToString("HH:mm", CultureInfo.InvariantCulture)} (by this PC's clock).", "Good");
    }

    // -------------------------------------------------- saving
    private string Written => Collect().Write().ToJsonString();

    public bool IsChanged => Written != _kept;

    public void Kept() => _kept = Written;

    /// <summary>Why this page can't be saved; empty when it can.</summary>
    public string Problem
    {
        get
        {
            var bad = _rows.Select(r => r.Time.Text?.Trim() ?? "").FirstOrDefault(t => t.Length > 0 && Schedule.ParseTime(t) == null);
            if (Mode == ScheduleMode.Times && bad != null) return $"“{bad}” is not a time. Use 24-hour times such as 08:00 or 19:30.";
            return IsChanged ? Collect().Problem : "";
        }
    }
}
