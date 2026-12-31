using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Immutable;
using Avalonia.Styling;

namespace ThemeMania;

/// <summary>
/// The app wears the theme that is selected in its list, from the "ui" colours of that theme's theme.json. The colours are
/// resources with the names System Mania and Retro Mania use, so the programs share their control styles.
/// </summary>
public static class Look
{
    public static Color Colour(JsonNode rgb) => Color.FromRgb(Part(rgb[0]), Part(rgb[1]), Part(rgb[2]));

    private static byte Part(JsonNode? n) => (byte)Math.Clamp(Math.Round(n!.GetValue<double>()), 0, 255);

    public static Color Mix(Color a, Color b, double t)
    {
        byte At(byte x, byte y) => (byte)Math.Round(x + (y - x) * t);
        return Color.FromRgb(At(a.R, b.R), At(a.G, b.G), At(a.B, b.B));
    }

    private static Color _caption = Color.Parse("#0F1C26"), _captionInk = Color.Parse("#EEF6FB");

    /// <summary>Until a theme is known: the colours of the start-up screen.</summary>
    public static void WearPlain(Application app) => Wear(app, new JsonObject(), null, null);

    public static void Wear(Application app, ThemeInfo theme) => Wear(app, theme.Ui, theme.AccentEnd, theme.Highlight);

    private static void Wear(Application app, JsonObject ui, Color? accentEnd, Color? highlight)
    {
        Color Get(string name, string otherwise) => ui[name] is JsonArray c ? Colour(c) : Color.Parse(otherwise);
        Color bg = Get("bg", "#0F1C26"), panel = Get("panel", "#152633"), raised = Get("raised", "#1D3341"), line = Get("line", "#29424F");
        Color accent = Get("accent", "#3FB6E0"), high = Get("accentHi", "#8FDCF5"), ink = Get("text", "#EEF6FB"), dim = Get("dim", "#8FA9BA");
        Color warn = Get("warn", "#FBBF24"), alert = Get("alert", "#F87171");
        (_caption, _captionInk) = (bg, ink);

        app.RequestedThemeVariant = ThemeVariant.Dark;
        void Set(string key, Color colour) => app.Resources[key] = new ImmutableSolidColorBrush(colour);
        Set("WindowBg", bg);
        Set("Surface", panel);
        Set("SurfaceAlt", Mix(panel, raised, 0.4));
        Set("Ink", ink);
        Set("Muted", dim);
        Set("Line", Mix(panel, line, 0.55));
        Set("ControlBorder", line);
        Set("HoverBg", raised);
        Set("SelectedRow", Mix(panel, highlight ?? accent, 0.6));
        Set("Accent", accent);
        Set("AccentHover", high);
        Set("OnAccent", bg);
        Set("Link", high);
        Set("Good", high);
        Set("Warn", warn);
        Set("Bad", alert);
        Set("Track", Mix(panel, line, 0.55));
        Set("ScrollThumb", line);
        Set("ScrollThumbHover", Mix(line, ink, 0.25));
        Set("SelectionBg", highlight ?? Mix(accent, bg, 0.5));
        app.Resources["Signature"] = new LinearGradientBrush
        {
            StartPoint = new RelativePoint(0, 0, RelativeUnit.Relative), EndPoint = new RelativePoint(1, 0, RelativeUnit.Relative),
            GradientStops = { new GradientStop(high, 0), new GradientStop(accent, 0.5), new GradientStop(accentEnd ?? accent, 1) },
        }.ToImmutable();
    }

    /// <summary>Windows 11 can colour the title bar; before that it can only be dark.</summary>
    public static void TitleBar(Window window)
    {
        if (!OperatingSystem.IsWindows() || window.TryGetPlatformHandle()?.Handle is not { } handle || handle == IntPtr.Zero) return;
        static int Ref(Color c) => c.R | c.G << 8 | c.B << 16;
        int dark = 1, caption = Ref(_caption), ink = Ref(_captionInk);
        DwmSetWindowAttribute(handle, 20, ref dark, sizeof(int));
        DwmSetWindowAttribute(handle, 35, ref caption, sizeof(int));
        DwmSetWindowAttribute(handle, 36, ref ink, sizeof(int));
    }

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
}
