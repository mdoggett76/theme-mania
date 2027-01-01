namespace ThemeMania.Builder.Lighting;

/// <summary>A theme's colours for the lights: its main accent, the other end of its gradient, and its surface.</summary>
public readonly record struct LightColours(Rgb Primary, Rgb Secondary, Rgb Surface)
{
    private const double Brightness = 0.90;          // accents are sent at this fraction of full brightness
    private const int SurfaceGlow = 56;              // the surface's brightest channel, as lit on a device

    /// <summary>
    /// The colours as they are sent: the accents dimmed a little, and the surface, which is nearly black on screen, lifted to a
    /// faint glow of its own hue so that it shows at all.
    /// </summary>
    public LightColours Lit()
    {
        int top = Math.Max(Surface.R, Math.Max(Surface.G, Surface.B));
        int Glow(int part) => top == 0 ? SurfaceGlow / 3 : (int)Math.Round(part * SurfaceGlow / (double)top, MidpointRounding.ToEven);
        return new(Rgb.Mix(Rgb.Black, Primary, Brightness), Rgb.Mix(Rgb.Black, Secondary, Brightness), new(Glow(Surface.R), Glow(Surface.G), Glow(Surface.B)));
    }

    /// <summary>This many colours running evenly from the main accent to the gradient's end.</summary>
    public Rgb[] Spread(int count)
    {
        var (from, to) = (Primary, Secondary);
        return [.. Enumerable.Range(0, count).Select(i => Rgb.Mix(from, to, count > 1 ? i / (double)(count - 1) : 0))];
    }

    /// <summary>A keyboard lit key by key, row by row from the top left: the gradient from left to right, the top (function) row leaning towards the surface.</summary>
    public IEnumerable<Rgb> Keys(int columns, int rows)
    {
        var (row, surface) = (Spread(columns), Surface);
        return row.Select(c => Rgb.Mix(c, surface, 0.45)).Concat(Enumerable.Repeat(row, rows - 1).SelectMany(r => r));
    }
}
