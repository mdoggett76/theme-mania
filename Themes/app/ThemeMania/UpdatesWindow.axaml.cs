using Avalonia.Automation;
using Avalonia.Interactivity;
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
        CheckButton.IsEnabled = false;
        Status.Say("Checking…");
        var answer = await _updates.LookAsync();
        Status.Say(UpdateWords.Answer(Program, answer, _updates.ReadyVersion), answer == UpdateAnswer.Failed ? "Warn" : "Muted");
        CheckButton.IsEnabled = true;
    }

    private void Save_Click(object? sender, RoutedEventArgs e)
    {
        if (_updates.Settings.Save(new(StartupCheck.IsChecked == true, ((ScheduleChoice)ScheduleBox.SelectedItem!).Schedule))) Close();
        else Status.Say(UpdateWords.NotSaved, "Warn");
    }

    private void Cancel_Click(object? sender, RoutedEventArgs e) => Close();
}
