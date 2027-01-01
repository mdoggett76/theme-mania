using ThemeMania.Builder.Drawing;
using Point = (double X, double Y);

namespace ThemeMania.Builder.Art;

/// <summary>
/// The theme's mouse pointers, for CursorFX: &lt;Name&gt;.CursorFX, and a picture of them all for each of their three sizes.
///
/// A pointer has a dark body with an outline in the signature gradient and a soft dark halo, so that it reads on a dark desktop
/// and on a white page. Pointers that are only strokes (text, precision, unavailable) have the same halo. While the PC is busy
/// a light runs round a hexagon, like the Start button's. They are drawn on a grid of 32 by 32.
/// </summary>
public sealed class CursorTheme(Palette p) : IStep
{
    private const int Grid = 32, Finer = 8;
    private const double Outline = 1.5, Halo = 0.7, Keyline = 0.55;            // in units of the grid, beyond the shape itself
    private const int SpinFrames = 24, SpinTime = 40, StillTime = 50;
    private static readonly double[] Scales = [1.0, 1.5, 2.0];

    // ---------------------------------------------------------------- shapes: each can be drawn fatter all around
    private delegate void Shape(Mask on, double k, double fatter);

    private static readonly Rgba Full = Rgba.White;

    private static void Dot(Pen pen, double x, double y, double r) => pen.Ellipse(x - r, y - r, x + r, y + r, Full);

    private static Shape Solid(params Point[] points) => (on, k, fatter) =>
    {
        var pen = on.Pen();
        Point[] at = [.. points.Select(q => (q.X * k, q.Y * k))];
        pen.Polygon(at, Full);
        if (fatter <= 0) return;
        if ((int)(2 * fatter * k) is var thick and > 0) pen.Line([.. at, at[0]], Full, thick, roundCorners: true);
        foreach (var (x, y) in at) Dot(pen, x, y, fatter * k);
    };

    private static Shape Round(double x0, double y0, double x1, double y1, double r) => (on, k, fatter) =>
        on.Pen().RoundedRectangle((x0 - fatter) * k, (y0 - fatter) * k, (x1 + fatter) * k, (y1 + fatter) * k, (r + fatter) * k, Full);

    private static Shape Line(double width, params Point[] points) => (on, k, fatter) =>
    {
        var pen = on.Pen();
        Point[] at = [.. points.Select(q => (q.X * k, q.Y * k))];
        double r = (width / 2 + fatter) * k;
        pen.Line(at, Full, Math.Max(1, (int)(2 * r)), roundCorners: true);
        Dot(pen, at[0].X, at[0].Y, r);
        Dot(pen, at[^1].X, at[^1].Y, r);
    };

