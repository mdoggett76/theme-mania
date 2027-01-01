using ThemeMania.Builder.Drawing;
using Point = (double X, double Y);

namespace ThemeMania.Builder.Art;

public enum ButtonState { Normal, Hover, Pressed }

/// <summary>
/// A theme's Start emblem: on the Start button, the big logo, the skin's loading picture, and the browser themes' icon.
/// The theme's START_EMBLEM names it; Drawings says which there are. All measures are in units of the emblem's radius.
/// </summary>
public sealed partial class Emblems(Palette p)
{
    private static readonly Rgba White = Rgba.White;
    private static readonly Rgb PureWhite = Rgb.White;

    private delegate void Drawing(Canvas c, double cx, double cy, double r, ButtonState state, double ring);

    /// <summary>The names a theme's START_EMBLEM can have. Another name, or none, is the hexagon.</summary>
    private Drawing Named(string name) => name switch
    {
        "coral" => Coral, "leaf" => Leaf, "patch" => Patch, "volcano" => Volcano, "crystal" => Crystal, "owl" => Owl,
        "helm" => Helm, "plane" => Plane, "aurora" => Aurora,
        "bigtop" => BigTop, "eclipse" => Eclipse, "sauropod" => Sauropod, "bolt" => Bolt, "peak" => Peak,
        _ => Hexagon,
    };

    /// <param name="ring">how thick the emblem's ring or dark edge is</param>
    public void Draw(Canvas c, double cx, double cy, double r, ButtonState state, double ring) => Named(p.StartEmblem)(c, cx, cy, r, state, ring);

    // ---------------------------------------------------------------- shared
    private static T By<T>(ButtonState state, T normal, T hover, T pressed) => state switch { ButtonState.Hover => hover, ButtonState.Pressed => pressed, _ => normal };

    private static double Radians(double degrees) => degrees * (Math.PI / 180);

    private static (double, double, double, double) Around(double cx, double cy, double s) => (cx - s, cy - s, cx + s, cy + s);

    public static Point[] HexagonPoints(double cx, double cy, double r) =>
        [.. Enumerable.Range(0, 6).Select(i => (cx + r * Math.Cos(Radians(60 * i - 90)), cy + r * Math.Sin(Radians(60 * i - 90))))];

    private static Point[] Turned(IEnumerable<Point> points, double cx, double cy, double degrees)
    {
        double ca = Math.Cos(Radians(degrees)), sa = Math.Sin(Radians(degrees));
        return [.. points.Select(q => (cx + (q.X - cx) * ca - (q.Y - cy) * sa, cy + (q.X - cx) * sa + (q.Y - cy) * ca))];
    }

    private static Point[] Placed(IEnumerable<Point> points, double cx, double cy, double s) => [.. points.Select(q => (cx + q.X * s, cy + q.Y * s))];

    // ---------------------------------------------------------------- the emblems
    /// <summary>A hexagon ring in the signature gradient with a bright chevron in it.</summary>
    public void Hexagon(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.Green, p.GradEnd), (p.GreenHi, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        c.Shape(m => m.Polygon(HexagonPoints(cx, cy, r), outline: White, width: ring), from, to, Way.Slant, sharp: 3.5, box: Around(cx, cy, r));
        double k = r * 0.5;
        c.Polygon([(cx - k, cy + k * 0.55), (cx, cy - k * 0.8), (cx + k, cy + k * 0.55), (cx, cy + k * 0.05)], p.Text.With(255));
    }

    // branching coral: from, to, width: the trunk first, then branches, then twigs
    private static readonly (Point From, Point To, double Width)[] CoralBranches =
    [
        ((0.0, 0.78), (0.0, 0.34), 0.38),
        ((0.0, 0.42), (-0.46, -0.06), 0.27), ((0.0, 0.42), (0.46, 0.0), 0.27), ((0.0, 0.36), (0.04, -0.36), 0.26),
        ((-0.46, -0.06), (-0.86, -0.36), 0.19), ((-0.46, -0.06), (-0.5, -0.62), 0.19),
        ((0.46, 0.0), (0.86, -0.28), 0.19), ((0.46, 0.0), (0.56, -0.56), 0.19),
        ((0.04, -0.36), (-0.18, -0.84), 0.18), ((0.04, -0.36), (0.26, -0.86), 0.18),
        ((-0.86, -0.36), (-0.94, -0.7), 0.15), ((0.86, -0.28), (0.96, -0.62), 0.15),
        ((-0.5, -0.62), (-0.66, -0.92), 0.14), ((0.56, -0.56), (0.66, -0.88), 0.14),
    ];
    private static readonly Point[] CoralTips = [(-0.94, -0.7), (-0.66, -0.92), (-0.5, -0.62), (-0.18, -0.84), (0.26, -0.86), (0.66, -0.88), (0.56, -0.56), (0.96, -0.62)];

