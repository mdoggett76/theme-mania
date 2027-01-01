using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder.Creator;

/// <summary>What the theme creator does with colours. Hues are in degrees, strength and brightness from 0 to 1.</summary>
public static partial class Tone
{
    [GeneratedRegex(@"^[0-9A-Fa-f]{6}\z")]
    private static partial Regex SixDigits();

    /// <summary>"#1A2B3C", "1a2b3c" or "#abc" as a colour; null for anything else.</summary>
    public static Rgb? Read(string? text)
    {
        string digits = (text ?? "").Trim().TrimStart('#');
        if (digits.Length == 3) digits = string.Concat(digits.Select(c => $"{c}{c}"));
        return SixDigits().IsMatch(digits) ? Rgb.Parse(digits) : null;
    }

    /// <summary>A colour in a file or an answer: text, or a list of three numbers.</summary>
    public static Rgb? Read(JsonNode? node)
    {
        if (node is JsonArray { Count: >= 3 } parts && parts.Take(3).All(p => p?.GetValueKind() == JsonValueKind.Number))
        {
            int Of(int i) => (int)Math.Clamp(Math.Round(parts[i]!.GetValue<double>()), 0, 255);
            return new(Of(0), Of(1), Of(2));
        }
        return node?.GetValueKind() == JsonValueKind.String ? Read(node.GetValue<string>()) : null;
    }

    public static (double Hue, double Strength, double Bright) Parts(this Rgb c) => c.Hsv() is var (h, s, v) ? (h * 360, s, v) : default;

    public static double Hue(this Rgb c) => c.Hsv().Hue * 360;
    public static double Strength(this Rgb c) => c.Hsv().Saturation;

    /// <summary>A hue brought back into 0 to 360.</summary>
    public static double Turned(double hue) => hue % 360 is var left && left < 0 ? left + 360 : left;

    public static Rgb FromHsv(double hue, double strength, double bright)
    {
        double h = Turned(hue) / 360, s = Math.Clamp(strength, 0, 1), v = Math.Clamp(bright, 0, 1);
        int i = (int)(h * 6);
        double f = h * 6 - i, p = v * (1 - s), q = v * (1 - s * f), t = v * (1 - s * (1 - f));
        var (r, g, b) = s == 0 ? (v, v, v) : (i % 6) switch { 0 => (v, t, p), 1 => (q, v, p), 2 => (p, v, t), 3 => (p, q, v), 4 => (t, p, v), _ => (v, p, q) };
        return new((int)Math.Round(r * 255), (int)Math.Round(g * 255), (int)Math.Round(b * 255));
    }

    /// <summary>Degrees between two hues, 0 to 180.</summary>
    public static double HueGap(double a, double b) => Math.Abs(a - b) % 360 is var d ? Math.Min(d, 360 - d) : 0;

    /// <summary>
    /// Made lighter only as far as it takes to read on the background: first brighter with its hue and strength kept, and only
    /// then paler.
    /// </summary>
    public static Rgb LiftTo(this Rgb c, Rgb background, double need)
    {
        if (Rgb.Contrast(c, background) >= need) return c;
        var (h, s, v) = c.Parts();
        for (int i = 1; i < 26; i++)
            if (FromHsv(h, s, v + (1 - v) * i / 25) is var brighter && Rgb.Contrast(brighter, background) >= need) return brighter;
        var full = FromHsv(h, s, 1);
        for (int i = 1; i < 51; i++)
            if (Rgb.Mix(full, Rgb.White, i / 50.0) is var paler && Rgb.Contrast(paler, background) >= need) return paler;
        return Rgb.White;
    }

    /// <summary>Made darker or lighter, hue kept, until it is this light (0 = black, 1 = white).</summary>
    public static Rgb ToLuminance(this Rgb c, double target)
    {
        if (c == Rgb.Black) c = new(1, 1, 1);
        double low = 0, high = 255.0 / Math.Max(c.R, Math.Max(c.G, c.B));
        for (int i = 0; i < 24; i++)
        {
            double k = (low + high) / 2;
            if (Rgb.LuminanceOf(c.R * k, c.G * k, c.B * k) < target) low = k;
            else high = k;
        }
        int Part(int v) => Math.Min(255, (int)Math.Round(v * high));
        return new(Part(c.R), Part(c.G), Part(c.B));
    }

    /// <summary>A plain word for a colour: "blue", "orange", "white" …</summary>
    public static string Word(this Rgb c)
    {
        var (h, s, v) = c.Parts();
        if (s < 0.16) return v > 0.75 ? "white" : v > 0.25 ? "grey" : "black";
        return h switch { < 15 => "red", < 42 => "orange", < 68 => "yellow", < 165 => "green", < 195 => "teal", < 255 => "blue", < 290 => "purple", < 340 => "pink", _ => "red" };
    }
}
