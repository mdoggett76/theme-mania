using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Moving;

/// <summary>The effects that lie over the screen: clouds, fog, rain, snow and embers.</summary>
public sealed partial class Motion
{
    // ------------------------------------------------------------------ mist and clouds
    /// <summary>A layer of looping noise. Speed and rise are in screen pixels per second at 1,440 lines.</summary>
    private LoopNoise Noise(Dice dice, double feature, double stretch, double speed, double rise)
    {
        double k = (double)_smallWidth / _width * _scale * _seconds;
        return new(dice, _smallWidth, _smallHeight, feature, stretch, speed * k, rise * k);
    }

    private Mask FullSize(Func<int, double> value) =>
        new Mask(_smallWidth, _smallHeight, [.. Enumerable.Range(0, _smallWidth * _smallHeight).Select(i => (byte)Math.Clamp(value(i) + 0.5, 0, 255))]).Resize(_width, _height);

    /// <summary>A light (over half) or a shadow (under half) on a colour, softly: what each pair makes.</summary>
    private static readonly byte[] SoftLight = [.. from a in Enumerable.Range(0, 256) from b in Enumerable.Range(0, 256)
        select (byte)((255 - a) * (a * b) / 65536 + a * (255 - (255 - a) * (255 - b) / 255) / 255)];

    private void PrepareClouds(Dice dice, double q)
    {
        LoopNoise large = Noise(dice, 0.45, 1.6, 26, 3), small = Noise(dice, 0.2, 1.4, 40, -2);
        double strong = 12 + 40 * q;                                           // how far from mid-grey the light and shadow go
        _overlays.Add((picture, t) =>
        {
            double[] a = large.At(t), b = small.At(t);
            var grey = FullSize(i => 128 + strong * Math.Tanh((0.75 * a[i] + 0.45 * b[i]) * 0.9));
            var to = new Picture(_width, _height);
            for (int i = 0; i < to.Bytes.Length; i++) to.Bytes[i] = SoftLight[picture.Bytes[i] * 256 + grey.Bytes[i / 3]];
            return to;
        });
    }

    private void PrepareFog(Dice dice, double q)
    {
        LoopNoise large = Noise(dice, 0.42, 2.4, 18, -1.5), small = Noise(dice, 0.2, 2, 34, 1);
        double most = (0.08 + 0.30 * q) * 255;
        // Mist takes its colour from the picture's lighter parts, pulled towards pale grey, and is kept dim on dark pictures so
        // that it never turns a night scene milky.
        double bright = Under(_light, 0.75);
        int[] lighter = [.. Enumerable.Range(0, _light.Length).Where(i => _light[i] >= bright)];
        double[] colour = [.. new[] { 226, 230, 238 }.Select((pale, c) => 0.55 * lighter.Average(i => _small.Bytes[i * 3 + c]) + 0.45 * pale)];
        double dim = Math.Min(1, (70 + 2.4 * 255 * _light.Average()) / Math.Max(1, 0.2126 * colour[0] + 0.7152 * colour[1] + 0.0722 * colour[2]));
        int Part(double v) => (int)Math.Clamp(v * dim, 0, 255);
        var mist = new Rgb(Part(colour[0]), Part(colour[1]), Part(colour[2]));
        double[] thick = [.. Enumerable.Range(0, _smallHeight).Select(y => 0.3 + 0.7 * Step(0.15, 0.8, (y + 0.5) / _smallHeight))];      // thicker low down
        _overlays.Add((picture, t) =>
        {
            double[] a = large.At(t), b = small.At(t);
            return Cover(picture, mist, FullSize(i => Math.Clamp(0.6 * Step(-0.5, 1.7, a[i]) + 0.5 * Step(-0.3, 1.9, b[i]), 0, 1) * thick[i / _smallWidth] * most));
        });
    }

    /// <summary>A colour over the picture, as solid as the mask says.</summary>
    private static Picture Cover(Picture picture, Rgb colour, Mask mask)
    {
        var to = new Picture(picture.Width, picture.Height);
        int[] parts = [colour.R, colour.G, colour.B];
        for (int i = 0; i < to.Bytes.Length; i++)
        {
            int m = mask.Bytes[i / 3], sum = picture.Bytes[i] * (255 - m) + parts[i % 3] * m + 128;
            to.Bytes[i] = (byte)((sum >> 8) + sum >> 8);
        }
        return to;
    }

    // ------------------------------------------------------------------ particles
    /// <summary>The screen with a margin round it, on which particles add their light. Only its middle is seen.</summary>
    private sealed class Stage(int width, int height, int pad)
    {
        private readonly int _across = width + 2 * pad;
        private readonly float[] _light = new float[(width + 2 * pad) * (height + 2 * pad)];

