using ThemeMania.Builder.Drawing;
using Point = (double X, double Y);

namespace ThemeMania.Builder.Art;

/// <summary>The emblems of Carnival, Eclipse, Jurassic, Lightning and Mountains.</summary>
public sealed partial class Emblems
{
    /// <summary>A striped big top with a pennant: five swooping roof panels with a scalloped valance, and striped walls with a doorway.</summary>
    private void BigTop(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        const int N = 5;                                                       // roof panels
        const double Top = -0.5, Eave = 0.2, Foot = 0.9, Half = 0.98, Wall = 0.8;
        var (yellowHi, yellow, redHi, red) = By(state, (p.GreenHi, p.Green, p.GradEndHi, p.GradEnd), (new Rgb(255, 240, 176), p.GreenHi, p.GradEndHi, p.GradEnd),
            (p.Green, p.GreenLo, p.GradEnd, p.GradEndLo));
        double s = r * 1.04;
        double X(double x) => cx + x * s;
        double Y(double y) => cy + y * s;
        Point[] Seam(int k)                                                    // between two panels: steep at the top, flaring out to the eave
        {
            double xe = -Half + 2 * Half * k / N;
            return [.. Enumerable.Range(0, 9).Select(i => i / 8.0).Select(t => (X(xe * Math.Pow(t, 1.5)), Y(Top + (Eave - Top) * t)))];
        }
        Point[] roof = [.. Seam(0), .. Seam(N).Reverse()], walls = [(X(-Wall), Y(Eave)), (X(Wall), Y(Eave)), (X(Wall), Y(Foot)), (X(-Wall), Y(Foot))];
        Point[] pole = [(X(0), Y(Top + 0.02)), (X(0), Y(-1.0))], flag = [(X(0.02), Y(-1.0)), (X(0.52), Y(-0.86)), (X(0.02), Y(-0.7))];
        const double Scallop = 2 * Half / N / 2;                               // half the width of one panel at the eave
        double Middle(int k) => -Half + Scallop * (2 * k + 1);

        void Body(Canvas m, double grow)
        {
            m.Polygon(roof, White, White, 1 + grow);
            m.Polygon(walls, White, White, 1 + grow);
            m.Polygon(flag, White, White, 0.6 + grow);
            m.Line(pole, White, s * 0.05 + grow);
            for (int k = 0; k < N; k++)
                m.Ellipse(X(Middle(k) - Scallop) - grow / 2, Y(Eave - Scallop * 0.5) - grow / 2, X(Middle(k) + Scallop) + grow / 2, Y(Eave + Scallop * 0.5) + grow / 2, White);
        }
        c.Shape(m => Body(m, ring * 1.5), new(14, 5, 4), new(14, 5, 4), Way.Down, 175);                                    // soft dark outline

        for (int k = 0; k < N; k++)                                                                                        // walls: stripes swapped
        {
            double x0 = -Wall + 2 * Wall * k / N, x1 = -Wall + 2 * Wall * (k + 1) / N;
            var (top, low) = k % 2 == 0 ? (red, p.GradEndLo) : (yellow, p.GreenLo);
            c.Shape(m => m.Polygon([(X(x0), Y(Eave)), (X(x1), Y(Eave)), (X(x1), Y(Foot)), (X(x0), Y(Foot))], White), top, low, Way.Down, box: (cx - s, Y(Eave), cx + s, Y(Foot)));
        }
        const double Door = 2 * Wall / N / 2 * 0.86;
        var dark = p.Bg0.With(240);
        c.Polygon([(X(-Door), Y(Foot)), (X(-Door), Y(Eave + 0.36)), (X(Door), Y(Eave + 0.36)), (X(Door), Y(Foot))], dark);
        c.Ellipse(X(-Door), Y(Eave + 0.2), X(Door), Y(Eave + 0.52), dark);                                                 // its arched top

        for (int k = 0; k < N; k++)                                                                                        // roof panels and valance
        {
            var (high, low) = k % 2 == 0 ? (yellowHi, yellow) : (redHi, red);
            Point[] panel = [.. Seam(k), .. Seam(k + 1).Reverse()];
            double x = Middle(k);
            c.Shape(m =>
            {
                m.Polygon(panel, White);
                m.Ellipse(X(x - Scallop), Y(Eave - Scallop * 0.5), X(x + Scallop), Y(Eave + Scallop * 0.5), White);
            }, high, low, Way.Down, box: (cx - s, Y(Top), cx + s, Y(Eave + Scallop)));
        }
        c.Line(pole, p.Text.With(255), Math.Max(0.8, s * 0.045));
        c.Shape(m => m.Polygon(flag, White), redHi, red, Way.Across, box: (X(0), Y(-1.0), X(0.52), Y(-0.7)));              // pennant
        c.Disc(X(0), Y(Top), s * 0.07, p.Text.With(255));                                                                  // where the panels meet
    }

