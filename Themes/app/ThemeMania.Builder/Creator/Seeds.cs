using System.Text.Json.Nodes;
using ThemeMania.Builder.Drawing;
using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Creator;

/// <summary>The five colours a theme of the user's own starts from.</summary>
/// <param name="Surface">the dark window colour</param>
/// <param name="Primary">the main accent</param>
/// <param name="Secondary">the other end of the gradient</param>
/// <param name="Alert">the close button</param>
/// <param name="Text">the text</param>
public sealed record Seeds(Rgb Surface, Rgb Primary, Rgb Secondary, Rgb Alert, Rgb Text)
{
    public static readonly string[] Names = ["surface", "primary", "secondary", "alert", "text"];

    public static readonly Seeds Default = new(Rgb.Parse("#0C131D"), Rgb.Parse("#56CEF6"), Rgb.Parse("#1C4CC4"), Rgb.Parse("#EC4848"), Rgb.Parse("#F2F8FF"));

    /// <summary>The luminance given to a window colour that is taken from a picture.</summary>
    private const double SurfacePick = 0.0062;

    public Rgb this[string name] => name switch { "surface" => Surface, "primary" => Primary, "secondary" => Secondary, "alert" => Alert, _ => Text };

    public JsonObject Json() => new(Names.Select(n => KeyValuePair.Create(n, (JsonNode?)this[n].Hex())));

    /// <summary>The colours as they were given. One that is missing or cannot be read is worked out from the others, and said in the notes.</summary>
    public static Seeds Clean(JsonObject? given, List<string>? notes = null)
    {
        Rgb? Of(string name)
        {
            if (given?[name] is not { } node || node.GetValueKind() == System.Text.Json.JsonValueKind.String && node.GetValue<string>() == "") return null;
            if (Tone.Read(node) is { } colour) return colour;
            notes?.Add($"The {name} colour ({node}) could not be read, so one was chosen to fit the others.");
            return null;
        }
        var (surface, primary, secondary, alert, text) = (Of("surface"), Of("primary"), Of("secondary"), Of("alert"), Of("text"));
        if (primary is not { } p)
        {
            p = Default.Primary;
            if (given is { Count: > 0 }) notes?.Add("No primary colour was given, so a glacier blue was used.");
        }
        var s = surface ?? Tone.FromHsv(p.Hue(), p.Strength() > 0.16 ? 0.5 : 0, 0.5).ToLuminance(SurfacePick);
        var second = secondary ?? SecondColour(p, s.Strength() > 0.1 ? s.Hue() : null).LiftTo(s, 2.4);
        return new(s, p, second, alert ?? AlertColour(p, second), text ?? Tone.FromHsv(s.Hue(), 0.04, 1));
    }

    /// <summary>
    /// A gradient end for a primary with no second hue to hand: a neighbouring hue, deeper and richer (as Glacial's cyan runs to
    /// deep blue). It leans towards the surface's hue when that is on one side.
    /// </summary>
    internal static Rgb SecondColour(Rgb primary, double? towards)
    {
        var (h, s, _) = primary.Parts();
        if (s < 0.16) return Tone.FromHsv(towards ?? 218, 0.78, 0.82);          // a white or grey primary: a clear mid blue beside it
        bool up = towards is { } hue && Tone.HueGap(h, hue) > 8 ? Tone.Turned(hue - h) < 180
            : h is >= 60 and < 300;                                            // the reds and yellows deepen towards red
        return Tone.FromHsv(h + (up ? 38 : -38), Math.Min(0.9, s + 0.15), 0.78);
    }

    /// <summary>
    /// The close button: a clear red, unless the theme's own accents are already red or orange, where red would vanish among
    /// them; then a pale tint of the primary (as Glacial's ice-white close).
    /// </summary>
    private static Rgb AlertColour(Rgb primary, Rgb secondary) =>
        new[] { primary, secondary }.Any(c => c.Strength() > 0.3 && c.Hue() is < 32 or > 328) ? Tone.FromHsv(primary.Hue(), 0.10, 0.98) : Default.Alert;