    /// <summary>A piece of branching coral, deep coral at the base to pale tips.</summary>
    private void Coral(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (low, tip) = By(state, (p.Red, p.RedHi), (p.Red, new Rgb(255, 186, 168)), (p.RedLo, p.Red));
        double s = r * 1.05;
        void Shape(Canvas m, double grow)
        {
            foreach (var (from, to, w) in CoralBranches)
            {
                m.Line(Placed([from, to], cx, cy, s), White, w * s + grow);
                foreach (var (x, y) in new[] { from, to }) m.Disc(cx + x * s, cy + y * s, (w * s + grow) / 2, White);      // rounded joints
            }
            foreach (var (x, y) in CoralTips) m.Disc(cx + x * s, cy + y * s, 0.11 * s + grow / 2, White);                  // swollen polyp tips
        }
        void Rock(Canvas m) => m.Ellipse(cx - 0.62 * s, cy + 0.62 * s, cx + 0.62 * s, cy + 0.98 * s, White);
        c.Shape(m => { Shape(m, ring * 0.9); Rock(m); }, new(6, 10, 16), new(6, 10, 16), Way.Down, 150);                   // soft dark outline
        c.Shape(Rock, p.Bg4, p.Bg2, Way.Down, box: (cx - s, cy + 0.6 * s, cx + s, cy + s));                                // the rock it grows on
        c.Shape(m => Shape(m, 0), tip, low, Way.Down, sharp: 1.2, box: (cx - s, cy - s * 1.05, cx + s, cy + s * 1.05));
        foreach (var (x, y) in CoralTips)                                                                                  // a lit dot on each tip
        {
            double k = 0.045 * s;
            c.Ellipse(cx + x * s - k * 1.3, cy + y * s - k * 1.6, cx + x * s + k * 0.7, cy + y * s - k * 0.2, new Rgba(255, 236, 228, 200));
        }
    }

    /// <summary>A tropical leaf: broad blade, sunlit tip to deep emerald base, pale midrib and veins.</summary>
    private void Leaf(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (tip, low) = By(state, (p.GreenHi, p.GradEnd), (new Rgb(226, 255, 170), p.GradEndHi), (p.Green, p.GradEndLo));
        const double Tilt = -38;
        const int N = 40;
        double s = r * 1.02;
        Point[] right = [.. Enumerable.Range(0, N + 1).Select(i => i / (double)N).Select(t =>
            (cx + s * 0.62 * Math.Pow(Math.Sin(Math.PI * t), 0.85) * (1 - 0.25 * t), cy + s * (0.78 - 1.66 * t)))];
        var left = right[1..^1].Reverse().Select(q => (2 * cx - q.X, q.Y));
        var blade = Turned(right.Concat(left), cx, cy, Tilt);
        var stem = Turned([(cx, cy + s * 0.74), (cx, cy + s * 1.02)], cx, cy, Tilt);
        var rib = Turned([(cx, cy + s * 0.74), (cx, cy - s * 0.80)], cx, cy, Tilt);
        void Shape(Canvas m, double grow)
        {
            m.Polygon(blade, White, White, 1 + grow);
            m.Line(stem, White, s * 0.11 + grow);
        }
        c.Shape(m => Shape(m, ring * 1.6), new(4, 10, 5), new(4, 10, 5), Way.Down, 160);                                   // soft dark outline
        c.Shape(m => Shape(m, 0), tip, low, Way.Slant, sharp: 1.3, box: Around(cx, cy, s));
        var vein = new Rgba(Math.Min(255, tip.R + 70), Math.Min(255, tip.G + 70), Math.Min(255, tip.B + 70), 150);
        c.Line(rib, vein, Math.Max(1.0, s * 0.055));
        foreach (double t in new[] { 0.22, 0.42, 0.62 })                                                                   // paired side veins
        {
            double y = cy + s * (0.78 - 1.66 * t), half = s * 0.62 * Math.Pow(Math.Sin(Math.PI * t), 0.85) * (1 - 0.25 * t) * 0.78;
            foreach (int side in new[] { -1, 1 })
                c.Line(Turned([(cx, y), (cx + side * half, y - s * 0.2)], cx, cy, Tilt), vein, Math.Max(0.8, s * 0.035));
        }
    }