    // the corona's streamers: angle, length beyond the Moon's edge, half width in degrees; the two long ones lie along one axis
    private static readonly (double Angle, double Length, double Half)[] Streamers =
        [(-20, 0.46, 18), (160, 0.46, 18), (35, 0.34, 15), (215, 0.30, 15), (100, 0.30, 14), (280, 0.30, 14),
         (68, 0.2, 11), (248, 0.2, 11), (-58, 0.24, 12), (128, 0.22, 11), (190, 0.18, 10), (6, 0.18, 10)];

    /// <summary>The Moon's black disc in front of the Sun, with the corona around it and the diamond ring's bead of sunlight.</summary>
    private void Eclipse(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        const double Moon = 0.60;
        double bead = Radians(222);                                            // where the bead sits on the Moon's edge: upper left
        var (hot, warm) = By(state, (p.GreenHi, p.GradEnd), (new Rgb(255, 250, 226), p.GradEndHi), (p.Green, p.GradEndLo));
        var inner = By(state, p.GreenHi, new Rgb(255, 252, 236), p.GreenLo);
        var light = By(state, new Rgb(255, 255, 246), new Rgb(255, 255, 246), p.GreenHi);
        double s = r * 1.0;
        var box = Around(cx, cy, s * 1.05);
        void Disc(Canvas m, double k) => m.Ellipse(cx - k * s, cy - k * s, cx + k * s, cy + k * s, White);
        void Rays(Canvas m, double grow)
        {
            foreach (var (angle, length, half) in Streamers)
            {
                double a0 = Radians(angle - half), a1 = Radians(angle + half), am = Radians(angle), k0 = Moon * 0.96, k1 = Moon + length + grow;
                m.Polygon([(cx + k0 * s * Math.Cos(a0), cy + k0 * s * Math.Sin(a0)), (cx + k1 * s * Math.Cos(am), cy + k1 * s * Math.Sin(am)),
                           (cx + k0 * s * Math.Cos(a1), cy + k0 * s * Math.Sin(a1))], White);
            }
        }
        c.Shape(m => { Rays(m, 0.06); Disc(m, Moon + 0.16); }, new(10, 5, 2), new(10, 5, 2), Way.Down, 120);               // dark edge
        c.Shape(m => Disc(m, Moon + 0.4), hot, warm, Way.Slant, 38, box: box);                                             // soft corona glow,
        c.Shape(m => Disc(m, Moon + 0.24), hot, warm, Way.Slant, 70, box: box);                                            // brighter near the Moon
        c.Shape(m => Rays(m, 0), hot, warm, Way.Slant, 235, 1.2, box);
        c.Shape(m => Disc(m, Moon + 0.1), inner, hot, Way.Slant, box: box);                                                // bright inner ring
        c.Shape(m => Disc(m, Moon), new(16, 11, 8), new(2, 2, 3), Way.Slant, box: box);
        double bx = cx + (Moon + 0.05) * s * Math.Cos(bead), by = cy + (Moon + 0.05) * s * Math.Sin(bead);
        c.Shape(m => m.Disc(bx, by, 0.3 * s, White), hot, hot, Way.Down, 80);                                              // the bead's glow
        c.Shape(m =>
        {
            m.Disc(bx, by, 0.17 * s, White);
            foreach (double a in new[] { 0, Math.PI / 2, Math.PI, -Math.PI / 2 })                                          // a four-point sparkle
            {
                double ux = Math.Cos(a), uy = Math.Sin(a), px = -uy * 0.07 * s, py = ux * 0.07 * s;
                m.Polygon([(bx + px, by + py), (bx + ux * 0.46 * s, by + uy * 0.46 * s), (bx - px, by - py)], White);
            }
        }, light, light, Way.Down);
    }

