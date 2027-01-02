using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using ThemeMania.Builder.Setup;

namespace ThemeMania;

/// <summary>
/// Settings > Misc: the lights of devices, and when the screensaver starts (a number of minutes, or never).
///
/// Once the Theme Mania screensaver is on the PC, Windows holds the time: what is shown is what Windows has (it can be changed
/// there too), and Save changes it there. Before that, the choice is kept in the app's settings and goes to Windows with the
/// Screensaver item, so that another screensaver's time is not touched.
///
/// The lights change as the box is ticked, to be seen; PutBack undoes that.
/// </summary>
public partial class MiscPage : UserControl
{
    private const int UsualDelay = 10;

    private readonly MainWindow _main;
    private readonly Pc _pc;
    private readonly ScreensaverDelay _delay;
    private readonly int _shownDelay;            // minutes, 0 for never: what the boxes say when the user has changed nothing
    private bool _matched;                       // the lights as they are kept

    public MiscPage(MainWindow main, Pc pc)
    {
        (_main, _pc) = (main, pc);
        InitializeComponent();
        LightsCheck.IsChecked = _matched = main.Settings.MatchLighting;
        ShowLights();

        _delay = pc.ScreensaverDelay;
        int? chosen = _delay.Ours || _delay.Fixed ? null : main.Settings.ScreensaverDelay;
        bool never = chosen is { } minutes ? minutes == 0 : (_delay.Ours || _delay.Fixed) && _delay.Never;
        int wait = chosen is > 0 and var c ? c : _delay.Minutes ?? UsualDelay;
        _shownDelay = never ? 0 : wait;
        DelayBox.Text = wait.ToString(CultureInfo.InvariantCulture);
        NeverCheck.IsChecked = never;
        NeverCheck.IsEnabled = !_delay.Fixed;
        DelayBox.IsEnabled = !never && !_delay.Fixed;
        DelayNote.Say(_delay.Fixed ? "A policy on this PC decides this."
            : _delay.Ours ? "" : "The Theme Mania screensaver is not in use on this PC yet: your choice is used when you apply the Screensaver item.");
    }

    // -------------------------------------------------- the lights
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _main.LightsChanged += ShowLights;
        ShowLights();
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnDetachedFromVisualTree(e);
        _main.LightsChanged -= ShowLights;
    }

    private void ShowLights()
    {
        LightsCard.IsVisible = _main.LightsThere;
        LightsStatus.Say(_main.LightsSaid.Words, _main.LightsSaid.Colour);
    }

    private void Lights_Click(object? sender, RoutedEventArgs e) => _main.MatchLights(LightsCheck.IsChecked == true).Watch();

    /// <summary>The lights stay as they are now.</summary>
    public void Keep() => _matched = _main.Settings.MatchLighting;

    /// <summary>The lights go back to how they were kept last.</summary>
    public void PutBack()
    {
        if (_main.Settings.MatchLighting != _matched) _main.MatchLights(_matched).Watch();
    }

    // -------------------------------------------------- the screensaver
    private void Never_Click(object? sender, RoutedEventArgs e) => DelayBox.IsEnabled = NeverCheck.IsChecked != true;

    /// <summary>Zero for never; null when what was typed is not a number of minutes.</summary>
    private int? Minutes => NeverCheck.IsChecked == true ? 0
        : int.TryParse(DelayBox.Text?.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out int minutes) && minutes is >= 1 and <= DesktopParts.LongestDelay ? minutes : null;

    /// <summary>Why this page can't be saved; empty when it can.</summary>
    public string Problem => _delay.Fixed || Minutes != null ? ""
        : $"The screensaver's time must be a whole number of minutes, from 1 to {DesktopParts.LongestDelay}.";

    /// <summary>Saves the screensaver's time if it is something new. Gives the reason when that fails.</summary>
    public string? Save()
    {
        if (_delay.Fixed || Minutes is not { } minutes || minutes == _shownDelay) return null;
        try
        {
            if (_pc.ScreensaverDelay.Ours) _pc.SetScreensaverDelay(minutes);
            _main.Settings.ScreensaverDelay = minutes;
            return null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            Log.Write("Screensaver delay: " + e.Message);
            return e.Message;
        }
    }
}