    /// <summary>The outline of where two discs overlap: points of each circle that lie inside the other, by angle.</summary>
    private static Point[] Overlap(Point first, double r1, Point second, double r2)
    {
        const int N = 90;
        var points = new List<Point>();
        foreach (var (a, ar, b, br) in new[] { (first, r1, second, r2), (second, r2, first, r1) })
            for (int i = 0; i < N; i++)
            {
                double t = 2 * Math.PI * i / N, x = a.X + ar * Math.Cos(t), y = a.Y + ar * Math.Sin(t);
                if ((x - b.X) * (x - b.X) + (y - b.Y) * (y - b.Y) <= br * br * 1.0001) points.Add((x, y));
            }
        double mx = points.Sum(q => q.X) / points.Count, my = points.Sum(q => q.Y) / points.Count;
        return [.. points.OrderBy(q => Math.Atan2(q.Y - my, q.X - mx))];
    }

    /// <summary>A mission patch: a ring, Earth's curve below, an orbit arc and a station.</summary>
    private void Patch(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.Green, p.GradEnd), (PureWhite, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        double s = r * 1.0;
        c.Ellipse(cx - s, cy - s, cx + s, cy + s, p.Bg0.With(240));
        var earth = Overlap((cx, cy), s * 0.96, (cx, cy + s * 1.75), s * 1.25);
        c.Shape(m => m.Polygon(earth, White), new(92, 104, 120), new(34, 38, 46), Way.Down, box: (cx - s, cy + s * 0.45, cx + s, cy + s));
        Point[] arc = [.. Enumerable.Range(0, 31).Select(i => Radians(195 + 5 * i)).Select(a => (cx + s * 0.86 * Math.Cos(a), cy + s * 0.08 + s * 0.3 * Math.Sin(a)))];
        c.Shape(m => m.Line(arc, White, Math.Max(1.0, s * 0.06)), from, to, Way.Across, 240);                              // orbit arc
        double ty = cy - s * 0.06;                                                                                         // the station
        c.Line([(cx - s * 0.66, ty), (cx + s * 0.66, ty)], p.Text.With(255), Math.Max(1.0, s * 0.05));
        foreach (int side in new[] { -1, 1 })
            foreach (double k in new[] { 0.36, 0.58 })
            {
                double x = cx + side * s * k;
                c.RoundRect(x - s * 0.075, ty - s * 0.2, x + s * 0.075, ty + s * 0.2, Math.Max(0.4, s * 0.015), to.With(255));
            }
        c.RoundRect(cx - s * 0.14, ty - s * 0.12, cx + s * 0.14, ty + s * 0.12, s * 0.05, p.Text.With(255));
        c.Ellipse(cx - s * 0.04, ty - s * 0.04, cx + s * 0.04, ty + s * 0.04, to.With(255));
        foreach (var (x, y, k) in new[] { (-0.5, -0.55, 0.04), (0.46, -0.6, 0.033), (0.12, -0.76, 0.028) })                // stars
            c.Ellipse(cx + x * s - k * s, cy + y * s - k * s, cx + x * s + k * s, cy + y * s + k * s, p.Text.With(230));
        c.Shape(m => m.Ellipse(cx - s, cy - s, cx + s, cy + s, outline: White, width: ring * 1.25), from, to, Way.Slant, sharp: 2.5, box: Around(cx, cy, s));
    }