    // a sauropod's back line from the tail's tip to the head: x, y, half the thickness there
    private static readonly double[][] Spine =
        [[-1.0, 0.56, 0.015], [-0.86, 0.5, 0.045], [-0.7, 0.4, 0.085], [-0.54, 0.3, 0.17], [-0.36, 0.25, 0.27], [-0.16, 0.24, 0.3], [0.02, 0.22, 0.27],
         [0.17, 0.12, 0.19], [0.29, -0.04, 0.125], [0.39, -0.24, 0.095], [0.47, -0.44, 0.08], [0.54, -0.62, 0.07], [0.62, -0.77, 0.065]];
    private static readonly (Point Hip, Point Foot, double Half)[] Legs =
        [((-0.45, 0.4), (-0.48, 0.92), 0.1), ((-0.31, 0.44), (-0.3, 0.87), 0.09), ((0.06, 0.38), (0.05, 0.87), 0.085), ((0.18, 0.3), (0.22, 0.92), 0.09)];

    /// <summary>A curve through points (Catmull-Rom), so that back and belly have no corners.</summary>
    private static List<double[]> Smooth(double[][] points)
    {
        const int Between = 6;
        var curve = new List<double[]>();
        for (int i = 0; i < points.Length - 1; i++)
        {
            var (q0, q1, q2, q3) = (points[Math.Max(0, i - 1)], points[i], points[i + 1], points[Math.Min(points.Length - 1, i + 2)]);
            for (int k = 0; k < Between; k++)
            {
                double t = k / (double)Between;
                curve.Add([.. Enumerable.Range(0, 3).Select(j => (a: q0[j], b: q1[j], c: q2[j], d: q3[j])).Select(v =>
                    0.5 * (2 * v.b + (v.c - v.a) * t + (2 * v.a - 5 * v.b + 4 * v.c - v.d) * t * t + (3 * v.b - v.a - 3 * v.c + v.d) * Math.Pow(t, 3)))]);
            }
        }
        curve.Add(points[^1]);
        return curve;
    }

    private static readonly Point[] SauropodOutline = Outline();

    private static Point[] Outline()
    {
        var (up, down) = (new List<Point>(), new List<Point>());
        var spine = Smooth(Spine);
        for (int i = 0; i < spine.Count; i++)
        {
            var (before, here, after) = (spine[Math.Max(0, i - 1)], spine[i], spine[Math.Min(spine.Count - 1, i + 1)]);
            double dx = after[0] - before[0], dy = after[1] - before[1], n = double.Hypot(dx, dy), nx = dy / n, ny = -dx / n, h = here[2];
            up.Add((here[0] + nx * h, here[1] + ny * h));
            down.Add((here[0] - nx * h, here[1] - ny * h));
        }
        return [.. up, .. Enumerable.Reverse(down)];
    }