        public void Add(int x, int y, float light) => _light[(y + pad) * _across + x + pad] += light;

        /// <summary>A soft round dot, anywhere between pixels.</summary>
        public void Dot(double x, double y, double size, double light, int radius)
        {
            int cx = (int)Math.Floor(x), cy = (int)Math.Floor(y);
            Span<double> across = stackalloc double[2 * radius + 1];
            for (int i = -radius; i <= radius; i++) across[i + radius] = Fall((i - (x - cx)) / size);
            for (int v = -radius; v <= radius; v++)
            {
                double row = light * Fall((v - (y - cy)) / size);
                var line = _light.AsSpan((cy + v + pad) * _across + cx - radius + pad, across.Length);
                for (int i = 0; i < line.Length; i++) line[i] += (float)(row * across[i]);
            }
        }

        private static double Fall(double v) => Math.Exp(-0.5 * v * v);

        public Mask Seen()
        {
            var mask = new Mask(width, height);
            for (int y = 0; y < height; y++)
                for (int x = 0; x < width; x++) mask.Bytes[y * width + x] = (byte)Math.Clamp(_light[(y + pad) * _across + x + pad] * 255 + 0.5f, 0, 255);
            return mask;
        }
    }

    // ------------------------------------------------------------------ rain: thin streaks with a slight wind, in layers of depth
    /// <summary>A streak along a direction, with a bright head and a fading tail: its lit pixels only.</summary>
    private static List<(int X, int Y, float Light)> Streak(double dx, double dy, double length, double width)
    {
        double far = Math.Sqrt(dx * dx + dy * dy);
        (dx, dy) = (dx / far, dy / far);
        int r = (int)Math.Ceiling(length / 2 + width * 2 + 1);
        var lit = new List<(int, int, float)>();
        for (int y = -r; y <= r; y++)
            for (int x = -r; x <= r; x++)
            {
                double along = (x * dx + y * dy) / length + 0.5, across = y * dx - x * dy;       // along: 0 at the tail, 1 at the head
                double body = Math.Clamp(Math.Min(along / 0.15, (1 - along) / 0.08), 0, 1) * (0.35 + 0.65 * Math.Clamp(along, 0, 1));
                double light = body * Math.Exp(-0.5 * Math.Pow(across / (width * 0.5), 2));
                if (light > 0.02) lit.Add((x, y, (float)light));
            }
        return lit;
    }

    private void PrepareRain(Dice dice, double q)
    {
        double slant = Math.Tan(22 * Wind * Math.PI / 180), many = _area * (0.35 + 1.3 * q);
        int reach = (int)Math.Ceiling(64 * _scale / 2 + 2 * _scale * 2 + 3);       // the furthest a streak reaches
        int spanX = _width + 2 * reach, spanY = _height + 2 * reach;
        // from far to near
        var layers = new (int Drops, double Length, double Width, double Strength, double Speed)[] { (300, 20, 1.0, 0.24, 1000), (190, 30, 1.2, 0.30, 1350), (110, 44, 1.5, 0.36, 1750), (45, 64, 2.0, 0.40, 2300) }
            .Select(l =>
            {
                int n = Math.Max(3, (int)Math.Round(l.Drops * many)), down = Math.Max(1, (int)Math.Round(l.Speed * _scale * _seconds / spanY)), across = (int)Math.Round(down * spanY * slant / spanX);
                double[] x = dice.Between(0, 1, n), y = dice.Between(0, 1, n), strong = dice.Between(0.45, 1, n);
                return (Down: down, Across: across, Drops: Enumerable.Range(0, n).Select(i => (X: x[i], Y: y[i], Light: (float)(strong[i] * l.Strength * (0.55 + 0.9 * q)))).ToArray(),
                    Streak: Streak(across * (double)spanX, down * (double)spanY, Math.Max(3, l.Length * _scale), Math.Max(0.9, l.Width * _scale)));
            }).ToArray();
        _overlays.Add((picture, t) =>
        {
            var stage = new Stage(_width, _height, 2 * reach + 1);
            foreach (var layer in layers)
                foreach (var drop in layer.Drops)
                {
                    // from one reach before the screen to one after it: a drop comes back only while it is wholly out of sight
                    int x = (int)((drop.X + layer.Across * t) % 1 * spanX) % spanX - reach, y = (int)((drop.Y + layer.Down * t) % 1 * spanY) % spanY - reach;
                    foreach (var (dx, dy, light) in layer.Streak) stage.Add(x + dx, y + dy, drop.Light * light);
                }
            return Cover(picture, new(206, 216, 232), stage.Seen());
        });
    }

