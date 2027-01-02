using Avalonia.Interactivity;
using Avalonia.Threading;
using Mania.Common.Updates;

namespace ThemeMania;

/// <summary>
/// Theme Mania's own updates while it runs: the settings for when it looks, and the offer to install an update the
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
            if (value != null) value.Ready += version => Dispatcher.UIThread.Post(() => OfferUpdate(version));
        }
    }

    private void OfferUpdate(string version)
    {
        UpdateReady.Content = UpdateWords.Offer(version);
        UpdateReady.IsVisible = true;
        _tray?.Notify("Theme Mania", $"Version {version} is ready. Right-click this icon to install it, or leave it to go in the next time Theme Mania starts.");
    }

    private void UpdateReady_Click(object? sender, RoutedEventArgs e) => InstallUpdate().Watch();

    /// <summary>
    /// The user wants the downloaded update: Theme Mania closes, is updated and opens again. Not while a theme is being applied
    /// or the theme creator may be building, which would be cut short: it then goes in as soon as that is done.
    /// </summary>
    public async Task InstallUpdate()
    {
        if (_updates?.ReadyVersion is not { } version) return;
        UpdateReady.IsVisible = false;
        try
        {
            await _updates.InstallAsync(() => Applying == null && _pending == null && !HasOpenWindow,
                () => Announce(UpdateWords.Waiting(version, HasOpenWindow ? "you close the window that is open in Theme Mania" : "the theme has been applied")),
                () =>
                {
                    Leave();
                    return true;
                });
        }
        catch (Exception e) { Log.Write(e); }                // it is tried again the next time Theme Mania starts
    }
}
