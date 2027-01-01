using System.Globalization;
using Avalonia.Input;
using Avalonia.Interactivity;
using ThemeMania.Builder.Setup;

namespace ThemeMania;

/// <summary>
/// When the screensaver starts: a number of minutes, or never.
///
/// Once the Theme Mania screensaver is on the PC, Windows holds the setting: what is shown is what Windows has (it can be
/// changed there too), and a change here is made at once. Before that, the choice is kept in the app's settings and goes to
/// Windows with the Screensaver item, so that another screensaver's time is not touched.
/// </summary>
public partial class MainWindow
{
    private const int UsualDelay = 10;

    private ScreensaverDelay _delay = new(false, null, false, false);
    private int _shownDelay;                     // minutes, 0 for never: what the boxes say when the user has changed nothing

    /// <summary>What an Apply passes on: nothing when Windows already has the choice.</summary>
    private int? DelayToApply => _pc.ScreensaverDelay.Ours ? null : _settings.ScreensaverDelay;

    private void ShowDelay()
    {
        if (!DelayBox.IsFocused) ReadDelay();                                  // not under the user's hands
    }

    private void ReadDelay()
    {
        _delay = _pc.ScreensaverDelay;
        int? chosen = _delay.Ours || _delay.Fixed ? null : _settings.ScreensaverDelay;
        bool never = chosen is { } minutes ? minutes == 0 : (_delay.Ours || _delay.Fixed) && _delay.Never;
        int wait = chosen is > 0 and var c ? c : _delay.Minutes ?? UsualDelay;
        _shownDelay = never ? 0 : wait;
        DelayBox.Text = wait.ToString(CultureInfo.InvariantCulture);
        NeverCheck.IsChecked = never;
        NeverCheck.IsEnabled = !_delay.Fixed;
        DelayBox.IsEnabled = !never && !_delay.Fixed;
        DelayNote.Say(_delay.Fixed ? "A policy on this PC decides this."
            : !_delay.Ours && chosen != null ? "Used when you apply the Screensaver item." : "");
    }

    /// <summary>Takes what the boxes say, if it is something new. What is not a number of minutes is put back.</summary>
    private void TakeDelay()
    {
        if (_delay.Fixed) return;
        int minutes = 0;
        if (NeverCheck.IsChecked != true
            && (!int.TryParse(DelayBox.Text?.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out minutes) || minutes is < 1 or > DesktopParts.LongestDelay))
        {
            ReadDelay();
            DelayNote.Say($"Give a whole number of minutes, from 1 to {DesktopParts.LongestDelay}.", "Warn");
            return;
        }
        if (minutes == _shownDelay) return;
        try
        {
            _settings.ScreensaverDelay = minutes;
            if (_pc.ScreensaverDelay.Ours) _pc.SetScreensaverDelay(minutes);
            ReadDelay();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            Log.Write("Screensaver delay: " + e.Message);
            ReadDelay();
            DelayNote.Say("It couldn't be changed: " + e.Message, "Bad");
        }
    }

    private void Delay_LostFocus(object? sender, RoutedEventArgs e) => TakeDelay();

    private void Delay_KeyDown(object? sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter) return;
        e.Handled = true;
        TakeDelay();
    }

    private void Never_Click(object? sender, RoutedEventArgs e) => TakeDelay();
}
