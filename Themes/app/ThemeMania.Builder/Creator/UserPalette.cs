using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Creator;

/// <summary>
/// The five seed colours made into every colour a theme needs, corrected so that the theme can always be read: surfaces are
/// kept dark (the engine makes dark themes only), text is brought to 4.5:1 and marks to 3:1 on what is behind them.
/// </summary>
public sealed class UserPalette
{
    /// <summary>How strong the gradient wash on the title bar and taskbar is (alpha 0 to 255), at the edge and far from it.</summary>
    private const int TintEdge = 34, TintFar = 10;

    /// <summary>How dark the window colour must be (luminance; Theme Mania's own themes: 0.004 to 0.010).</summary>
    private const double Darkest = 0.0035, Lightest = 0.0100;

    /// <summary>BG_0 to BG_4: luminance as multiples of the window colour's, as in Theme Mania's own themes.</summary>
    private static readonly double[] Steps = [0.5, 1.0, 1.75, 3.7, 6.6];

    private readonly JsonObject _values = [];
    private readonly Dictionary<string, Rgb> _colours = [];

    /// <summary>What had to be corrected, in plain English.</summary>
    public List<string> Notes { get; } = [];

    /// <summary>The five colours as they ended up after correction.</summary>
    public Seeds Seeds { get; }

    /// <summary>Every value by its palette name.</summary>
    public JsonObject Values => _values;

    /// <summary>The colours alone.</summary>
    public IReadOnlyDictionary<string, Rgb> Colours => _colours;

    private static JsonArray Json(Rgb c) => [c.R, c.G, c.B];
    private static Rgb Lighter(Rgb c, double t) => Rgb.Mix(c, Rgb.White, t);
    private static Rgb Darker(Rgb c, double t) => Rgb.Mix(c, Rgb.Black, t);

    /// <summary>Rounded by the number's exact value (0.925 is stored as a little more, and goes up). Only a true half, such as 0.125, goes to the even side.</summary>
    private static double TwoPlaces(double v) => v * 8 % 1 == 0 ? Math.Round(v, 2) : double.Parse(v.ToString("F2"));

    private void Set(params (string Name, Rgb Colour)[] colours)
    {
        foreach (var (name, colour) in colours) (_values[name], _colours[name]) = (Json(colour), colour);
    }

    private void Set(string name, JsonNode value) => _values[name] = value;

