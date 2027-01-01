namespace ThemeMania.Builder.Drawing;

/// <summary>
/// Plain shapes, drawn pixel by pixel without softened edges: pictures are drawn four times as large and made smaller, which
/// softens them. It is a port of the drawing code of Pillow (src/libImaging/Draw.c and ImageDraw.py, version 13), which
/// drew the themes until this was written, so that every line lands where it always did. Pillow's licence is in Pillow.txt.
///
/// What it draws replaces what was there, see-through or not.
/// </summary>
public sealed class Pen(byte[] bytes, int width, int height, int channels)
{
    // ---------------------------------------------------------------- pixels
    private void Across(int x0, int y, int x1, Rgba ink)
    {
        if (y < 0 || y >= height || x0 >= width || x1 < 0) return;
        x0 = Math.Max(x0, 0);
        x1 = Math.Min(x1, width - 1);
        if (channels == 1)
        {
            if (x0 <= x1) bytes.AsSpan(y * width + x0, x1 - x0 + 1).Fill((byte)ink.R);
            return;
        }
        for (int i = (y * width + x0) * 4, end = (y * width + x1) * 4; i <= end; i += 4)
            (bytes[i], bytes[i + 1], bytes[i + 2], bytes[i + 3]) = ((byte)ink.R, (byte)ink.G, (byte)ink.B, (byte)ink.A);
    }

    private void Dot(int x, int y, Rgba ink)
    {
        if (x >= 0) Across(x, y, x, ink);
    }

    // halves: up is away from nought, down is towards it
    private static int Up(double v) => (int)(v >= 0 ? Math.Floor(v + 0.5) : -Math.Floor(-v + 0.5));
    private static int Down(double v) => (int)(v >= 0 ? Math.Ceiling(v - 0.5) : -Math.Ceiling(-v - 0.5));
    private static int Up(float v) => (int)(v >= 0 ? Math.Floor(v + 0.5f) : -Math.Floor(-v + 0.5f));
    private static int Down(float v) => (int)(v >= 0 ? Math.Ceiling(v - 0.5f) : -Math.Ceiling(-v - 0.5f));
    private static float Round(float v) => MathF.Round(v, MidpointRounding.AwayFromZero);

    private static (int X, int Y) Whole((double X, double Y) p) => ((int)p.X, (int)p.Y);

    // ---------------------------------------------------------------- lines
    private void Thin((int X, int Y) from, (int X, int Y) to, Rgba ink)
    {
        var (x, y) = from;
        int dx = Math.Abs(to.X - x), dy = Math.Abs(to.Y - y), xs = to.X < x ? -1 : 1, ys = to.Y < y ? -1 : 1;
        if (dy == 0)
        {
            if (to.X > x) Across(x, y, to.X - 1, ink);
            else if (x > to.X) Across(to.X + 1, y, x, ink);
            return;
        }
        bool flat = dx > dy;
        var (far, near) = flat ? (dx, dy) : (dy, dx);
        for (int i = 0, e = 2 * near - far; i < far; i++, e += 2 * near)
        {
            Dot(x, y, ink);
            if (e >= 0)
            {
                if (flat) y += ys; else x += xs;
                e -= 2 * far;
            }
            if (flat) x += xs; else y += ys;
        }
    }

    private void Wide((int X, int Y) from, (int X, int Y) to, Rgba ink, int thick)
    {
        int dx = to.X - from.X, dy = to.Y - from.Y;
        if (dx == 0 && dy == 0)
        {
            Dot(from.X, from.Y, ink);
            return;
        }
        double length = double.Hypot(dx, dy), half = (thick - 1) / 2.0, most = Up(half) / length, least = Down(half) / length;
        int x0 = Down(least * dy), x1 = Down(most * dy), y0 = Down(least * dx), y1 = Down(most * dx);
        Edges([new(from.X - x0, from.Y + y1, to.X - x0, to.Y + y1), new(to.X - x0, to.Y + y1, to.X + x1, to.Y - y0),
               new(to.X + x1, to.Y - y0, from.X + x1, from.Y - y0), new(from.X + x1, from.Y - y0, from.X - x0, from.Y + y1)], ink);
    }