    // ------------------------------------------------------------------ snow: soft flakes in layers of depth, with a gentle sway
    private sealed record Flake(double X, double Y, double Falls, double Size, double Light, double Sway, double Cycles1, double Start1, double Cycles2, double Start2);

    private void PrepareSnow(Dice dice, double q)
    {
        double many = _area * (0.35 + 1.3 * q);
        int pad = 2 * ((int)Math.Ceiling(Math.Max(8.5 * _scale, 0.6) * 2.6) + 1) + 2;
        // from far to near
        var layers = new (int Flakes, double Small, double Large, double Strength, double Slow, double Fast, double Sway)[] { (520, 1.0, 1.7, 0.62, 45, 80, 6), (190, 2.0, 3.2, 0.78, 85, 140, 14), (40, 5.0, 8.5, 0.32, 160, 250, 26) }
            .Select(l =>
            {
                int n = Math.Max(3, (int)Math.Round(l.Flakes * many));
                double[] size = [.. dice.Between(l.Small, l.Large, n).Select(s => s * _scale)];
                // very small flakes are drawn at a safe least size and dimmed to match, so that they do not flicker as they cross pixels
                double[] drawn = [.. size.Select(s => Math.Max(s, 0.6))];
                int radius = (int)Math.Ceiling(drawn.Max() * 2.6) + 1, spanY = _height + 2 * radius;
                double[] falls = [.. dice.Between(l.Slow, l.Fast, n).Select(v => Math.Max(1, Math.Round(v * _scale * _seconds / spanY)))];
                double[] x = dice.Between(0, 1, n), y = dice.Between(0, 1, n), light = dice.Between(0.55, 1, n), sway = dice.Between(0.5, 1, n);
                double[] cycles1 = dice.Whole(Cycles(9), Cycles(4), n), start1 = dice.Turns(n), cycles2 = dice.Whole(Cycles(3.5), Cycles(1.8), n), start2 = dice.Turns(n);
                return (Radius: radius, Flakes: Enumerable.Range(0, n).Select(i => new Flake(x[i], y[i], falls[i], drawn[i],
                    light[i] * l.Strength * (0.6 + 0.8 * q) * Math.Pow(size[i] / drawn[i], 2), sway[i] * l.Sway * _scale, cycles1[i], start1[i], cycles2[i], start2[i])).ToArray());
            }).ToArray();
        _overlays.Add((picture, t) =>
        {
            var stage = new Stage(_width, _height, pad);
            foreach (var (radius, flakes) in layers)
                foreach (var f in flakes)
                {
                    int spanX = _width + 2 * radius, spanY = _height + 2 * radius;
                    double sway = f.Sway * (Math.Sin(Math.Tau * f.Cycles1 * t + f.Start1) + 0.35 * Math.Sin(Math.Tau * f.Cycles2 * t + f.Start2));
                    // from one radius before the screen to one after it: a flake comes back out of sight
                    stage.Dot(Wrap(f.X * spanX + sway, spanX) - radius, (f.Y + f.Falls * t) % 1 * spanY - radius, f.Size, f.Light, radius);
                }
            return Cover(picture, new(244, 248, 255), stage.Seen());
        });
    }

    // ------------------------------------------------------------------ embers: rising sparks that flicker and fade
    private sealed record Ember(double X, double Y, double Rise, double Born, double Lives, double Lean, double Wobble, double Cycles1, double Start1, double Cycles2, double Start2,
        double Flicker1, double FlickerStart1, double Flicker2, double FlickerStart2, double Size, double Light);

