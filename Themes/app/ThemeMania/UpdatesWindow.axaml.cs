using Avalonia.Automation;
using Avalonia.Interactivity;
using Avalonia.Threading;
using Mania.Common.Updates;

namespace ThemeMania;

/// <summary>Updates…: when Theme Mania looks for a newer version of itself.</summary>
public partial class UpdatesWindow : ManiaWindow
{
    private const string Program = "Theme Mania";

    private readonly ProgramUpdates _updates;

    public UpdatesWindow(ProgramUpdates updates)
    {
        _updates = updates;
        InitializeComponent();
        var choices = updates.Settings.Choices;
        StartupCheck.Content = UpdateWords.OnStartup(Program);
        StartupCheck.IsChecked = choices.OnStartup;
        ScheduleLabel.Text = UpdateWords.WhileRunning;
        AutomationProperties.SetName(ScheduleBox, UpdateWords.WhileRunning);
        ScheduleBox.ItemsSource = UpdateWords.Schedules;
        ScheduleBox.SelectedItem = UpdateWords.For(choices.Schedule);
        About.Text = UpdateWords.About(Program);
        Status.Say(UpdateWords.LastChecked(updates.Settings.LastChecked));
    }

    private async void Check_Click(object? sender, RoutedEventArgs e)
    {
        CheckButton.IsEnabled = InstallButton.IsVisible = false;
        Status.Say("Checking…");
        var answer = await _updates.CheckNowAsync();
        Status.Say(UpdateWords.Answer(Program, answer, _updates.AvailableVersion), answer == UpdateAnswer.Failed ? "Warn" : "Muted");
        InstallButton.Content = UpdateWords.Install(answer);
        InstallButton.IsVisible = answer is UpdateAnswer.Available or UpdateAnswer.Ready;
        CheckButton.IsEnabled = true;
    }

    /// <summary>Downloads what "Check now" found, then closes with true: the main window restarts into it.</summary>
    private async void Install_Click(object? sender, RoutedEventArgs e)
    {
        CheckButton.IsEnabled = InstallButton.IsEnabled = false;
        var answer = await _updates.GetAsync(percent => Dispatcher.UIThread.Post(() =>
        {
            if (!InstallButton.IsEnabled) Status.Say(UpdateWords.Downloading(_updates.AvailableVersion, percent));
        }));
        CheckButton.IsEnabled = InstallButton.IsEnabled = true;
        if (answer != UpdateAnswer.Ready) Status.Say(UpdateWords.NotDownloaded, "Warn");
        else if (IsVisible && Save()) Close(true);           // closed meanwhile: the main window offers the restart
    }

    private void Save_Click(object? sender, RoutedEventArgs e)
    {
        if (Save()) Close();
    }

    private bool Save()
    {
        if (_updates.Settings.Save(new(StartupCheck.IsChecked == true, ((ScheduleChoice)ScheduleBox.SelectedItem!).Schedule))) return true;
        Status.Say(UpdateWords.NotSaved, "Warn");
        return false;
    }

    private void Cancel_Click(object? sender, RoutedEventArgs e) => Close();
}