    /// <summary>A volcano: a basalt cone with a glowing crater, a lava fountain and lava running down its flanks.</summary>
    private void Volcano(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (hot, mid) = By(state, (p.GreenHi, p.Green), (new Rgb(255, 236, 170), p.GreenHi), (p.Green, p.GradEndLo));
        double s = r * 1.04, top = cy - s * 0.12, foot = cy + s * 0.86;
        Point[] cone = [(cx - s * 0.98, foot), (cx - s * 0.22, top), (cx - s * 0.1, top + s * 0.05), (cx + s * 0.1, top + s * 0.05), (cx + s * 0.22, top), (cx + s * 0.98, foot)];
        c.Shape(m => m.Polygon(cone, White, White, ring * 1.6), new(6, 4, 3), new(6, 4, 3), Way.Down, 170);                // soft dark outline
        c.Shape(m => m.Polygon(cone, White), new(122, 62, 40), p.Bg1, Way.Down, sharp: 0.6, box: (cx - s, top, cx + s, foot));      // lit from the crater
        c.Shape(m => m.Ellipse(cx - s * 0.3, top - s * 0.16, cx + s * 0.3, top + s * 0.12, White), mid, p.GradEnd, Way.Down, 45,
            box: (cx - s, top - s * 0.3, cx + s, top + s * 0.3));                                                          // crater glow
        Point[] left = [(-0.12, 0.0), (-0.2, 0.22), (-0.34, 0.4), (-0.42, 0.62), (-0.58, 0.95)], right = [(0.1, 0.0), (0.16, 0.2), (0.3, 0.42), (0.34, 0.66), (0.46, 0.95)];
        foreach (var (river, w) in new[] { (left, 0.075), (right, 0.06) })
        {
            Point[] line = [.. river.Select(q => (cx + q.X * s, top + q.Y * (foot - top)))];
            c.Shape(m => m.Line(line, White, w * s), hot, p.GradEnd, Way.Down, box: (cx - s, top, cx + s, foot));
        }
        c.Shape(m => m.Polygon([(cx - s * 0.16, top + s * 0.02), (cx, top - s * 0.06), (cx + s * 0.16, top + s * 0.02), (cx, top + s * 0.07)], White),
            new(255, 250, 220), hot, Way.Down);                                                                            // crater
        c.Shape(m => m.Polygon([(cx - s * 0.08, top), (cx - s * 0.03, cy - s * 0.62), (cx + s * 0.03, cy - s * 0.62), (cx + s * 0.08, top)], White),
            new(255, 236, 170), mid, Way.Down);                                                                            // jet
        foreach (var (x, y, k) in new[] { (0.0, -0.36, 0.1), (-0.16, -0.62, 0.075), (0.15, -0.58, 0.07), (-0.05, -0.86, 0.06), (0.3, -0.8, 0.05),
                                          (-0.34, -0.8, 0.045), (0.1, -1.0, 0.04) })                                       // lava bombs
            c.Shape(m => m.Ellipse(cx + (x - k) * s, cy + (y - k) * s, cx + (x + k) * s, cy + (y + k) * s, White), new(255, 240, 190), mid, Way.Down);
    }

    /// <summary>An ice crystal: six arms with side branches around a hexagonal core.</summary>
    private void Crystal(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.GreenHi, p.GradEnd), (PureWhite, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        double s = r * 1.02;
        void Shape(Canvas m, double grow)
        {
            double w = s * 0.12 + grow;
            for (int i = 0; i < 6; i++)
            {
                double a = Radians(60 * i - 90), ux = Math.Cos(a), uy = Math.Sin(a);
                m.Line([(cx, cy), (cx + ux * s * 0.98, cy + uy * s * 0.98)], White, w);
                foreach (var (t, length) in new[] { (0.5, 0.3), (0.76, 0.2) })                                             // side branches
                {
                    double bx = cx + ux * s * t, by = cy + uy * s * t;
                    foreach (int side in new[] { -1, 1 })
                    {
                        double b = a + side * Radians(60);
                        m.Line([(bx, by), (bx + Math.Cos(b) * s * length, by + Math.Sin(b) * s * length)], White, w * 0.78);
                    }
                }
            }
            m.Polygon(HexagonPoints(cx, cy, s * 0.26 + grow / 2), White);
        }
        c.Shape(m => Shape(m, ring * 1.4), new(3, 8, 16), new(3, 8, 16), Way.Down, 170);                                   // soft dark outline
        c.Shape(m => Shape(m, 0), from, to, Way.Slant, sharp: 1.4, box: Around(cx, cy, s));
        c.Polygon(HexagonPoints(cx, cy, s * 0.13), p.Bg1.With(235));                                                       // hollow centre
        c.Polygon(HexagonPoints(cx, cy, s * 0.06), PureWhite.With(230));
    }

    // an owl's head, one side of it, from the top to the chin
    private static readonly Point[] OwlHalf =
        [(0.0, -0.5), (0.3, -0.5), (0.56, -0.62), (0.8, -0.86), (0.86, -0.58), (0.9, -0.3), (0.94, 0.0), (0.9, 0.3), (0.76, 0.56), (0.5, 0.78), (0.22, 0.9), (0.0, 0.96)];

