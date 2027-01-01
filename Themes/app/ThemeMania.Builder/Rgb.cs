using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder;

/// <summary>A colour, and what the builders do with colours. The sums are those of the engine's Python, to the last digit.</summary>
public readonly record struct Rgb(int R, int G, int B)
{
    public static readonly Rgb Black = new(0, 0, 0), White = new(255, 255, 255);

    /// <summary>"#RRGGBB", with "AA" after it when an alpha is given.</summary>
    public string Hex(int? alpha = null) => $"#{R:X2}{G:X2}{B:X2}{alpha:X2}";

    /// <summary>"#RRGGBB" read; anything after it (an alpha) is left aside.</summary>
    public static Rgb Parse(string hex)
    {
        int value = Convert.ToInt32(hex.TrimStart('#')[..6], 16);
        return new(value >> 16, value >> 8 & 255, value & 255);
    }

    /// <summary>The colour, this solid (0 to 255; parts of one are dropped).</summary>
    public Rgba With(double alpha) => new(R, G, B, (int)alpha);

    public static Rgb Mix(Rgb a, Rgb b, double t)
    {
        int Part(int x, int y) => (int)Math.Round(x + (y - x) * t, MidpointRounding.ToEven);
        return new(Part(a.R, b.R), Part(a.G, b.G), Part(a.B, b.B));
    }

    /// <summary>How light the colour is to the eye: 0 (black) to 1 (white).</summary>
    public double Luminance => LuminanceOf(R, G, B);

    public static double LuminanceOf(double r, double g, double b)
    {
        static double Part(double v) => v / 255 is var x && x <= 0.03928 ? x / 12.92 : Math.Pow((x + 0.055) / 1.055, 2.4);
        return 0.2126 * Part(r) + 0.7152 * Part(g) + 0.0722 * Part(b);
    }

    /// <summary>The WCAG contrast of two colours: 1 (none) to 21.</summary>
    public static double Contrast(Rgb a, Rgb b)
    {
        double la = a.Luminance, lb = b.Luminance;
        return (Math.Max(la, lb) + 0.05) / (Math.Min(la, lb) + 0.05);
    }

    /// <summary>The colour, lightened towards white until it reads on the background.</summary>
    public static Rgb Lift(Rgb c, Rgb background, double least = 4.5)
    {
        var (lifted, t) = (c, 0.0);
        while (Contrast(lifted, background) < least && t < 1.0)
        {
            t += 0.02;
            lifted = Mix(c, White, t);
        }
        return lifted;
    }

    /// <summary>How different two colours look (0 = the same; about 765 = black and white). The "redmean" distance.</summary>
    public static double Apart(Rgb a, Rgb b)
    {
        double mean = (a.R + b.R) / 2.0;
        int r = a.R - b.R, g = a.G - b.G, blue = a.B - b.B;
        return Math.Sqrt((512 + mean) * r * r / 256 + 4 * g * g + (767 - mean) * blue * blue / 256);
    }

    /// <summary>Two clearly coloured colours of nearly the same hue (a light blue and a mid blue) read as one colour in code.</summary>
    public static bool SameFamily(Rgb a, Rgb b)
    {
        var (hueA, saturationA, _) = a.Hsv();
        var (hueB, saturationB, _) = b.Hsv();
        double gap = Math.Abs(hueA - hueB) * 360;
        return saturationA >= 0.25 && saturationB >= 0.25 && Math.Min(gap, 360 - gap) < 28;
    }

    /// <summary>Hue, saturation and value (each 0 to 1), as Python's colorsys.rgb_to_hsv works them out.</summary>
    public (double Hue, double Saturation, double Value) Hsv()
    {
        double r = R / 255.0, g = G / 255.0, b = B / 255.0;
        double high = Math.Max(r, Math.Max(g, b)), low = Math.Min(r, Math.Min(g, b)), range = high - low;
        if (range == 0) return (0, 0, high);
        double rc = (high - r) / range, gc = (high - g) / range, bc = (high - b) / range;
        double hue = (r == high ? bc - gc : g == high ? 2 + rc - bc : 4 + gc - rc) / 6 % 1;
        return (hue < 0 ? hue + 1 : hue, range / high, high);
    }

    /// <summary>Hue, lightness and saturation (each 0 to 1), as Python's colorsys.rgb_to_hls works them out.</summary>
    public (double Hue, double Lightness, double Saturation) Hls()
    {
        double high = Math.Max(R, Math.Max(G, B)) / 255.0, low = Math.Min(R, Math.Min(G, B)) / 255.0;
        double sum = high + low, lightness = sum / 2;
        return high == low ? (0, lightness, 0) : (Hsv().Hue, lightness, (high - low) / (lightness <= 0.5 ? sum : 2 - high - low));
    }

    public static Rgb FromHls(double hue, double lightness, double saturation)
    {
        double high = lightness <= 0.5 ? lightness * (1 + saturation) : lightness + saturation - lightness * saturation, low = 2 * lightness - high;
        int Part(double h)
        {
            h = (h % 1 + 1) % 1;
            double v = h < 1.0 / 6 ? low + (high - low) * h * 6 : h < 0.5 ? high : h < 2.0 / 3 ? low + (high - low) * (2.0 / 3 - h) * 6 : low;
            return (int)Math.Round((saturation == 0 ? lightness : v) * 255);
        }
        return new(Part(hue + 1.0 / 3), Part(hue), Part(hue - 1.0 / 3));
    }
}