    public UserPalette(JsonObject? given)
    {
        var s = Seeds.Clean(given, Notes);

        // surfaces: dark, and five even steps
        var (h, strength, bright) = s.Surface.Parts();
        double light = s.Surface.Luminance;
        if (light > Lightest * 2.5)                                            // a small trim is not worth a remark
            Notes.Add("The surface colour was too light: Theme Mania makes dark themes only, so it was darkened and its hue kept.");
        else if (light < Darkest * 0.5)
            Notes.Add("The surface colour was almost black, so it was lifted a little to leave room for the darker and lighter surfaces around it.");
        if (strength > 0.85) Notes.Add("The surface colour was very strong, so it was made a little quieter.");
        light = Math.Clamp(light, Darkest, Lightest);
        double quiet = Math.Min(strength, 0.75);
        var tone = Tone.FromHsv(h, quiet, Math.Max(bright, 0.2));              // the hue to keep, bright enough to measure
        Rgb[] bg = [.. Steps.Select(k => tone.ToLuminance(light * k))];
        var line = Tone.FromHsv(h, quiet * 0.8, Math.Max(bright, 0.2)).ToLuminance(2.6 * (light + 0.05) - 0.05);      // 2.6:1 on the frame
        Set(("BG_0", bg[0]), ("BG_1", bg[1]), ("BG_2", bg[2]), ("BG_3", bg[3]), ("BG_4", bg[4]), ("LINE", line), ("LINE_DIM", Rgb.Mix(line, bg[1], 0.55)));
        Set("TINT_EDGE", TintEdge);
        Set("TINT_FAR", TintFar);

        // primary: must read as an accent and as title text on the surfaces
        var g = s.Primary.LiftTo(bg[2], 4.5);
        if (g != s.Primary) Notes.Add("The primary colour was too dark to stand out on the surfaces, so it was lightened.");
        (g, var gLow, var onG, bool lightened) = TextOn(g, 4.5, 0.26);
        if (lightened) Notes.Add("The primary colour was lightened slightly so that text on highlighted buttons is readable.");

        // secondary: the gradient's other end; may be deep, but not lost in the surfaces
        var end = s.Secondary;
        var ((endHue, endStrength, endBright), (gHue, gStrength, gBright)) = (end.Parts(), g.Parts());
        if (Tone.HueGap(endHue, gHue) < 12 && Math.Abs(endBright - gBright) < 0.15 && Math.Abs(endStrength - gStrength) < 0.2)
        {
            end = Seeds.SecondColour(g, strength > 0.1 ? h : null);
            Notes.Add("The secondary colour was almost the same as the primary, so a deeper neighbouring colour was used to give the gradient somewhere to go.");
        }
        var lifted = end.LiftTo(bg[1], 2.3);
        if (lifted != end) Notes.Add("The secondary colour was too dark to show on the surfaces, so it was lightened.");
        end = lifted;

        // alert: the close button; its glyph is a mark (3:1)
        var (r, rLow, onR, _) = TextOn(s.Alert.LiftTo(bg[2], 3), 3, 0.28);
        if (r != s.Alert) Notes.Add("The alert colour was lightened so that the close button shows clearly.");

        Set(("GREEN", g), ("GREEN_HI", Lighter(g, 0.42)), ("GREEN_LO", gLow), ("GRAD_END", end), ("GRAD_END_HI", Lighter(end, 0.3)), ("GRAD_END_LO", Darker(end, 0.32)),
            ("RED", r), ("RED_HI", Lighter(r, 0.3)), ("RED_LO", rLow), ("CAP_GREEN", Lighter(g, 0.25)), ("CAP_RED", Lighter(r, 0.2)),
            ("TEXT_ON_GREEN", onG), ("TEXT_ON_RED", onR));

        // The lightest backgrounds text can meet on the bars: the title bar and the taskbar with the gradient wash at its
        // strongest (and, for the taskbar, a white window showing through it), as the contrast check measures after a build.
        var wash = g.Luminance >= end.Luminance ? g : end;
        const double Tint = TintEdge / 255.0;
        var titleBar = Rgb.Mix(bg[2], wash, Tint);
        var taskbar = Rgb.Mix(Rgb.Mix(Rgb.White, bg[0], 238 / 255.0), wash, Tint);

        // text: light, and readable on every surface and on both bars at their lightest
        var text = s.Text;
        foreach (var back in new[] { bg[3], titleBar, taskbar }) text = text.LiftTo(back, 7);
        if (text != s.Text) Notes.Add("The text colour was not light enough to read easily on the surfaces, so it was lightened.");
        var ui = Rgb.Mix(text, bg[1], 0.09);
        Seeds = new(tone.ToLuminance(light), g, end, r, text);

        Rgb Dimmed(double amount, double need, params Rgb[] backs)             // mixed into the raised surface, as far as it stays readable
        {
            double m = amount;
            while (m > 0 && backs.Any(b => Rgb.Contrast(Rgb.Mix(text, bg[3], m), b) < need)) m -= 0.01;
            return Rgb.Mix(text, bg[3], Math.Max(0, m));
        }

        var text2 = Dimmed(0.38, 4.7, bg[1], bg[2], titleBar, taskbar);
        var inactive = Dimmed(0.55, 4.7, bg[2], titleBar);
        var title = Lighter(g, 0.25).LiftTo(titleBar, 4.7);

        // selection: a deep shade of the secondary (or of the primary when the secondary has no colour)
        var (baseHue, baseStrength, baseBright) = (end.Strength() >= 0.3 ? end : g.Strength() >= 0.3 ? g : Rgb.Mix(bg[4], g, 0.4)).Parts();
        var selection = Tone.FromHsv(baseHue, baseStrength >= 0.3 ? Math.Max(baseStrength, 0.6) : baseStrength, Math.Min(baseBright, 0.62));
        while (Rgb.Contrast(text, selection) < 4.6 && Math.Max(selection.R, Math.Max(selection.G, selection.B)) > 8) selection = Darker(selection, 0.04);
        while (Rgb.Contrast(selection, bg[2]) < 1.35 && Rgb.Contrast(text, Lighter(selection, 0.04)) >= 4.6) selection = Lighter(selection, 0.04);
        var accent = Tone.FromHsv(baseHue, baseStrength, Math.Min(baseBright, 0.76));        // the Windows accent colour and its seven shades
        var accentLow = Darker(accent, 0.32);

        Set(("TITLE_TEXT", title), ("TITLE_TEXT_INACTIVE", Rgb.Mix(ui, bg[2], 0.45).LiftTo(bg[2], 3.2)), ("UI_TEXT", ui), ("SKIN_SELECTION", selection),
            ("ACCENT", accent), ("WARN", new(255, 186, 60)), ("WARN_LO", new(200, 130, 20)));
        Set("CAPTION_STYLE", "plate");
        Set(("TEXT", text), ("TEXT_2", text2), ("TEXT_INACTIVE", inactive), ("TEXT_DISABLED", Rgb.Mix(text, bg[2], 0.72)), ("SKIN_DISABLED_TEXT", Rgb.Mix(text, bg[2], 0.58)),
            ("SCROLL_THUMB", Lighter(line, 0.08)), ("PROGRESS_SHEEN", Lighter(g, 0.8)), ("PREVIEW_BG", Darker(bg[0], 0.3)), ("CURSOR_FILL", bg[3]));
        Set("ACCENT_SHADES", new JsonArray(Json(Lighter(accent, 0.45)), Json(Lighter(accent, 0.2)), Json(accent), Json(accentLow),
            Json(Rgb.Mix(accentLow, bg[0], 0.5)), Json(Rgb.Mix(accentLow, bg[0], 0.7)), Json(Rgb.Mix(accentLow, bg[0], 0.88))));
        Set("ACCENT_PALETTE_TAIL", new JsonArray(0x88, 0x17, 0x98, 0));

        // icon recolour: icons' warm colours go to the warmer of the two accents, their cool colours to the other
        static double Coolness(Rgb c) => Tone.HueGap(c.Hue(), 35);             // 0 = as warm as it gets (orange), 180 = as cool
        var two = new[] { g, end }.Where(c => c.Strength() >= 0.2).DefaultIfEmpty(g).ToList();
        if (two.Count == 1) two.Add(r.Strength() >= 0.2 && Tone.HueGap(r.Hue(), two[0].Hue()) > 20 ? r : two[0]);      // one coloured accent: the alert colour is the other end
        var (warm, cool) = two.OrderBy(Coolness).ToArray() is [var a, var b] ? (a, b) : default;
        int warmHue = (int)Math.Round(warm.Hue()), coolHue = (int)Math.Round(cool.Hue());
        Set("RECOLOR_WARM_HUE", warmHue);
        Set("RECOLOR_COOL_HUE", coolHue);
        Set("RECOLOR_COOL_SAT", TwoPlaces(Math.Clamp(cool.Strength(), 0.5, 0.95)));
        Set("RECOLOR_SPLIT_HUE", 180);
        Set("RECOLOR_DIRECTION", Tone.Turned(coolHue - warmHue) <= 180 ? 1 : -1);

        // app themes
        double mean = (bg[1].R + bg[1].G + bg[1].B) / 3.0;
        JsonArray Tint3() => [.. new[] { bg[1].R, bg[1].G, bg[1].B }.Select(x => (JsonNode)TwoPlaces(Math.Clamp(1 + 0.45 * (x / (mean == 0 ? 1 : mean) - 1), 0.8, 1.25)))];
        Set(("EDGE_INACTIVE_LINE", Lighter(line, 0.15)));
        Set("EDGE_BUTTON_TINT", Tint3());
        Set("WT_SCHEME", new JsonObject
        {
            ["selectionBackground"] = selection.Hex(), ["brightBlack"] = Rgb.Mix(line, bg[4], 0.3).Hex(), ["green"] = "#5CD68A", ["brightGreen"] = "#9AF0BA",
            ["red"] = "#FF5A68", ["brightRed"] = "#FF96A0", ["yellow"] = "#FFBA3C", ["brightYellow"] = "#FFD888", ["blue"] = "#3F8CFF", ["brightBlue"] = "#8FB8FF",
            ["purple"] = "#B07BFF", ["brightPurple"] = "#CCA6FF", ["cyan"] = "#56CEF6", ["brightCyan"] = "#A0E8FF", ["white"] = Rgb.Mix(ui, bg[4], 0.12).Hex(),
        });
        Set(("STEAM_BELL", new(255, 186, 60)));
        Set("STEAM_SURFACE_TINT", Tint3());
        Set(("STEAM_SELECTION", selection));
        Set("STEAM_EXTRA_CSS", $"\n::-webkit-scrollbar-thumb {{{{ background: {line.Hex()} !important; border-radius: 6px; }}}}\n" +
            "::-webkit-scrollbar-thumb:hover {{ background: {thumb_hover} !important; }}\n" +
            "::-webkit-scrollbar-track {{ background: transparent !important; }}\n" +
            $"::selection {{{{ background: {selection.Hex()}; color: #ffffff; }}}}\n" +
            "html body {{ background-color: {page_bg}; }}\n");
        Set("FENCES_NOTES", "Fences colours are applied automatically (FENCES below).");
        Set("BACKDROP_STILL", UserTheme.Still);
        Set("FENCES", new JsonObject { ["outline"] = 1, ["darken_titlebars"] = 1, ["corner_radius"] = 8 });
    }

    /// <summary>
    /// Text for a button in an accent colour, and the button's pressed (darker) state. Dark text and white text are tried, and a
    /// gentler pressed shade; the accent itself is lightened only when nothing else can be read in both states.
    /// </summary>
    private static (Rgb Accent, Rgb Pressed, Rgb Text, bool Lightened) TextOn(Rgb colour, double need, double press)
    {
        for (int i = 0; i < 26; i++)
        {
            var accent = i == 0 ? colour : Lighter(colour, i / 25.0);
            foreach (double by in new[] { press, press * 0.75, press * 0.5 })
            {
                var pressed = Darker(accent, by);
                foreach (var ink in new[] { Darker(accent, 0.88), Rgb.White, Rgb.Black })
                    if (Rgb.Contrast(ink, accent) >= need && Rgb.Contrast(ink, pressed) >= need) return (accent, pressed, ink, i > 0);
            }
        }
        return (Rgb.White, Darker(Rgb.White, press * 0.5), Rgb.Black, true);
    }
}
