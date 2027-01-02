using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Threading;
using Mania.Common.Updates;

namespace ThemeMania;

/// <summary>
/// Settings > Administration: staying in the notification area, starting with Windows, and when Theme Mania looks for a newer
/// version of itself. The update part has the words and the layout of Retro Mania's.
/// </summary>
public partial class AdministrationPage : UserControl
{
    private const string Program = "Theme Mania";

    private readonly Pc _pc;
    private readonly ProgramUpdates? _updates;
    private UpdateChoices? _choices;
    private bool _autostarts;

    /// <param name="updates">Null where the program can't be updated: the part is then greyed out.</param>
    public AdministrationPage(bool keep, Pc pc, ProgramUpdates? updates)
    {
        (_pc, _updates, _autostarts) = (pc, updates, pc.StartsWithWindows);
        InitializeComponent();
        KeepCheck.IsChecked = keep;
        AutostartCheck.IsChecked = _autostarts;

        _choices = updates?.Settings.Choices;
        StartupCheck.Content = UpdateWords.OnStartup(Program);
        StartupCheck.IsChecked = _choices?.OnStartup == true;
        ScheduleLabel.Text = UpdateWords.WhileRunning;
        AutomationProperties.SetName(ScheduleBox, UpdateWords.WhileRunning);
        ScheduleBox.ItemsSource = UpdateWords.Schedules;
        ScheduleBox.SelectedItem = UpdateWords.For(_choices?.Schedule ?? UpdateSchedule.Never);
        About.Text = UpdateWords.About(Program);
        Status.Say(updates == null ? "" : UpdateWords.LastChecked(updates.Settings.LastChecked));
        UpdatesCard.IsEnabled = updates != null;
    }

    // -------------------------------------------------- the notification area and Windows starting
    public event Action<bool>? KeepChanged;

    public bool KeepInTray => KeepCheck.IsChecked == true;

    private void Keep_Changed(object? sender, RoutedEventArgs e) => KeepChanged?.Invoke(KeepInTray);

    private void Autostart_Click(object? sender, RoutedEventArgs e)
    {
        if (AutostartCheck.IsChecked == true) KeepCheck.IsChecked = true;              // started in the notification area, it should stay there
    }

    /// <summary>Makes or removes the Startup shortcut if that has changed. Gives the reason when it fails.</summary>
    public async Task<string?> SaveAutostart()
    {
        bool on = AutostartCheck.IsChecked == true;
        if (on == _autostarts) return null;
        try { await _pc.StartWithWindows(on); }
        catch (Exception problem)
        {
            AutostartCheck.IsChecked = _autostarts = _pc.StartsWithWindows;
            return $"The Startup shortcut could not be {(on ? "made" : "removed")}:\n\n{problem.Message}";
        }
        _autostarts = on;
        return null;
    }

    // -------------------------------------------------- updates
    /// <summary>An update the user chose is downloaded: keep the settings, close, and have it installed. Raised also when this window is closed.</summary>
    public event Action? Install;

    public bool SaveUpdates()
    {
        var choices = new UpdateChoices(StartupCheck.IsChecked == true, ((ScheduleChoice)ScheduleBox.SelectedItem!).Schedule);
        if (_updates == null || choices == _choices) return true;
        if (!_updates.Settings.Save(choices)) return false;
        _choices = choices;
        return true;
    }

    private async void Check_Click(object? sender, RoutedEventArgs e)
    {
        CheckButton.IsEnabled = InstallButton.IsVisible = false;
        Status.Say("Checking…");
        var answer = await _updates!.CheckNowAsync();
        Status.Say(UpdateWords.Answer(Program, answer, _updates.AvailableVersion), answer == UpdateAnswer.Failed ? "Warn" : "Muted");
        InstallButton.Content = UpdateWords.Install(answer);
        InstallButton.IsVisible = answer is UpdateAnswer.Available or UpdateAnswer.Ready;
        CheckButton.IsEnabled = true;
    }

    /// <summary>Downloads what "Check now" found.</summary>
    private async void Install_Click(object? sender, RoutedEventArgs e)
    {
        CheckButton.IsEnabled = InstallButton.IsEnabled = false;
        var answer = await _updates!.GetAsync(percent => Dispatcher.UIThread.Post(() =>
        {
            if (!InstallButton.IsEnabled) Status.Say(UpdateWords.Downloading(_updates.AvailableVersion, percent));
        }));
        CheckButton.IsEnabled = InstallButton.IsEnabled = true;
        if (answer != UpdateAnswer.Ready) Status.Say(UpdateWords.NotDownloaded, "Warn");
        else
        {
            Status.Say(UpdateWords.Installing(Program, _updates.AvailableVersion));
            Install?.Invoke();
        }
    }
}
