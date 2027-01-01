using Avalonia.Interactivity;
using Avalonia.Threading;
using Mania.Common.Updates;

namespace ThemeMania;

/// <summary>
/// Theme Mania's own updates while it runs: the settings for when it looks, and the offer to restart into an update the
/// schedule has downloaded. As it starts, the splash screen looks (SplashWindow).
/// </summary>
public partial class MainWindow
{
    private ProgramUpdates? _updates;

    /// <summary>Set before the window is started up.</summary>
    public ProgramUpdates? Updates
    {
        get => _updates;
        set
        {
            _updates = value;
            UpdatesButton.IsEnabled = value != null;
            if (value != null) value.Ready += version => Dispatcher.UIThread.Post(() => OfferUpdate(version));
        }
    }

    private async void Updates_Click(object? sender, RoutedEventArgs e)
    {
        if (_updates != null && await new UpdatesWindow(_updates).ShowDialog<bool?>(this) == true) RestartToUpdate();
    }

    private void OfferUpdate(string version)
    {
        UpdateReady.Content = $"Version {version} is ready: restart now";
        UpdateReady.IsVisible = true;
        _tray?.Notify("Theme Mania", $"Version {version} is ready. Right-click this icon to restart into it, or leave it to go in the next time Theme Mania starts.");
    }

    private void UpdateReady_Click(object? sender, RoutedEventArgs e) => RestartToUpdate();

    /// <summary>Not while a theme is being applied or the theme creator may be building: that would be cut short.</summary>
    private void RestartToUpdate()
    {
        if (_updates?.ReadyVersion == null) return;
        if (Applying != null || _pending != null || HasOpenWindow)
        {
            Announce(HasOpenWindow ? "Close the window that is open in Theme Mania first, then restart into the update."
                : "A theme is being applied at the moment. Restart into the update when it has finished.", warning: true);
            return;
        }
        try { _updates.ApplyAfterExit(); }
        catch (Exception e)
        {
            Log.Write(e);
            Announce("The update could not be started. It is tried again the next time Theme Mania starts.", warning: true);
            return;
        }
        Leave();
    }
}