    /// <summary>A line through points, with round corners when it is thick.</summary>
    public void Line(IReadOnlyList<(double X, double Y)> points, Rgba ink, int thick = 1, bool roundCorners = false)
    {
        for (int i = 1; i < points.Count; i++)
            if (thick == 1) Thin(Whole(points[i - 1]), Whole(points[i]), ink);
            else Wide(Whole(points[i - 1]), Whole(points[i]), ink, thick);
        if (thick == 1 && points.Count > 1) Dot((int)points[^1].X, (int)points[^1].Y, ink);
        if (!roundCorners || thick <= 4) return;

        static double Degrees((double X, double Y) a, (double X, double Y) b) =>
            Math.Atan2(b.X - a.X, a.Y - b.Y) * (180 / Math.PI) % 360 is var d && d < 0 ? d + 360 : d;
        for (int i = 1; i < points.Count - 1; i++)
        {
            var p = points[i];
            double before = Degrees(points[i - 1], p), after = Degrees(p, points[i + 1]);
            if (before == after) continue;
            (double, double) Side(double angle)
            {
                double a = (angle - 90) * (Math.PI / 180), distance = thick / 2.0 - 1;
                return (p.X + Math.Truncate(distance * Math.Cos(a)), p.Y + Math.Truncate(distance * Math.Sin(a)));
            }
            bool flipped = after > before && after - 180 > before || after < before && after + 180 > before;
            double half = thick / 2.0, turn = flipped ? 90 : -90;
            var (start, end) = flipped ? (after + 90, before + 90) : (before - 90, after - 90);
            Pie(p.X - half + 1, p.Y - half + 1, p.X + half - 1, p.Y + half - 1, start - 90, end - 90, ink);
            if (thick > 8) Line([Side(before + turn), p, Side(after + turn)], ink, 3);
        }
    }

    // ---------------------------------------------------------------- filled shapes with straight sides
    private readonly record struct Edge(int X0, int Y0, int X1, int Y1)
    {
        public int Left { get; init; } = Math.Min(X0, X1);
        public int Right { get; init; } = Math.Max(X0, X1);
        public int Top => Math.Min(Y0, Y1);
        public int Bottom => Math.Max(Y0, Y1);
        public float Slope { get; } = Y0 == Y1 ? 0 : (float)(X1 - X0) / (Y1 - Y0);
        public float At(int y) => (y - Y0) * Slope + X0;
    }

    private void Edges(List<Edge> edges, Rgba ink)
    {
        if (edges.Count == 0) return;
        int top = Math.Min(height - 1, edges.Min(e => e.Top)), bottom = Math.Max(0, edges.Max(e => e.Bottom));
        foreach (var e in edges.Where(e => e.Top == e.Bottom)) Across(e.Left, e.Top, e.Right, ink);
        var sides = edges.Where(e => e.Top != e.Bottom).ToArray();
        top = Math.Max(0, top);
        bottom = Math.Min(bottom, height);
        var xs = new float[sides.Length * 2];
        for (int y = top; y <= bottom; y++)
        {
            int n = 0;
            for (int i = 0; i < sides.Length; i++)
            {
                ref readonly var side = ref sides[i];
                if (y < side.Top || y > side.Bottom) continue;
                xs[n++] = side.At(y);
                if (y == side.Bottom && y < bottom)
                {
                    xs[n] = xs[n - 1];
                    n++;
                }
                else if ((y == side.Top || y == side.Bottom) && side.Slope != 0) Join(sides, i, y, ref xs[n - 1]);
            }
            Array.Sort(xs, 0, n);
            for (int i = 1; i < n; i += 2) Across(Up(xs[i - 1]), y, Down(xs[i]), ink);
        }
    }

