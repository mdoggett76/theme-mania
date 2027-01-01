namespace ThemeMania.Builder.Drawing;

/// <summary>Which way a blend of two colours runs: to the right, down, or from the top left to the bottom right.</summary>
public enum Way { Across, Down, Slant }

/// <summary>
/// A picture drawn in the pixels of a screen at 100%, whatever the scale: it is drawn four times as large as it will be and
/// then made smaller, so that it is sharp and smooth at 100, 150 and 200%.
/// </summary>
/// <param name="scale">1 for 100%, 2 for 200%</param>
/// <param name="narrow">above 1 makes every blend's middle part narrower: a theme's GRADIENT_SHARP</param>
public sealed class Canvas(double width, double height, double scale, double narrow = 1)
{
    private const int Finer = 4;

    private readonly int _w = Even(width * scale), _h = Even(height * scale);
    private Layer? _picture;

    private static int Even(double v) => (int)Math.Round(v, MidpointRounding.ToEven);

    public double Scale => scale * Finer;
    public Layer Picture { get => _picture ??= new(_w * Finer, _h * Finer); set => _picture = value; }
    private Pen Pen => Picture.Pen();

    private double P(double v) => v * Scale;
    private int Thick(double v) => Math.Max(1, Even(P(v)));
    private (double, double)[] P(IEnumerable<(double X, double Y)> points) => [.. points.Select(p => (P(p.X), P(p.Y)))];

    public void RoundRect(double x0, double y0, double x1, double y1, double radius, Rgba? fill = null, Rgba? outline = null, double width = 1) =>
        Pen.RoundedRectangle(P(x0), P(y0), P(x1) - 1, P(y1) - 1, P(radius), fill, outline, Thick(width));

    public void Rect(double x0, double y0, double x1, double y1, Rgba fill) => Pen.Rectangle(P(x0), P(y0), P(x1) - 1, P(y1) - 1, fill);

    public void Ellipse(double x0, double y0, double x1, double y1, Rgba? fill = null, Rgba? outline = null, double width = 1) =>
        Pen.Ellipse(P(x0), P(y0), P(x1) - 1, P(y1) - 1, fill, outline, Thick(width));

    public void Disc(double x, double y, double radius, Rgba fill) => Ellipse(x - radius, y - radius, x + radius, y + radius, fill);

    /// <summary>A line through points, with round corners and round ends.</summary>
    public void Line(IReadOnlyList<(double X, double Y)> points, Rgba colour, double width)
    {
        Pen.Line(P(points), colour, Thick(width), roundCorners: true);
        double r = P(width) / 2;
        foreach (var (x, y) in new[] { points[0], points[^1] }) Pen.Ellipse(P(x) - r, P(y) - r, P(x) + r, P(y) + r, colour);
    }

    public void Polygon(IReadOnlyList<(double X, double Y)> points, Rgba? fill = null, Rgba? outline = null, double width = 1)
    {
        var p = P(points);
        if (fill is { } f) Pen.Polygon(p, f);
        if (outline is { } o) Pen.Line([.. p, p[0]], o, Thick(width), roundCorners: true);
    }

    private static Rgba Between(Rgba a, Rgba b, double t)
    {
        int Part(int x, int y) => Math.Clamp(Even(x + (y - x) * t), 0, 255);
        return new(Part(a.R, b.R), Part(a.G, b.G), Part(a.B, b.B), Part(a.A, b.A));
    }

    /// <summary>A rectangle that goes from one colour to another, in place of what was there.</summary>
    public void Blend(double x0, double y0, double x1, double y1, Rgba from, Rgba to, Way way)
    {
        int left = Even(P(x0)), top = Even(P(y0)), right = Even(P(x1)), bottom = Even(P(y1));
        int n = Math.Max(1, way == Way.Across ? right - left : bottom - top);
        for (int i = 0; i < n; i++)
        {
            var c = Between(from, to, i / (double)Math.Max(1, n - 1));
            if (way == Way.Across) Pen.Line([(left + i, top), (left + i, bottom - 1)], c);
            else Pen.Line([(left, top + i), (right - 1, top + i)], c);
        }
    }

    /// <summary>A soft glow around what has been drawn, underneath it.</summary>
    public void Glow(Rgba colour, double radius)
    {
        var around = Picture.Alpha.Blur(P(radius)).With(v => (int)(v * colour.A / 255.0));
        Picture = new Layer(Picture.Width, Picture.Height, colour with { A = 0 }).WithAlpha(around).Lay(Picture);
    }

    /// <summary>A faint wash of colour over all that has been drawn, strongest at one edge.</summary>
    /// <param name="fromRight">strongest at the right edge instead of the top</param>
    public void Tint(Rgb from, Rgb to, int edge, int far, Way way, bool fromRight = false)
    {
        var fade = fromRight ? Mask.Right.With(v => 255 - v) : Mask.Down;
        fade = fade.Resize(Picture.Width, Picture.Height).With(v => (int)(edge + (far - edge) * v / 255.0));
        Picture.Lay(Gradient(Picture.Width, Picture.Height, from, to, way).WithAlpha(fade.Times(Picture.Alpha)));
    }

    /// <summary>Whatever <paramref name="draw"/> draws in white on an empty canvas, filled with a blend of two colours.</summary>
    /// <param name="sharp">above 1 makes the middle of the blend narrower, so that both colours stay bright</param>
    /// <param name="box">where the blend runs, when it is not the whole canvas: left, top, right, bottom</param>
    public void Shape(Action<Canvas> draw, Rgb from, Rgb to, Way way, int opacity = 255, double sharp = 1, (double, double, double, double)? box = null)
    {
        var shape = new Canvas(width, height, scale, narrow);
        draw(shape);
        var (w, h) = (Picture.Width, Picture.Height);
        Layer colours;
        if (box is var (x0, y0, x1, y1))
        {
            int left = Even(P(x0)), top = Even(P(y0)), right = Even(P(x1)), bottom = Even(P(y1));
            colours = new Layer(w, h, from.With(255)).Paste(Gradient(right - left, bottom - top, from, to, way, sharp), left, top)
                .Paste(new Layer(Math.Max(1, w - right), h, to.With(255)), right);
        }
        else colours = Gradient(w, h, from, to, way, sharp);
        Picture.Lay(colours.WithAlpha(shape.Picture.Alpha.With(v => v * opacity / 255)));
    }

    private static readonly Mask Slant = Mask.Right.With(Mask.Down, (a, b) => (a + b) / 2);

    private Layer Gradient(int w, int h, Rgb from, Rgb to, Way way, double sharp = 1)
    {
        var mask = (way switch { Way.Down => Mask.Down, Way.Across => Mask.Right, _ => Slant }).Resize(w, h);
        sharp *= narrow;
        if (sharp != 1) mask = mask.With(v => (int)((v - 128) * sharp + 128));
        return Layer.Blend(from.With(255), to.With(255), mask);
    }

    /// <summary>The finished picture, in its own size.</summary>
    public Layer Done() => Picture.Resize(_w, _h);
}