    /// <summary>An owl's face: ear tufts, a heart-shaped face, two big glowing eyes and a small beak.</summary>
    private void Owl(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (top, bottom) = By(state, (p.Green, p.GradEnd), (p.GreenHi, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        var eye = By(state, new Rgb(255, 222, 120), new(255, 246, 190), new(255, 196, 90));
        double s = r * 1.02;
        Point[] head = [.. OwlHalf.Select(q => (cx + q.X * s, cy + q.Y * s)), .. OwlHalf[1..^1].Reverse().Select(q => (cx - q.X * s, cy + q.Y * s))];
        void Shape(Canvas m, double grow) => m.Polygon(head, White, White, 1 + grow);
        c.Shape(m => Shape(m, ring * 1.6), new(4, 3, 10), new(4, 3, 10), Way.Down, 170);                                   // soft dark outline
        c.Shape(m => Shape(m, 0), top, bottom, Way.Down, sharp: 1.2, box: Around(cx, cy, s));
        foreach (int side in new[] { -1, 1 })                                                                              // around the eyes
        {
            double ex = cx + side * s * 0.36;
            c.Ellipse(ex - s * 0.4, cy - s * 0.38, ex + s * 0.4, cy + s * 0.42, p.Bg0.With(150));
        }
        foreach (int side in new[] { -1, 1 })                                                                              // glowing eyes
        {
            double ex = cx + side * s * 0.36, ey = cy + s * 0.02;
            c.Ellipse(ex - s * 0.27, ey - s * 0.27, ex + s * 0.27, ey + s * 0.27, eye.With(60));
            c.Shape(m => m.Ellipse(ex - s * 0.21, ey - s * 0.21, ex + s * 0.21, ey + s * 0.21, White), new(255, 252, 230), eye, Way.Down);
            c.Ellipse(ex - s * 0.09, ey - s * 0.11, ex + s * 0.09, ey + s * 0.11, new Rgba(8, 4, 16, 255));                // pupil
            c.Ellipse(ex - s * 0.06, ey - s * 0.1, ex - s * 0.01, ey - s * 0.05, PureWhite.With(220));
        }
        foreach (int side in new[] { -1, 1 })                                                                              // stern brows
            c.Line([(cx, cy - s * 0.14), (cx + side * s * 0.3, cy - s * 0.34), (cx + side * s * 0.66, cy - s * 0.3)], p.Bg0.With(230), Math.Max(1.0, s * 0.08));
        c.Polygon([(cx - s * 0.1, cy + s * 0.22), (cx + s * 0.1, cy + s * 0.22), (cx, cy + s * 0.48)], eye.With(230));     // beak
    }

    /// <summary>A ship's wheel: a rim with eight spokes ending in turned handles, and a hub.</summary>
    private void Helm(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.Green, p.GradEnd), (p.GreenHi, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        double s = r * 1.02, rim = s * 0.56;
        void Shape(Canvas m, double grow)
        {
            for (int i = 0; i < 8; i++)
            {
                double a = Radians(45 * i), ux = Math.Cos(a), uy = Math.Sin(a);
                m.Line([(cx + ux * s * 0.16, cy + uy * s * 0.16), (cx + ux * s * 0.62, cy + uy * s * 0.62)], White, s * 0.1 + grow);       // spoke
                m.Line([(cx + ux * s * 0.6, cy + uy * s * 0.6), (cx + ux * s * 0.86, cy + uy * s * 0.86)], White, s * 0.15 + grow);        // handle
                m.Disc(cx + ux * s * 0.9, cy + uy * s * 0.9, s * 0.095 + grow / 2, White);                                                 // its round end
            }
            m.Ellipse(cx - rim, cy - rim, cx + rim, cy + rim, outline: White, width: s * 0.15 + grow);
            m.Disc(cx, cy, s * 0.24 + grow / 2, White);                                                                    // hub
        }
        c.Shape(m => Shape(m, ring * 1.4), new(2, 8, 14), new(2, 8, 14), Way.Down, 170);                                   // soft dark outline
        c.Shape(m => Shape(m, 0), from, to, Way.Slant, sharp: 1.5, box: Around(cx, cy, s));
        c.Ellipse(cx - s * 0.1, cy - s * 0.1, cx + s * 0.1, cy + s * 0.1, p.Bg1.With(230));
    }

    // a jet from above, one side of it, from the nose to the tail
    private static readonly Point[] PlaneHalf =
        [(0.0, -0.98), (0.07, -0.82), (0.09, -0.3), (0.86, 0.12), (0.86, 0.26), (0.09, 0.08), (0.07, 0.58), (0.34, 0.8), (0.34, 0.92), (0.05, 0.84), (0.0, 0.9)];

    /// <summary>A jet seen from above, climbing to the upper right with a fading contrail.</summary>
    private void Plane(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.Green, p.GradEnd), (p.GreenHi, PureWhite), (p.GreenLo, p.GradEndLo));
        double s = r * 1.0;
        var body = PlaneHalf.Select(q => (X: q.X * 0.92, Y: q.Y * 0.92)).Concat(PlaneHalf[1..^1].Reverse().Select(q => (X: -q.X * 0.92, Y: q.Y * 0.92)));
        var plane = Turned(Placed(body, cx, cy, s), cx, cy, 45);
        void Shape(Canvas m, double grow) => m.Polygon(plane, White, White, 1 + grow);
        foreach (double off in new[] { -0.1, 0.1 })                                                                        // contrails
        {
            var trail = Turned([(cx + off * s, cy + s * 0.95), (cx + off * s, cy + s * 1.7)], cx, cy, 45);
            c.Shape(m => m.Line(trail, White, s * 0.07), PureWhite, p.Bg1, Way.Slant, 150, box: (cx - s * 1.2, cy - s * 0.2, cx + s * 0.2, cy + s * 1.2));
        }
        c.Shape(m => Shape(m, ring * 1.6), new(4, 8, 14), new(4, 8, 14), Way.Down, 170);                                   // soft dark outline
        c.Shape(m => Shape(m, 0), from, to, Way.Slant, sharp: 1.2, box: Around(cx, cy, s));
        c.Line(Turned([(cx - s * 0.03, cy - s * 0.62), (cx + s * 0.03, cy - s * 0.62)], cx, cy, 45), p.Bg2.With(200), Math.Max(1.0, s * 0.07));     // cockpit
    }