    /// <summary>Where two sloping sides meet in a sharp point, the point's own row reaches to the row beside it.</summary>
    private static void Join(Edge[] sides, int index, int y, ref float x)
    {
        ref readonly var side = ref sides[index];
        for (int k = 0; k < index; k++)
        {
            ref readonly var other = ref sides[k];
            if (y != other.Top && y != other.Bottom || other.Slope == 0 || Round(x) != Round(other.At(y))) continue;
            int next = y + (y == side.Bottom ? -1 : 1);
            if (next < other.Top || next > other.Bottom) continue;
            float mine = side.At(next), its = other.At(next);
            if (x > mine + 1 && x > its + 1) x = Round(Math.Max(mine, its)) + 1;
            else if (x < mine - 1 && x < its - 1) x = Round(Math.Min(mine, its)) - 1;
            return;
        }
    }

    public void Polygon(IReadOnlyList<(double X, double Y)> points, Rgba fill)
    {
        var p = points.Select(Whole).ToArray();
        var edges = new List<Edge>();
        for (int i = 0; i < p.Length - 1; i++)
        {
            var (x0, y0) = p[i];
            var (x1, y1) = p[i + 1];
            if (y0 == y1 && i != 0 && y0 == p[i - 1].Y)                    // a level side that goes on from a level side
            {
                if (x1 > x0 && x0 > p[i - 1].X)
                {
                    edges[^1] = edges[^1] with { Right = x1 };
                    continue;
                }
                if (x1 < x0 && x0 < p[i - 1].X)
                {
                    edges[^1] = edges[^1] with { Left = x1 };
                    continue;
                }
            }
            edges.Add(new(x0, y0, x1, y1));
        }
        if (p[^1] != p[0]) edges.Add(new(p[^1].X, p[^1].Y, p[0].X, p[0].Y));
        Edges(edges, fill);
    }

    public void Outline(IReadOnlyList<(double X, double Y)> points, Rgba ink)
    {
        for (int i = 0; i < points.Count; i++) Thin(Whole(points[i]), Whole(points[(i + 1) % points.Count]), ink);
    }

    public void Rectangle(double x0, double y0, double x1, double y1, Rgba? fill, Rgba? outline = null, int thick = 1)
    {
        int left = (int)x0, top = (int)y0, right = (int)x1, bottom = (int)y1;
        if (fill is { } f)
            for (int y = Math.Max(top, 0); y <= Math.Min(bottom, height); y++) Across(left, y, right, f);
        if (outline is not { } ink || outline == fill || thick == 0) return;
        for (int i = 0; i < thick; i++)
        {
            Across(left, top + i, right, ink);
            Across(left, bottom - i, right, ink);
            Thin((right - i, top + thick), (right - i, bottom - thick + 1), ink);
            Thin((left + i, top + thick), (left + i, bottom - thick + 1), ink);
        }
    }

    // ---------------------------------------------------------------- round shapes
    /// <summary>A quarter of an ellipse, point by point, on a grid twice as fine as the picture's.</summary>
    private struct Quarter(int a, int b)
    {
        private int _x = a, _y = b % 2;
        private readonly int _endX = a % 2, _endY = b;
        private readonly long _a2 = (long)a * a, _b2 = (long)b * b;
        private bool _done = a < 0 || b < 0;

        private readonly long Off(long x, long y) => Math.Abs(_a2 * y * y + _b2 * x * x - _a2 * _b2);

        public bool Next(out int x, out int y)
        {
            (x, y) = (_x, _y);
            if (_done) return false;
            if (_x == _endX && _y == _endY)
            {
                _done = true;
                return true;
            }
            var (nx, ny) = (_x, _y + 2);
            long off = Off(nx, ny);
            if (nx > 1)
            {
                long other = Off(_x - 2, _y + 2);
                if (off > other) (nx, ny, off) = (_x - 2, _y + 2, other);
                if (off > Off(_x - 2, _y)) (nx, ny) = (_x - 2, _y);
            }
            (_x, _y) = (nx, ny);
            return true;
        }
    }