    private static Shape Ring(double x, double y, double radius, double width) => (on, k, fatter) =>
    {
        double r = radius + width / 2 + fatter;
        on.Pen().Ellipse((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k, null, Full, Math.Max(1, (int)((width + 2 * fatter) * k)));
    };

    private static Shape Sign(double x, double y, string text, double size) => (on, k, fatter) =>
    {
        using var words = new Words("segoeuib.ttf", (int)(size * k));
        var letters = words.Shape(on.Width, on.Height, text, x * k - words.Width(text) / 2, y * k + (words.Above - words.Below) / 2, (int)(fatter * k));
        on.With(letters, Math.Max).Bytes.CopyTo(on.Bytes, 0);
    };

    private static Shape Hexagon(double x, double y, double r, double width) => Line(width, [.. Emblems.HexagonPoints(x, y, r), .. Emblems.HexagonPoints(x, y, r)[..2]]);

    private static Shape TwoWays(double length, double degrees, double headWidth = 9.0, double headLength = 6.0, double shaft = 3.2)
    {
        double l = length / 2, a = degrees * (Math.PI / 180), w = headWidth / 2, s = shaft / 2, n = l - headLength;
        Point[] up = [(0, -l), (w, -n), (s, -n), (s, n), (w, n), (0, l), (-w, n), (-s, n), (-s, -n), (-w, -n)];
        return Solid([.. up.Select(q => (Middle + q.X * Math.Cos(a) - q.Y * Math.Sin(a), Middle + q.X * Math.Sin(a) + q.Y * Math.Cos(a)))]);
    }

    private const double Middle = Grid / 2.0;

    private static readonly Shape Arrow =
        Solid([.. new Point[] { (0, 0), (0, 17.5), (4.2, 13.6), (7.0, 20.0), (9.8, 18.8), (7.1, 12.6), (12.6, 12.6) }.Select(q => (q.X * 1.1 + 4.5, q.Y * 1.1 + 3.0))]);

    /// <summary>A place on the pen: along it from its point, and across it. It lies at 45 degrees.</summary>
    private static Point OnPen(double along, double across)
    {
        double ax = Math.Cos(45 * (Math.PI / 180)), ay = Math.Sin(45 * (Math.PI / 180));
        return (5 + ax * along + -ay * across, 5 + ay * along + ax * across);
    }

    // ---------------------------------------------------------------- the pointers
    /// <summary>Shapes drawn together: a body when there is no colour, otherwise strokes in that colour, or in the running light's.</summary>
    private sealed record Group(Shape[] Shapes, Rgb? Colour = null, Point? Spin = null)
    {
        public bool IsBody => Colour is null && Spin is null;
    }

    /// <summary>Where a pointer points: at its top left tip, at the middle of its upper end, or at its middle.</summary>
    private enum Aim { Tip, Top, Middle }

    /// <param name="Ids">CursorFX's numbers for it: it has one for each way to resize, and two pairs of them look the same</param>
    private sealed record Pointer(string Name, int[] Ids, Aim Aim, params Group[] Groups)
    {
        public int Frames => Groups.Any(g => g.Spin is not null) ? SpinFrames : 1;
    }

    private IEnumerable<Pointer> Pointers()
    {
        const double C = Middle;
        static Group Body(params Shape[] shapes) => new(shapes);
        static Group Spinner(double x, double y, double r, double width) => new([Hexagon(x, y, r, width)], Spin: (x, y));
        yield return new("normal", [0], Aim.Tip, Body(Arrow));
        yield return new("help", [1], Aim.Tip, Body(Arrow), new([Sign(22.5, 20.5, "?", 15)], p.GreenHi));
        yield return new("working", [2], Aim.Tip, Body(Arrow), Spinner(23, 23.5, 5.0, 2.2));
        yield return new("busy", [3], Aim.Middle, Spinner(C, C, 10.5, 3.2));
        yield return new("precision", [4], Aim.Middle,
            new([Line(2, (C, 3), (C, 12)), Line(2, (C, 20), (C, 29)), Line(2, (3, C), (12, C)), Line(2, (20, C), (29, C))], p.GreenHi),
            new([Round(C - 1.4, C - 1.4, C + 1.4, C + 1.4, 1.4)], p.RedHi));
        yield return new("text", [5], Aim.Middle, new Group([Line(1.7, (C, 6.5), (C, 25.5)),
            Line(1.5, (C - 3.6, 5.2), (C - 0.9, 6.2), (C, 6.6)), Line(1.5, (C + 3.6, 5.2), (C + 0.9, 6.2), (C, 6.6)),
            Line(1.5, (C - 3.6, 26.8), (C - 0.9, 25.8), (C, 25.4)), Line(1.5, (C + 3.6, 26.8), (C + 0.9, 25.8), (C, 25.4))], p.Text));
        yield return new("handwriting", [6], Aim.Tip, Body(Solid(OnPen(6, -3), OnPen(24, -3), OnPen(26.5, 0), OnPen(24, 3), OnPen(6, 3))),
            new([Solid(OnPen(0, 0), OnPen(6.2, -3), OnPen(6.2, 3))], p.RedHi));
        yield return new("unavailable", [7], Aim.Middle, new Group([Ring(C, C, 9.0, 3.2), Line(3.2, (C - 6.2, C - 6.2), (C + 6.2, C + 6.2))], p.RedHi));
        yield return new("resize_ns", [8, 9], Aim.Middle, Body(TwoWays(24, 0)));
        yield return new("resize_we", [10, 11], Aim.Middle, Body(TwoWays(24, 90)));
        yield return new("resize_nwse", [12, 13], Aim.Middle, Body(TwoWays(25, -45)));
        yield return new("resize_nesw", [14, 15], Aim.Middle, Body(TwoWays(25, 45)));
        yield return new("move", [16], Aim.Middle, Body(TwoWays(26, 0, 8.4, 5.6, 3.0), TwoWays(26, 90, 8.4, 5.6, 3.0)));
        yield return new("alternate", [17], Aim.Top, Body(Solid((C, 3), (C + 6.5, 11), (C + 2, 11), (C + 2, 27), (C - 2, 27), (C - 2, 11), (C - 6.5, 11))));
        yield return new("link", [18], Aim.Top, Body(Round(12.2, 3, 16.2, 17, 2), Round(16.0, 10.2, 19.6, 19, 1.8), Round(19.4, 11.2, 23.0, 19.5, 1.8),
            Round(22.8, 12.6, 26.0, 20, 1.6), Round(11.4, 14, 26.0, 27.5, 4.2), Solid((12.6, 17), (8.2, 13.6), (6.4, 15.4), (11.6, 23.6))));
    }

    // ---------------------------------------------------------------- drawing
    private static Mask Drawn(int size, IEnumerable<Shape> shapes, double fatter)
    {
        var mask = new Mask(size * Finer, size * Finer);
        foreach (var shape in shapes) shape(mask, size * Finer / (double)Grid, fatter);
        return mask;
    }

    /// <summary>A colour as red, green and blue from 0 to 1.</summary>
    private readonly record struct Light(double R, double G, double B)
    {
        public static Light Of(Rgb c) => new(c.R / 255.0, c.G / 255.0, c.B / 255.0);
        public Light To(Light other, double t) => new(R * (1 - t) + other.R * t, G * (1 - t) + other.G * t, B * (1 - t) + other.B * t);
        public Light Power(double by) => new(Math.Pow(R, by), Math.Pow(G, by), Math.Pow(B, by));
    }

    private static double Smooth(double t) => t * t * (3 - 2 * t);

    /// <summary>The signature gradient from the top left to the bottom right, blended as light is, for each step of the way.</summary>
    private Light[] Gradient(int size)
    {
        const double Sharp = 1.4;
        var (from, to) = (Light.Of(p.GreenHi).Power(2.2), Light.Of(p.GradEndHi).Power(2.2));
        int steps = 2 * size * Finer - 1;
        return [.. Enumerable.Range(0, steps).Select(i => from.To(to, Smooth(Math.Clamp((i / (steps - 1.0) - 0.5) * Sharp + 0.5, 0, 1))).Power(1 / 2.2))];
    }

    /// <summary>The light that runs round the ring: a bright head with a tail fading to the gradient's other end, over a dim track.</summary>
    private Func<int, int, Light> Comet(int size, Point centre, int frame)
    {
        var (bright, end, dim) = (Light.Of(p.GreenHi), Light.Of(p.GradEndHi), Light.Of(p.Line));
        float unit = size * Finer / (float)Grid, head = (float)(2 * Math.PI * frame / SpinFrames - Math.PI / 2), round = (float)(2 * Math.PI);
        return (x, y) =>
        {
            float turn = (head - MathF.Atan2(y / unit - (float)centre.Y, x / unit - (float)centre.X)) % round, tail = (turn < 0 ? turn + round : turn) / round;
            return dim.To(bright.To(end, tail), Math.Clamp(1 - tail / 0.7, 0, 1));
        };
    }

    private Layer Draw(int size, IReadOnlyList<Group> groups, int frame)
    {
        int n = size * Finer;
        var colours = new Light[n * n];
        double[] solid = [.. Drawn(size, groups.SelectMany(g => g.Shapes), Outline + Halo).Bytes.Select(v => v / 255.0 * 0.40)];
        void Lay(Mask mask, Func<int, int, Light> colour, bool solidToo = true)
        {
            for (int i = 0; i < mask.Bytes.Length; i++)
            {
                double v = mask.Bytes[i] / 255.0;
                if (v == 0) continue;
                colours[i] = colours[i].To(colour(i % n, i / n), v);
                if (solidToo) solid[i] = Math.Max(solid[i], v);
            }
        }
        foreach (var group in groups)
            if (group.IsBody)
            {
                var gradient = Gradient(size);
                var fill = Light.Of(p.CursorFill);
                Lay(Drawn(size, group.Shapes, Outline), (x, y) => gradient[x + y]);
                Lay(Drawn(size, group.Shapes, 0), (_, _) => fill, solidToo: false);
            }
            else
            {
                Lay(Drawn(size, group.Shapes, Keyline), (_, _) => default);
                var one = Light.Of(group.Colour ?? default);
                Lay(Drawn(size, group.Shapes, 0), group.Spin is { } centre ? Comet(size, centre, frame) : (_, _) => one);
            }
        return Smaller(size, colours, solid);
    }

    /// <summary>
    /// Eight by eight pixels become one: their colours count as much as they are solid. They count so twice over, which
    /// brightens the edge a little: the first version did, and the pointers were approved that way.
    /// </summary>
    private static Layer Smaller(int size, Light[] colours, double[] solid) => Layer.Make(size, size, (x, y) =>
    {
        int r = 0, g = 0, b = 0, a = 0;
        for (int v = y * Finer; v < (y + 1) * Finer; v++)
            for (int u = x * Finer; u < (x + 1) * Finer; u++)
            {
                int i = v * size * Finer + u, alpha = (int)(solid[i] * 255 + 0.5);
                int Part(double light) => (int)Math.Round((int)(light * solid[i] * 255 + 0.5) * alpha / 255.0);
                var c = colours[i];
                (r, g, b, a) = (r + Part(c.R), g + Part(c.G), b + Part(c.B), a + alpha);
            }
        static int Mean(int sum) => (sum + Finer * Finer / 2) / (Finer * Finer);
        int whole = Mean(a);
        int Full(int sum)
        {
            int part = whole is 0 or 255 ? Mean(sum) : Math.Min(255, 255 * Mean(sum) / whole);
            return whole == 0 ? 0 : (int)Math.Min(255, part / (whole / 255f) + 0.5f);
        }
        return new(Full(r), Full(g), Full(b), whole);
    });

    private static (int X, int Y) PointsAt(Layer picture, Aim aim)
    {
        int n = picture.Width;
        if (aim == Aim.Middle) return (n / 2, n / 2);
        var solid = (from y in Enumerable.Range(0, n) from x in Enumerable.Range(0, n) where picture[x, y].A > 160 select (X: x, Y: y)).ToList();
        if (aim == Aim.Tip) return solid.MinBy(q => q.X + q.Y);
        int top = solid[0].Y;
        return ((int)Math.Round(solid.Where(q => q.Y == top).Average(q => q.X)), top);
    }

    // ---------------------------------------------------------------- the files
    public void Build(string build, Action<string> say)
    {
        string folder = Directory.CreateDirectory(Path.Combine(build, "cursors")).FullName, path = Path.Combine(build, $"{p.Name}.CursorFX");
        var drawn = (from pointer in Pointers() from scale in Scales select (pointer, scale)).AsParallel().AsOrdered().Select(one =>
        {
            var (pointer, scale) = one;
            int size = (int)Math.Round(Grid * scale);
            var strip = new Layer(size * pointer.Frames, size);
            for (int f = 0; f < pointer.Frames; f++) strip.Paste(Draw(size, pointer.Groups, f), f * size);
            // it points with its body: the running light beside the arrow does not count
            var body = pointer.Frames > 1 && pointer.Aim == Aim.Tip ? Draw(size, [.. pointer.Groups.Where(g => g.IsBody)], 0) : strip.Crop(0, 0, size, size);
            return (pointer, scale, strip, At: PointsAt(body, pointer.Aim));
        }).ToList();
        var records = (from d in drawn from id in d.pointer.Ids orderby id, d.scale
                       select new CursorFx.Record(id, d.strip, d.pointer.Frames, d.pointer.Frames > 1 ? SpinTime : StillTime, d.At, d.scale)).ToList();
        CursorFx.Write(path, records, p.Name, p.Author, "1.0");
        say($"wrote {path} ({new FileInfo(path).Length / 1024} KB, {records.Count} records)");
        foreach (double scale in Scales)
            Overview(Path.Combine(folder, FormattableString.Invariant($"preview_{scale}x.png")), [.. drawn.Where(d => d.scale == scale).Select(d => (d.pointer.Name, d.strip, d.At))]);
    }

    /// <summary>All pointers beside each other, on dark and on white, with a dot where each points. Preview… cuts its pictures from this.</summary>
    private static void Overview(string path, IReadOnlyList<(string Name, Layer Strip, (int X, int Y) At)> pointers)
    {
        const int Names = 18;
        int size = pointers[0].Strip.Height, cell = Math.Max(84, size + 20);
        var sheet = new Layer(cell * pointers.Count, cell * 2 + Names, new(0, 0, 0, 255));
        sheet.Pen().Rectangle(0, Names, sheet.Width, Names + cell, new(11, 13, 16, 255));
        sheet.Pen().Rectangle(0, Names + cell, sheet.Width, Names + cell * 2, new(250, 250, 250, 255));
        using var words = new Words("segoeui.ttf", 11);
        for (int i = 0; i < pointers.Count; i++)
        {
            var (name, strip, at) = pointers[i];
            words.Write(sheet, name, i * cell + 4, 2 + words.Above, new(200, 200, 200, 255));
            for (int row = 0; row < 2; row++)
            {
                int x = i * cell + (cell - size) / 2, y = Names + row * cell + (cell - size) / 2;
                sheet.Lay(strip.Crop(0, 0, size, size), x, y);
                sheet[x + at.X, y + at.Y] = new(255, 0, 255, 255);
            }
        }
        sheet.SavePng(path);
    }
}