    private void PrepareEmbers(Dice dice, double q)
    {
        int n = Math.Max(6, (int)Math.Round(120 * Math.Pow(_area, 0.75) * (0.35 + 1.3 * q)));
        // The bright, warm parts of the picture are where sparks come from, but for the top fifth: there is nowhere to rise to.
        double[] heat = [.. _light.Select((light, i) => i < _smallHeight / 5 * _smallWidth ? 0
            : Math.Pow(Math.Max(0, light * (0.4 + Math.Max(0, _small.Bytes[i * 3] - _small.Bytes[i * 3 + 2]) / 255.0) - 0.3), 2))];
        double share = heat.Count(h => h > 0) > 0.004 * heat.Length ? 0.65 : 0;
        bool[] hot = [.. dice.Between(0, 1, n).Select(v => v < share)];
        double[] x = dice.Between(0, _width, n), y = [.. dice.Between(4, 40, n).Select(v => _height + v * _scale)], rise = [.. dice.Between(0.35, 1.05, n).Select(v => v * _height)];
        if (hot.Contains(true))
        {
            int[] pick = dice.Places(heat, n);
            double[] across = dice.Between(0, 1, n), down = dice.Between(0, 1, n), less = dice.Between(0.14, 0.5, n);
            for (int i = 0; i < n; i++)
                if (hot[i]) (x[i], y[i], rise[i]) = ((pick[i] % _smallWidth + across[i]) * _width / _smallWidth, (pick[i] / _smallWidth + down[i]) * _height / _smallHeight, less[i] * _height);
        }
        double[] speed = dice.Between(45, 130, n), born = dice.Between(0, 1, n), lean = dice.Bell(70, n), wobble = dice.Between(8, 34, n);
        double[] cycles1 = dice.Whole(Cycles(6), Cycles(2.5), n), start1 = dice.Turns(n), cycles2 = dice.Whole(Cycles(2), Cycles(1), n), start2 = dice.Turns(n);
        double[] flicker1 = dice.Whole(Cycles(1.1), Cycles(0.45), n), flickerStart1 = dice.Turns(n), flicker2 = dice.Whole(Cycles(0.4), Cycles(0.22), n), flickerStart2 = dice.Turns(n);
        double[] size = [.. dice.Between(0.9, 2.3, n).Select(v => Math.Max(0.6, v * _scale))], strong = dice.Between(0.5, 1, n);
        Ember[] embers = [.. Enumerable.Range(0, n).Select(i => new Ember(x[i], y[i], rise[i], born[i], Math.Max(1, Math.Round(speed[i] * _scale * _seconds / rise[i])),
            lean[i] * _scale + 60 * _scale * Wind, wobble[i] * _scale, cycles1[i], start1[i], cycles2[i], start2[i], flicker1[i], flickerStart1[i], flicker2[i], flickerStart2[i], size[i], strong[i] * (0.6 + 0.8 * q)))];

        const double Glow = 3.2;
        int radius = (int)Math.Ceiling(size.Max() * 2.6) + 1, glowRadius = (int)Math.Ceiling(size.Max() * Glow * 2.2) + 1;
        // dim sparks are deep orange-red, bright ones yellow-white
        byte[][] colours = [.. new Func<double, double>[] { v => Math.Pow(v, 0.7), v => 0.8 * Math.Pow(v, 1.15), v => 0.55 * Math.Pow(v, 3) }
            .Select(f => Enumerable.Range(0, 256).Select(i => (byte)Math.Clamp(255 * f(i / 255.0), 0, 255)).ToArray())];
        _overlays.Add((picture, t) =>
        {
            var stage = new Stage(_width, _height, 2 * glowRadius + 3);
            var seen = new List<(double X, double Y, double Size, double Light)>();
            foreach (var e in embers)
            {
                double u = (e.Born + e.Lives * t) % 1;                         // 0 = born, 1 = gone
                double ex = e.X + e.Lean * u + e.Wobble * u * (Math.Sin(Math.Tau * e.Cycles1 * t + e.Start1) + 0.4 * Math.Sin(Math.Tau * e.Cycles2 * t + e.Start2)), ey = e.Y - e.Rise * u;
                double flicker = 0.62 + 0.25 * Math.Sin(Math.Tau * e.Flicker1 * t + e.FlickerStart1) + 0.13 * Math.Sin(Math.Tau * e.Flicker2 * t + e.FlickerStart2);
                // it lights quickly, glows and dies away, and is dark at both ends of its life: the jump back to its start is never seen
                double light = e.Light * flicker * (Step(0, 0.07, u) * (1 - Step(0.45, 1, u)));
                if (light > 0.004 && ex > -glowRadius - 1 && ex < _width + glowRadius + 1 && ey > -glowRadius - 1 && ey < _height + glowRadius + 1) seen.Add((ex, ey, e.Size, light));
            }
            foreach (var s in seen) stage.Dot(s.X, s.Y, s.Size, s.Light * 1.7, radius);                            // the hot core
            foreach (var s in seen) stage.Dot(s.X, s.Y, s.Size * Glow, s.Light * 0.10, glowRadius);                // the soft glow
            var (mask, to) = (stage.Seen(), new Picture(_width, _height));
            for (int i = 0; i < to.Bytes.Length; i++) to.Bytes[i] = (byte)Math.Min(255, picture.Bytes[i] + colours[i % 3][mask.Bytes[i / 3]]);
            return to;
        });
    }
}