    /// <summary>The level strokes that make up an ellipse of a thickness, on the same fine grid.</summary>
    private static IEnumerable<(int X0, int Y, int X1)> Strokes(int a, int b, int thick)
    {
        int leftmost = a % 2, left = leftmost;
        var outer = new Quarter(a, b);
        if (thick < 1 || !outer.Next(out int right, out int row)) yield break;
        var inner = new Quarter(a - 2 * (thick - 1), b - 2 * (thick - 1));
        for (bool more = true; more;)
        {
            int y = row, l = left, r = right, cx, cy;
            while ((more = outer.Next(out cx, out cy)) && cy <= y) { }
            if (more) (right, row) = (cx, cy);
            bool inside;
            while ((inside = inner.Next(out cx, out cy)) && cy <= y) l = cx;
            left = inside ? cx : leftmost;
            bool twice = l > 0 || l < r;
            yield return (-r, -y, -l);
            if (twice) yield return (l == 0 ? 2 : l, -y, r);
            if (y > 0) yield return (-r, y, -l);
            if (twice && y > 0) yield return (l == 0 ? 2 : l, y, r);
        }
    }

    public void Ellipse(double x0, double y0, double x1, double y1, Rgba? fill, Rgba? outline = null, int thick = 1)
    {
        int left = (int)x0, top = (int)y0, a = (int)x1 - left, b = (int)y1 - top;
        if (a < 0 || b < 0) return;
        void Draw(int thickness, Rgba ink)
        {
            foreach (var (from, y, to) in Strokes(a, b, thickness)) Across(left + (from + a) / 2, top + (y + b) / 2, left + (to + a) / 2, ink);
        }
        if (fill is { } f) Draw(a + b, f);
        if (outline is { } o && outline != fill && thick != 0) Draw(thick, o);
    }

    // a slice of an ellipse is what lies on the right side of some lines (half planes: ax + by + c >= 0), all of them or any
    private abstract record Cut
    {
        public abstract List<(int X, int Kind)> Clip(int x0, int y, int x1);
        public abstract Cut Turned();
    }

    private sealed record Half(double A, double B, double C) : Cut
    {
        public override Cut Turned() => new Half(B, A, C);

        public override List<(int X, int Kind)> Clip(int x0, int y, int x1)
        {
            const double Tiny = 1e-9;
            if (Math.Abs(A) < Tiny)
            {
                if (B * y + C < -Tiny) return [];
            }
            else
            {
                double meet = -(B * y + C) / A;
                int from = x0, to = x1;
                if (A * from + B * y + C < Tiny) x0 = (int)Math.Round(Math.Max(from, meet), MidpointRounding.AwayFromZero);
                if (A * to + B * y + C < Tiny) x1 = (int)Math.Round(Math.Min(to, meet), MidpointRounding.AwayFromZero);
            }
            return x0 <= x1 ? [(x0, 1), (x1, -1)] : [];
        }
    }

    private sealed record Both(Cut First, Cut Second, bool All) : Cut
    {
        public override Cut Turned() => new Both(First.Turned(), Second.Turned(), All);

        public override List<(int X, int Kind)> Clip(int x0, int y, int x1)
        {
            var (one, two) = (First.Clip(x0, y, x1), Second.Clip(x0, y, x1));
            var kept = new List<(int X, int Kind)>();
            for (int i = 0, j = 0, open1 = 0, open2 = 0; i < one.Count || j < two.Count;)
            {
                (int X, int Kind) end;
                if (j == two.Count || i < one.Count && (one[i].X < two[j].X || one[i].X == two[j].X && one[i].Kind > two[j].Kind))
                    open1 += (end = one[i++]).Kind;
                else open2 += (end = two[j++]).Kind;
                bool isOpen = kept.Count > 0 && kept[^1].Kind == 1;
                if (end.Kind == 1 ? !isOpen && (!All || open1 > 0 && open2 > 0)
                    : All ? isOpen && (open1 == 0 || open2 == 0) : open1 == 0 && open2 == 0) kept.Add(end);
            }
            return kept;
        }
    }