    /// <summary>
    /// The colours of a dark theme, taken from a picture.
    ///   surface    the hue of the picture's darker half, taken down to a dark window colour
    ///   primary    its most vivid colour, brightened into an accent
    ///   secondary  a second vivid colour of a clearly different hue (or else a deeper neighbour of the primary)
    ///   alert      the picture's own red if it has one to spare, or else a clear red (a pale tint when the accents are red)
    ///   text       near white with a trace of the surface's hue
    /// </summary>
    public static (Seeds Seeds, string[] Tags, string[] Notes) FromPicture(string path)
    {
        Picture picture;
        try { picture = Picture.LoadUpright(path).Small(220); }
        catch (Exception e) { throw new ThemeException($"That picture could not be opened ({Path.GetFileName(path)}): {e.Message}"); }
        var colours = MainColours.Of(picture, 40).OrderBy(c => c.Colour.Luminance).ToList();
        string[] notes = [];

        double mass = 0, red = 0, green = 0, blue = 0;                         // the darker half, averaged: the hue its shadows have
        foreach (var (share, c) in colours)
        {
            double take = Math.Min(share, 0.5 - mass);
            if (take <= 0) break;
            (red, green, blue, mass) = (red + c.R * take, green + c.G * take, blue + c.B * take, mass + take);
        }
        var (dark, darkStrength) = HueOf(red / mass, green / mass, blue / mass);
        var surface = Tone.FromHsv(dark, Math.Min(0.62, darkStrength * 0.9), 0.5).ToLuminance(SurfacePick);

        static double Vivid(Rgb c) => (Math.Max(c.R, Math.Max(c.G, c.B)) - Math.Min(c.R, Math.Min(c.G, c.B))) / 255.0;
        static double Score((double Share, Rgb Colour) c) => Vivid(c.Colour) * Math.Pow(c.Share, 0.25);       // colourful first, with a little weight for how much there is

        var seen = colours.Where(c => c.Share >= 0.004).ToList();
        if (seen.Count == 0) seen = colours;
        var best = seen.MaxBy(Score).Colour;
        double top = Vivid(best);
        Rgb primary;
        if (top < 0.14)                                                        // a black-and-white or very muted picture
        {
            primary = Tone.FromHsv(darkStrength > 0.05 ? dark : 212, 0.30, 0.94);
            notes = ["The picture has very little colour, so a soft tint was chosen for the accents."];
        }
        else primary = best.Parts() is var (h, s, v) ? Tone.FromHsv(h, Math.Clamp(s, 0.45, 0.95), Math.Max(0.9, v)) : default;

        var others = seen.Where(c => Vivid(c.Colour) >= Math.Max(0.14, 0.4 * top) && Tone.HueGap(c.Colour.Hue(), primary.Hue()) >= 35).ToList();
        var secondary = others.Count > 0 && top >= 0.14 && others.MaxBy(Score).Colour.Parts() is var (h2, s2, v2)
            ? Tone.FromHsv(h2, Math.Clamp(s2, 0.5, 0.9), Math.Clamp(v2, 0.66, 0.9))
            : SecondColour(primary, darkStrength > 0.1 ? dark : null);
        secondary = secondary.LiftTo(surface, 2.4);                            // deep is fine, lost in the surface is not

        static bool IsRed(Rgb c) => c.Hue() is < 22 or > 340;
        var reds = seen.Where(c => IsRed(c.Colour) && Vivid(c.Colour) >= 0.3).ToList();
        var alert = reds.Count > 0 && !IsRed(primary) && !IsRed(secondary) && primary.Strength() > 0.3 && reds.MaxBy(Score).Colour.Parts() is var (h3, s3, v3)
            ? Tone.FromHsv(h3, Math.Max(0.68, s3), Math.Max(0.92, v3)) : AlertColour(primary, secondary);
        string[] tags = [.. new[] { "dark", primary.Word(), secondary.Word(), alert.Word() }.Distinct(), "custom"];
        return (new(surface, primary, secondary, alert, Tone.FromHsv(dark, 0.04, 1)), tags, notes);
    }

    private static (double Hue, double Strength) HueOf(double r, double g, double b)
    {
        double high = Math.Max(r, Math.Max(g, b)) / 255, low = Math.Min(r, Math.Min(g, b)) / 255, range = high - low;
        if (range == 0) return (0, 0);
        double rc = (high - r / 255) / range, gc = (high - g / 255) / range, bc = (high - b / 255) / range;
        double hue = (r / 255 == high ? bc - gc : g / 255 == high ? 2 + rc - bc : 4 + gc - rc) / 6 % 1;
        return ((hue < 0 ? hue + 1 : hue) * 360, range / high);
    }
}
