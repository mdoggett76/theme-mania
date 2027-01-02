using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Input;
using Avalonia.Interactivity;
using Mania.Common.Suite;

namespace ThemeMania;

/// <summary>
/// Settings: every setting of Theme Mania, in sections down the left as in Retro Mania. Save keeps what was changed and Cancel
/// (or Escape) leaves it all as it was; only the AI Skills page keeps each addition as it is saved there.
///
/// The theme creator opens it with the two AI sections alone. Closes with true when an update is to be restarted into.
/// </summary>
public partial class SettingsWindow : ManiaWindow
{
    private readonly Dialogs _dialogs;
    private readonly MainWindow? _main;
    private bool _saving;

    public AiEnginePage Ai { get; }
    public SchedulePage? Schedule { get; }
    public MiscPage? Misc { get; }
    public AdministrationPage? Administration { get; }

    /// <param name="main">The main window, whose settings they are; null for the AI sections alone.</param>
    public SettingsWindow(IEngine engine, Pc pc, Dialogs dialogs, MainWindow? main = null, SharedFolder? folder = null)
    {
        (_dialogs, _main) = (dialogs, main);
        InitializeComponent();
        Ai = new AiEnginePage(engine, pc);
        Add("AI Engine", Ai);
        Add("AI Skills", AiSkills.Page(engine, folder ?? SharedFolder.Default));
        if (main != null)
        {
            Schedule = new SchedulePage(main.ThemeNames, main.Settings.Schedule, main.Settings.KeepInTray, main.Now);
            Misc = new MiscPage(main, pc);
            Administration = new AdministrationPage(main.Settings.KeepInTray, pc, main.Updates);
            Administration.KeepChanged += keep => Schedule.InTray = keep;
            Administration.Install += () =>
            {
                // It goes in once this window has closed: now, or after the user has put right what can't be saved.
                main.InstallUpdate().Watch();
                if (IsVisible) SaveAndClose().Watch();
            };
            Add("Schedule", Schedule);
            Add("Misc", Misc);
            Add("Administration", Administration);
        }
        Opened += (_, _) => Ai.Fill().Watch();
    }

    private void Add(string name, Control page)
    {
        page.Margin = new Thickness(0, 12, 16, 0);
        Tabs.Items.Add(new TabItem { Header = name, Content = new ScrollViewer { HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, Content = page } });
    }

    private void Show(Control page) => Tabs.SelectedItem = Tabs.Items.OfType<TabItem>().First(t => t.Content is ScrollViewer s && s.Content == page);

    private void Heading_PointerPressed(object? sender, PointerPressedEventArgs e)
    {
        if (e.GetCurrentPoint(this).Properties.IsLeftButtonPressed) BeginMoveDrag(e);
    }

    private void Save_Click(object? sender, RoutedEventArgs e) => SaveAndClose().Watch();

    private void Cancel_Click(object? sender, RoutedEventArgs e) => Close();

    private async Task SaveAndClose()
    {
        if (_saving) return;
        _saving = true;
        SaveButton.IsEnabled = CancelButton.IsEnabled = Tabs.IsEnabled = false;
        bool saved = false;
        try { saved = await Save(); }
        finally
        {
            _saving = false;
            SaveButton.IsEnabled = CancelButton.IsEnabled = Tabs.IsEnabled = true;
        }
        if (!saved) return;
        Misc?.Keep();
        Close();
    }

    /// <summary>Saves what has changed. False, with its section shown and the reason given, when something can't be kept.</summary>
    private async Task<bool> Save()
    {
        Problem.Say("");
        bool Refuse(Control page, string words)
        {
            Show(page);
            Problem.Say(words, "Warn");
            return false;
        }
        // What was typed is looked at first, so that nothing is saved when something is wrong.
        if (Schedule?.Problem is { Length: > 0 } schedule) return Refuse(Schedule, schedule);
        if (Misc?.Problem is { Length: > 0 } delay) return Refuse(Misc, delay);

        if (await Ai.Save() is { } ai)
        {
            Show(Ai);
            await _dialogs.Tell(this, $"The AI settings could not be saved:\n\n{ai}", warning: true);
            return false;
        }
        if (_main == null) return true;
        if (Misc!.Save() is { } screensaver) return Refuse(Misc, "The screensaver's time couldn't be changed: " + screensaver);
        if (!Administration!.SaveUpdates()) return Refuse(Administration, Mania.Common.Updates.UpdateWords.NotSaved);
        if (Administration.KeepInTray != _main.Settings.KeepInTray) _main.KeepInTray(Administration.KeepInTray);
        if (await Administration.SaveAutostart() is { } startup)
        {
            Show(Administration);
            await _dialogs.Tell(this, startup, warning: true);
            return false;
        }
        if (Schedule!.IsChanged)
        {
            _main.SaveSchedule(Schedule.Collect());
            Schedule.Kept();
        }
        return true;
    }

    protected override void OnClosing(WindowClosingEventArgs e)
    {
        base.OnClosing(e);
        if (_saving) e.Cancel = true;                    // a moment later it closes by itself
        else if (!e.Cancel) Misc?.PutBack();
    }
}