    private void Slice(int left, int top, int a, int b, int thick, Cut cut, Rgba ink)
    {
        foreach (var (x0, y, x1) in Strokes(a, b, thick))
        {
            var ends = cut.Clip(x0, y, x1);
            for (int i = 0; i < ends.Count; i += 2) Across(left + (ends[i].X + a) / 2, top + (y + b) / 2, left + (ends[i + 1].X + a) / 2, ink);
        }
    }

    /// <summary>Angles in degrees, clockwise from the right: 0 to 360, and the end not before the start. Null for nothing at all.</summary>
    private static (float Start, float End)? Angles(float start, float end)
    {
        if (end - start >= 360) return (0, 360);
        start = (float)((start < 0 ? 360 - -(double)start % 360 : start) % 360);
        end = (float)(start + (end < start ? 360 - (double)(start - end) % 360 : end - start) % 360);
        return start == end ? null : (start, end);
    }

    private static double Cos(float degrees) => Math.Cos(degrees * Math.PI / 180.0);
    private static double Sin(float degrees) => Math.Sin(degrees * Math.PI / 180.0);

    public void Pie(double x0, double y0, double x1, double y1, double start, double end, Rgba fill)
    {
        if (Angles((float)start, (float)end) is not var (from, to)) return;
        if (from + 360 == to)
        {
            Ellipse(x0, y0, x1, y1, fill);
            return;
        }
        int left = (int)x0, top = (int)y0, a = (int)x1 - left, b = (int)y1 - top;
        if (a < 0 || b < 0) return;
        double xl = a * Cos(from), xr = a * Cos(to), yl = b * Sin(from), yr = b * Sin(to);
        Cut cut = new Both(new Half(-yl, xl, 0), new Half(yr, -xr, 0), to - from < 180);
        if (to - from < 90) cut = new Both(cut, new Half((xl + xr) / 2.0, (yl + yr) / 2.0, 0), true);      // no spikes
        Slice(left, top, a, b, a + b, cut, fill);
    }

    public void Arc(double x0, double y0, double x1, double y1, double start, double end, Rgba ink, int thick)
    {
        if (Angles((float)start, (float)end) is not var (from, to)) return;
        if (from + 360 == to)
        {
            Ellipse(x0, y0, x1, y1, null, ink, thick);
            return;
        }
        int left = (int)x0, top = (int)y0, a = (int)x1 - left, b = (int)y1 - top;
        if (a < 0 || b < 0) return;
        if (ArcCut(a, b, from, to) is { } cut) Slice(left, top, a, b, thick, cut, ink);
        else Ellipse(x0, y0, x1, y1, null, ink, thick);
    }

    /// <summary>An arc's ends are cut square to the curve.</summary>
    private static Cut? ArcCut(int a, int b, float from, float to)
    {
        if (a < b) return ArcCut(b, a, 90 - to, 90 - from)?.Turned();
        if (Angles(from, to) is not var (start, end)) return null;
        if (end == start + 360) return null;
        var left = new Half(-a * Sin(start), b * Cos(start), (a * a - b * b) * Math.Sin(start * Math.PI / 90.0) / 2.0);
        var right = new Half(a * Sin(end), -b * Cos(end), (b * b - a * a) * Math.Sin(end * Math.PI / 90.0) / 2.0);
        bool all = end - start < 180;
        if (start % 180 == 0 || end % 180 == 0) return new Both(left, right, all);
        if (((int)(start / 180) + (int)(end / 180)) % 2 == 1)
            return new Both(new Both(new Half(0, (int)(start / 180) % 2 == 0 ? 1 : -1, 0), left, true),
                            new Both(new Half(0, (int)(end / 180) % 2 == 0 ? 1 : -1, 0), right, true), false);
        return new Both(new Both(left, right, all), new Half(0, end is < 180 or > 540 ? 1 : -1, 0), all);
    }