    /// <summary>The northern lights: two flowing ribbons of light with faint rays above, over slim pine trees and a few stars.</summary>
    private void Aurora(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (high, low) = By(state, (p.Green, p.GradEnd), (p.GreenHi, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        const int N = 40;
        double s = r * 1.02;
        Point[] Ribbon(double y0, double swing, double phase, double tilt) => [.. Enumerable.Range(0, N + 1).Select(i =>
            (cx + s * (-0.95 + 1.9 * i / N), cy + s * (y0 + tilt * (i / (double)N - 0.5) + swing * Math.Sin(2 * Math.PI * 1.15 * i / N + phase))))];
        var bands = new[] { (Ribbon(-0.2, 0.16, 0.4, -0.5), 0.28, p.RedHi), (Ribbon(0.24, 0.12, 2.2, -0.3), 0.18, low) };
        foreach (var (path, w, top) in bands)                                                                              // faint rays above each
        {
            Point[] up = [.. path.Select(q => (q.X, q.Y - s * 0.24))];
            c.Shape(m => m.Line(up, White, s * w * 1.3), top, high, Way.Across, 60, box: Around(cx, cy, s));
        }
        foreach (var (path, w, top) in bands)
        {
            c.Shape(m => m.Line(path, White, s * w + ring * 1.6), new(2, 8, 8), new(2, 8, 8), Way.Down, 110);              // soft dark outline
            c.Shape(m => m.Line(path, White, s * w), high, top, Way.Across, sharp: 1.2, box: Around(cx, cy, s));
        }
        foreach (var (x, y) in new[] { (-0.7, -0.84), (0.25, -0.9), (0.8, -0.74) }) c.Disc(cx + x * s, cy + y * s, s * 0.04, PureWhite.With(230));   // stars
        var dark = new Rgba(2, 6, 6, 255);
        foreach (var (x, h) in new[] { (-0.82, 0.42), (-0.58, 0.62), (-0.34, 0.4), (-0.1, 0.52), (0.16, 0.72), (0.42, 0.46), (0.66, 0.58), (0.88, 0.38) })
        {
            double w = 0.11 + h * 0.06;                                                                                    // slim pines, 3 tiers
            for (int t = 0; t < 3; t++)
            {
                double y = 0.94 - h * t / 3.2;
                c.Polygon([(cx + (x - w * (1 - t * 0.22)) * s, cy + y * s), (cx + x * s, cy + (y - h * 0.5) * s), (cx + (x + w * (1 - t * 0.22)) * s, cy + y * s)], dark, dark, 0.8);
            }
        }
        c.Rect(cx - s, cy + s * 0.9, cx + s, cy + s * 0.98, dark);                                                         // ground line
    }
}