    /// <summary>A long-necked sauropod in front of a low red sun.</summary>
    private void Sauropod(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (from, to) = By(state, (p.Green, p.GradEnd), (p.GreenHi, p.GradEndHi), (p.GreenLo, p.GradEndLo));
        var (sunTop, sunLow) = By(state, (p.Red, p.RedLo), (p.RedHi, p.Red), (p.RedLo, p.RedLo));
        double s = r * 1.04;
        double X(double x) => cx + x * s;
        double Y(double y) => cy + y * s;
        const double HeadX = 0.79, HeadY = -0.8, HeadW = 0.175, HeadH = 0.105, Sun = 0.6;
        var body = Placed(SauropodOutline, cx, cy, s);
        void Animal(Canvas m, double grow)
        {
            m.Polygon(body, White, White, 0.8 + grow);
            m.Ellipse(X(HeadX - HeadW) - grow / 2, Y(HeadY - HeadH) - grow / 2, X(HeadX + HeadW) + grow / 2, Y(HeadY + HeadH) + grow / 2, White);
            foreach (var (hip, foot, half) in Legs) m.Line(Placed([hip, foot], cx, cy, s), White, 2 * half * s + grow);
        }
        var (x0, y0, x1, y1) = (X(-0.14 - Sun), Y(-0.2 - Sun), X(-0.14 + Sun), Y(-0.2 + Sun));
        c.Shape(m => m.Ellipse(x0 - ring * 0.6, y0 - ring * 0.6, x1 + ring * 0.6, y1 + ring * 0.6, White), new(5, 8, 4), new(5, 8, 4), Way.Down, 150);
        c.Shape(m => m.Ellipse(x0, y0, x1, y1, White), sunTop, sunLow, Way.Down, box: (x0, y0, x1, y1));
        c.Shape(m => Animal(m, ring * 1.5), new(5, 8, 4), new(5, 8, 4), Way.Down, 190);                                    // soft dark outline
        c.Shape(m => Animal(m, 0), from, to, Way.Slant, sharp: 1.2, box: Around(cx, cy, s));
        c.Disc(X(0.83), Y(-0.83), Math.Max(0.5, s * 0.035), p.Bg0.With(235));                                              // eye
    }

    // the bolt: top slab, the kink, the long lower blade to the tip; and its bright core, thinner, a little up and left
    private static readonly Point[] BoltShape = [(0.16, -0.98), (-0.56, 0.14), (-0.08, 0.14), (-0.34, 1.02), (0.60, -0.20), (0.10, -0.20), (0.50, -0.98)];
    private static readonly Point[] BoltCore = [(0.22, -0.80), (-0.30, 0.04), (0.04, 0.04), (-0.14, 0.62), (0.36, -0.10), (-0.02, -0.10), (0.34, -0.80)];
    private static readonly (double X, double Y, double R)[] StormCloud = [(-0.62, -0.50, 0.30), (-0.22, -0.70, 0.38), (0.30, -0.66, 0.40), (0.70, -0.44, 0.28), (0.04, -0.42, 0.34)];

    /// <summary>A forked bolt of lightning striking out of a violet storm cloud.</summary>
    private void Bolt(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        var (top, low) = By(state, (p.GreenHi, p.Green), (new Rgb(255, 252, 214), p.GreenHi), (p.Green, p.GreenLo));
        var (cloudTop, cloudLow) = By(state, (p.GradEndHi, p.GradEnd), (p.RedHi, p.GradEndHi), (p.GradEnd, p.GradEndLo));
        double s = r * 1.04;
        void Cloud(Canvas m, double grow)
        {
            foreach (var (x, y, k) in StormCloud) m.Disc(cx + x * s, cy + y * s, k * s + grow / 2, White);
            m.RoundRect(cx - 0.84 * s - grow / 2, cy - 0.5 * s, cx + 0.9 * s + grow / 2, cy - 0.16 * s + grow / 2, 0.16 * s, White);
        }
        void Flash(Canvas m, double grow) => m.Polygon(Placed(BoltShape, cx, cy, s), White, White, 0.6 + grow);
        c.Shape(m => Cloud(m, ring * 1.2), new(5, 4, 18), new(5, 4, 18), Way.Down, 150);                                   // soft dark outline
        c.Shape(m => Cloud(m, 0), cloudTop, cloudLow, Way.Down, sharp: 1.1, box: (cx - s, cy - s * 1.1, cx + s, cy - s * 0.1));
        c.Shape(m => Flash(m, ring * 1.5), new(5, 4, 18), new(5, 4, 18), Way.Down, 190);                                   // the bolt's dark edge
        c.Shape(m => Flash(m, 0), top, low, Way.Down, sharp: 1.1, box: Around(cx, cy, s));
        c.Shape(m => m.Polygon(Placed(BoltCore, cx, cy, s), White), new(255, 255, 244), top, Way.Down, 170, box: (cx - s, cy - s, cx + s, cy + s * 0.7));
    }