    /// <param name="corners">which corners are round: top left, top right, bottom right, bottom left; all when left out</param>
    public void RoundedRectangle(double left, double top, double right, double bottom, double radius, Rgba? fill, Rgba? outline = null, int thick = 1,
        (bool TopLeft, bool TopRight, bool BottomRight, bool BottomLeft)? corners = null)
    {
        static int Near(double v) => (int)Math.Round(v, MidpointRounding.ToEven);
        var c = corners ?? (true, true, true, true);
        bool every = c == (true, true, true, true), any = c != (false, false, false, false);
        double d = Math.Min(Math.Min(right - left, bottom - top), radius * 2);
        int x0 = Near(left), y0 = Near(top), x1 = Near(right), y1 = Near(bottom);
        bool fullX = false, fullY = false;
        if (every)
        {
            if (fullX = d >= x1 - x0 - 1) d = x1 - x0;
            if (fullY = d >= y1 - y0 - 1) d = y1 - y0;
            if (fullX && fullY)
            {
                Ellipse(left, top, right, bottom, fill, outline, thick);
                return;
            }
        }
        if (d == 0 || !any)
        {
            Rectangle(left, top, right, bottom, fill, outline, thick);
            return;
        }
        int r = (int)Math.Floor(d / 2);

        void Corners(Action<double, double, double, double, int, int> draw)
        {
            if (fullX)
            {
                draw(x0, y0, x0 + d, y0 + d, 180, 360);
                draw(x0, y1 - d, x0 + d, y1, 0, 180);
                return;
            }
            if (fullY)
            {
                draw(x0, y0, x0 + d, y0 + d, 90, 270);
                draw(x1 - d, y0, x1, y0 + d, 270, 90);
                return;
            }
            if (c.TopLeft) draw(x0, y0, x0 + d, y0 + d, 180, 270);
            if (c.TopRight) draw(x1 - d, y0, x1, y0 + d, 270, 360);
            if (c.BottomRight) draw(x1 - d, y1 - d, x1, y1, 0, 90);
            if (c.BottomLeft) draw(x0, y1 - d, x0 + d, y1, 90, 180);
        }
        int In(bool round) => round ? r + 1 : 0;

        if (fill is { } f)
        {
            Corners((a, b, e, g, from, to) => Pie(a, b, e, g, from, to, f));
            if (fullX) Rectangle(x0, y0 + r + 1, x1, y1 - r - 1, f);
            else if (x1 - r - 1 >= x0 + r + 1) Rectangle(x0 + r + 1, y0, x1 - r - 1, y1, f);
            if (!fullX && !fullY)
            {
                Rectangle(x0, y0 + In(c.TopLeft), x0 + r, y1 - In(c.BottomLeft), f);
                Rectangle(x1 - r, y0 + In(c.TopRight), x1, y1 - In(c.BottomRight), f);
            }
        }
        if (outline is not { } ink || outline == fill || thick == 0) return;
        Corners((a, b, e, g, from, to) => Arc(a, b, e, g, from, to, ink, thick));
        if (!fullX)
        {
            Rectangle(x0 + In(c.TopLeft), y0, x1 - In(c.TopRight), y0 + thick - 1, ink);
            Rectangle(x0 + In(c.BottomLeft), y1 - thick + 1, x1 - In(c.BottomRight), y1, ink);
        }
        if (!fullY)
        {
            Rectangle(x0, y0 + In(c.TopLeft), x0 + thick - 1, y1 - In(c.BottomLeft), ink);
            Rectangle(x1 - thick + 1, y0 + In(c.TopRight), x1, y1 - In(c.BottomRight), ink);
        }
    }
}