    private static readonly Point Apex = (0.14, -0.98), Ridge = (0.30, 0.80);
    private static readonly Point[] LitFace = [Apex, (-0.86, 0.80), Ridge], ShadowFace = [Apex, Ridge, (1.0, 0.80)];
    private static readonly Point[] LitSnow = [Apex, (-0.33, -0.14), (-0.17, -0.27), (-0.07, 0.02), (0.07, -0.2), (0.2, 0.06), (0.19, -0.3)];
    private static readonly Point[] ShadowSnow = [Apex, (0.19, -0.3), (0.2, 0.06), (0.33, -0.2), (0.45, -0.02), (0.56, -0.24)];
    private static readonly Point[] Shoulder = [(-0.56, -0.2), (-1.0, 0.80), (-0.02, 0.80)];
    private static readonly Point[] ShoulderSnow = [(-0.56, -0.2), (-0.74, 0.2), (-0.62, 0.1), (-0.54, 0.26), (-0.44, 0.08), (-0.36, 0.2)];
    private static readonly (double X, double Y, double R)[] CloudSea = [(-0.72, 0.80, 0.26), (-0.3, 0.72, 0.30), (0.16, 0.80, 0.26), (0.56, 0.72, 0.30), (0.9, 0.82, 0.22)];

    /// <summary>A steep snow-capped peak with a lower one beside it, lit from the left, above a band of white cloud.</summary>
    private void Peak(Canvas c, double cx, double cy, double r, ButtonState state, double ring)
    {
        Rgb Tone(Rgb colour) => By(state, colour, Rgb.Mix(colour, PureWhite, 0.22), Rgb.Mix(colour, new(8, 14, 30), 0.26));
        double s = r * 1.0;
        void Clouds(Canvas m, double grow)
        {
            foreach (var (x, y, k) in CloudSea) m.Disc(cx + x * s, cy + y * s, k * s + grow / 2, White);
            m.RoundRect(cx - 0.98 * s - grow / 2, cy + 0.74 * s, cx + 1.1 * s + grow / 2, cy + 1.04 * s + grow / 2, 0.14 * s, White);
        }
        void Rock(Canvas m, double grow)
        {
            foreach (var face in new[] { LitFace, ShadowFace, Shoulder }) m.Polygon(Placed(face, cx, cy, s), White, White, 0.6 + grow);
        }
        void Fill(Point[] face, Rgb from, Rgb to) =>
            c.Shape(m => m.Polygon(Placed(face, cx, cy, s), White), Tone(from), Tone(to), Way.Down, sharp: 1.1, box: Around(cx, cy, s));
        c.Shape(m => { Rock(m, ring * 1.5); Clouds(m, ring * 1.2); }, new(3, 7, 18), new(3, 7, 18), Way.Down, 170);        // soft dark outline
        Fill(ShadowFace, p.GradEndHi, p.GradEndLo);
        Fill(LitFace, new(210, 224, 246), p.Red);
        Fill(ShadowSnow, new(188, 210, 248), p.RedHi);
        Fill(LitSnow, PureWhite, new(244, 248, 255));
        Fill(Shoulder, Rgb.Mix(p.GradEndHi, p.RedHi, 0.5), p.GradEnd);
        Fill(ShoulderSnow, PureWhite, new(226, 236, 252));
        c.Shape(m => Clouds(m, 0), Tone(PureWhite), Tone(new(206, 222, 246)), Way.Down, 244, box: (cx - s, cy + 0.46 * s, cx + s, cy + 1.04 * s));
    }
}
