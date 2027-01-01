using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Moving;

/// <summary>
/// One still picture turned into a moving one that loops without a seam. Everything is worked out once; Frame(i) then draws
/// frame i, and several threads can draw frames at once.
///
/// Every effect is exactly periodic over the loop, so the frame after the last one is the first one again:
///   * motions are whole numbers of cycles over the loop;
///   * particles live on a strip a little larger than the screen, and leave and come back out of sight;
///   * mist and clouds: see LoopNoise.
/// </summary>
public sealed partial class Motion
{
    /// <summary>In the order they are drawn. The first three move with the picture, the others lie over the screen.</summary>
    public static readonly string[] Effects = ["twinkle", "drift", "shimmer", "clouds", "fog", "rain", "snow", "embers"];

    /// <summary>-1 to 1: how the rain slants, and the way mist and clouds travel.</summary>
    private const double Wind = 0.35;

    /// <summary>Where the water ripple starts, as a part of the height.</summary>
    private const double WaterTop = 0.55;

    private readonly int _width, _height, _pad, _marginX, _marginY, _smallWidth, _smallHeight;
    private readonly double _scale, _area, _seconds;
    private readonly Dictionary<string, double> _strengths;
    private readonly Picture _source, _small;
    private readonly double[] _light;
    private readonly List<Func<Picture, double, Picture>> _overlays = [];

    /// <param name="effects">names of effects; "snow:0.8" gives one a strength of its own</param>
    /// <param name="strength">how strong the others are, 0 to 1.5</param>
    public Motion(string picture, IEnumerable<string> effects, double seconds = 20, int framesPerSecond = 30, int width = 2560, int height = 1440, double strength = 0.5, uint seed = 1)
    {
        (_width, _height, FramesPerSecond) = (width, height, framesPerSecond);
        Frames = Math.Max(2, (int)Math.Round(seconds * framesPerSecond));
        _seconds = (double)Frames / framesPerSecond;
        _strengths = effects.Select(e => e.Split(':')).ToDictionary(e => Effects.Contains(e[0]) ? e[0] : throw new ArgumentException($"there is no effect '{e[0]}'"),
            e => Math.Clamp(e.Length > 1 ? double.Parse(e[1]) : strength, 0, 1.5));
        _scale = height / 1440.0;                                              // the sizes below are for a picture of 1,440 lines
        _area = width * (double)height / (2560.0 * 1440);

        // how much spare picture the moving effects need round the edge
        if (_strengths.TryGetValue("shimmer", out double shimmer))
        {
            _ripple = (1.2 + 5.5 * shimmer) * _scale;
            _pad = (int)Math.Ceiling(_ripple * 1.7) + 3;
        }
        (_marginX, _marginY) = (_pad, _pad);
        if (_strengths.TryGetValue("drift", out double drift))
        {
            _drift = 0.02 + 0.08 * drift;
            _marginX += (int)Math.Ceiling(width * _drift / 2) + 2;
            _marginY += (int)Math.Ceiling(height * _drift / 2) + 2;
        }
        _source = Picture.LoadUpright(picture, onBlack: true).Fill(width + 2 * _marginX, height + 2 * _marginY);

        // a small map of the picture's light, for placing and colouring the effects
        _smallWidth = width >= 640 ? 320 : Math.Max(32, width / 2);
        _smallHeight = Math.Max(8, (int)Math.Round((double)_smallWidth * height / width));
        _small = _source.Resize(_smallWidth, _smallHeight, Smoothing.Bilinear);
        _light = new double[_smallWidth * _smallHeight];
        for (int i = 0; i < _light.Length; i++) _light[i] = (0.2126 * _small.Bytes[i * 3] + 0.7152 * _small.Bytes[i * 3 + 1] + 0.0722 * _small.Bytes[i * 3 + 2]) / 255;

        var prepare = new Dictionary<string, Action<Dice, double>>
        {
            ["drift"] = (dice, _) => _driftTurns = dice.Turns(3), ["shimmer"] = (dice, _) => PrepareShimmer(dice), ["twinkle"] = PrepareTwinkle,
            ["clouds"] = PrepareClouds, ["fog"] = PrepareFog, ["rain"] = PrepareRain, ["snow"] = PrepareSnow, ["embers"] = PrepareEmbers,
        };
        foreach (string effect in Effects.Where(_strengths.ContainsKey)) prepare[effect](new Dice(seed, effect), _strengths[effect]);
    }

    public int Frames { get; }
    public int FramesPerSecond { get; }

    /// <summary>Frame i. The frame after the last one is the same as frame 0: that is the loop.</summary>
    public Picture Frame(int i)
    {
        double t = (double)i / Frames;
        var picture = _source;
        if (_strengths.ContainsKey("twinkle"))
        {
            picture = new(_source.Width, _source.Height, (byte[])_source.Bytes.Clone());
            Twinkle(picture, t);
        }
        if (_strengths.ContainsKey("shimmer")) picture = Shimmer(picture, t);
        else if (_strengths.ContainsKey("drift"))
        {
            var (scale, left, top) = View(t);
            var moved = new Picture(_width, _height);
            Bending.Draw(picture, moved, 0, 0, _width, _height, Place.Window(scale, left, top));
            picture = moved;
        }
        foreach (var overlay in _overlays) picture = overlay(picture, t);
        return ReferenceEquals(picture, _source) ? new(_width, _height, (byte[])_source.Bytes.Clone()) : picture;
    }

    // ------------------------------------------------------------------ small sums
    /// <summary>How many whole cycles fit the loop, for a motion that should take this many seconds.</summary>
    private int Cycles(double period) => Math.Max(1, (int)Math.Round(_seconds / period));

    /// <summary>A smooth step from 0 at a to 1 at b.</summary>
    private static double Step(double a, double b, double x) => Math.Clamp((x - a) / (b - a), 0, 1) is var v ? v * v * (3 - 2 * v) : 0;

    private static double Wrap(double v, double span) => v % span is var left && left < 0 ? left + span : left;

    /// <summary>The value that this part of the values (0 to 1) stays under.</summary>
    private static double Under(double[] values, double part)
    {
        var sorted = values.Order().ToArray();
        double at = (sorted.Length - 1) * part;
        int i = (int)at;
        return i + 1 < sorted.Length ? sorted[i] + (sorted[i + 1] - sorted[i]) * (at - i) : sorted[i];
    }

    // ------------------------------------------------------------------ drift: a slow pan and zoom along a closed path
    private readonly double _drift;
    private double[] _driftTurns = [];

    /// <summary>Where the screen looks in the slightly larger picture: picture pixels per screen pixel, and the place of its top left corner.</summary>
    private (double Scale, double Left, double Top) View(double t)
    {
        if (_drift == 0) return (1, _marginX, _marginY);
        // One slow breath per loop. The scale never drops below 1, so the picture is never enlarged and stays sharp.
        double scale = 1 + _drift * (0.45 - 0.25 * Math.Cos(Math.Tau * t + _driftTurns[0]));
        double roomX = _marginX - _pad - 2 - (scale - 1) * _width / 2, roomY = _marginY - _pad - 2 - (scale - 1) * _height / 2;
        // a closed, slightly lopsided oval that uses the room the zoom leaves free
        double x = 0.9 * roomX * Math.Sin(Math.Tau * t + _driftTurns[1]), y = 0.9 * roomY * Math.Sin(Math.Tau * t + _driftTurns[1] + 1.9);
        return (scale, _source.Width / 2.0 - _width / 2.0 * scale + x, _source.Height / 2.0 - _height / 2.0 * scale + y);
    }

    // ------------------------------------------------------------------ shimmer: water ripples in the lower part
    private sealed record Wave(double Weight, double Bands, double Across, int Cycles, double Start, double Down);

    private readonly double _ripple;
    private int[] _columns = [], _rows = [];
    private Wave[] _waves = [];

    /// <summary>
    /// The ripple is drawn by bending a grid of tiles. They are as large as the waves allow: wide, since the waves are long from
    /// side to side, and only as short as the ripples are tight.
    /// </summary>
    private void PrepareShimmer(Dice dice)
    {
        _columns = [.. Enumerable.Range(0, 41).Select(i => (int)Math.Round(i * (_width / 40.0))).Distinct()];
        var rows = new List<double> { 0 };
        while (rows[^1] < _height)
        {
            double depth = (rows[^1] / _height - WaterTop) / (1 - WaterTop);
            double step = depth < -0.12 ? _height / 24.0                       // above the water: nothing bends
                : Math.Tau * (Math.Max(depth, 0) + 0.12) / 9.5 * (1 - WaterTop) * _height / 8;       // an eighth of the tightest ripple at this depth
            rows.Add(rows[^1] + Math.Max(4, step));
        }
        _rows = [.. rows.Select(y => Math.Min(_height, (int)Math.Round(y))).Distinct()];
        // bands that are tight far away and wide close by, rolling towards the viewer, mostly pushing the picture sideways
        double first = dice.Turns(1)[0], second = dice.Turns(1)[0];
        _waves = [new(0.60, 6.0, 1, Cycles(4.2), first, 0.30), new(0.40, 9.5, -2, Cycles(3.0), second, 0.25)];
    }

    private Picture Shimmer(Picture from, double t)
    {
        var (scale, left, top) = View(t);
        int across = _columns.Length - 1, down = _rows.Length - 1;
        var (places, bent) = (new (double X, double Y)[down + 1, across + 1], new bool[down + 1]);
        for (int j = 0; j <= down; j++)
        {
            double y = top + _rows[j] * scale, depth = Math.Clamp((y / _source.Height - WaterTop) / (1 - WaterTop), 0, 1);
            double here = depth <= 0 ? 0 : Step(0, 0.18, depth) * (0.45 + 0.55 * depth);
            bent[j] = here > 0.002;
            for (int i = 0; i <= across; i++)
            {
                double x = left + _columns[i] * scale, dx = 0, dy = 0;
                foreach (var w in _waves)
                {
                    double turn = w.Bands * Math.Log(depth + 0.12) + Math.Tau * w.Across * (x / _source.Width) - Math.Tau * w.Cycles * t + w.Start;
                    dx += w.Weight * Math.Sin(turn);
                    dy += w.Weight * w.Down * Math.Cos(turn + 0.9);
                }
                places[j, i] = (x + _ripple * here * dx, y + _ripple * here * dy);
            }
        }
        var to = new Picture(_width, _height);
        void Tile(int j0, int j1, int i0, int i1) => Bending.Draw(from, to, _columns[i0], _rows[j0], _columns[i1], _rows[j1],
            Place.Tile(_columns[i1] - _columns[i0], _rows[j1] - _rows[j0], places[j0, i0], places[j1, i0], places[j1, i1], places[j0, i1]));
        for (int j = 0; j < down; j++)
        {
            if (bent[j] || bent[j + 1])
            {
                for (int i = 0; i < across; i++) Tile(j, j + 1, i, i + 1);
                continue;
            }
            int end = j + 1;                                                   // rows that are not bent are drawn as one
            while (end < down && !bent[end + 1]) end++;
            Tile(j, end, 0, across);
            j = end - 1;
        }
        return to;
    }

    // ------------------------------------------------------------------ twinkle: the picture's own small lights, and sparse glints
    private sealed record Patch(int X, int Y, double[] Values);

    private readonly List<(Patch Base, double[] Extra, double Cycles1, double Cycles2, double Start1, double Start2, double Strength)> _lights = [];
    private readonly List<(Patch Glint, double Cycles, double Start)> _glints = [];
    private int _lightSize, _glintSize;

    private void PrepareTwinkle(Dice dice, double q)
    {
        int width = _source.Width, height = _source.Height;
        double blur = Math.Max(1.5, 5 * _scale);
        var light = _source.Lightness();
        var peak = light.With(light.Blur(blur), (a, b) => a - b);              // small and bright: much brighter than what is around it
        var tops = peak.Grow(2);
        var soft = _source.Blur(blur);
        int r = Math.Max(2, (int)Math.Round(7 * _scale)), glint = Math.Max(4, (int)Math.Round(15 * _scale)), edge = glint + 1;
        (_lightSize, _glintSize) = (2 * r + 1, 2 * glint + 1);

        var found = new List<(int X, int Y)>();
        for (int y = edge; y < height - edge; y++)
            for (int x = edge; x < width - edge; x++)
                if (peak[x, y] >= 20 && peak[x, y] == tops[x, y]) found.Add((x, y));
        int want = (int)Math.Clamp(420 * _area * (0.5 + q), 12, 1500);
        var points = Spaced(found.OrderByDescending(p => peak[p.X, p.Y]).Take(20000), want, 2 * r + 1, []);

        double[] fall = [.. Enumerable.Range(-r, 2 * r + 1).Select(o => Math.Exp(-0.5 * Math.Pow(o / (3.2 * _scale + 0.6), 2)))];
        int n = points.Count;
        if (n > 0)
        {
            // each point follows two slow waves
            double[] cycles1 = dice.Whole(Cycles(5), Cycles(2.2), n), cycles2 = dice.Whole(Cycles(2), Cycles(0.9), n), start1 = dice.Turns(n), start2 = dice.Turns(n), strong = dice.Between(0.55, 1, n);
            for (int i = 0; i < n; i++)
            {
                var (values, extra) = (new double[_lightSize * _lightSize * 3], new double[_lightSize * _lightSize * 3]);
                for (int v = 0, k = 0; v < _lightSize; v++)
                    for (int u = 0; u < _lightSize; u++)
                        for (int c = 0; c < 3; c++, k++)
                        {
                            int at = ((points[i].Y - r + v) * width + points[i].X - r + u) * 3 + c;
                            values[k] = _source.Bytes[at];
                            extra[k] = Math.Max(0, _source.Bytes[at] - soft.Bytes[at]) * (fall[v] * fall[u]);
                        }
                _lights.Add((new(points[i].X - r, points[i].Y - r, values), extra, cycles1[i], cycles2[i], start1[i], start2[i], strong[i] * (0.8 + 2 * q)));
            }
        }

        // Glints: brief and star-shaped. They sit on the strongest points; a picture with few points of its own gets some
        // scattered over its bright areas instead (glitter on snow, ice or water).
        int wanted = (int)Math.Clamp(46 * Math.Sqrt(_area) * (0.5 + q), 4, 160);
        var taken = new Dictionary<(int, int), List<(int X, int Y)>>();
        var places = Spaced(points, n > 0 ? Math.Max(1, wanted / 2) : 0, 2 * glint + 1, taken);
        if (wanted - places.Count is var more and > 0)
        {
            double usual = Under(_light, 0.6);
            double[] weights = [.. _light.Select(v => Math.Pow(Math.Max(0, v - usual), 2))];
            if (weights.Sum() > 1e-6)
            {
                int[] pick = dice.Places(weights, more * 6);
                double[] down = dice.Between(0, 1, pick.Length), across = dice.Between(0, 1, pick.Length);
                places.AddRange(Spaced(pick.Select((p, i) => (X: (int)((p % _smallWidth + across[i]) * width / _smallWidth), Y: (int)((p / _smallWidth + down[i]) * height / _smallHeight)))
                    .Where(p => p.Y >= edge && p.Y < height - edge && p.X >= edge && p.X < width - edge), more, 2 * glint + 1, taken));
            }
        }
        if (places.Count == 0) return;
        double arm = 4.2 * _scale + 0.8, thin = 0.55 * _scale + 0.35, core = 1.3 * _scale + 0.5;
        double[] shape = [.. from v in Enumerable.Range(-glint, _glintSize) from u in Enumerable.Range(-glint, _glintSize)
            let x = (double)Math.Abs(u) let y = (double)Math.Abs(v)
            select (Math.Exp(-x / arm) * Math.Exp(-0.5 * Math.Pow(y / thin, 2)) + Math.Exp(-y / arm) * Math.Exp(-0.5 * Math.Pow(x / thin, 2))
                + 0.8 * Math.Exp(-0.5 * (x * x + y * y) / (core * core))) * Step(glint, glint * 0.55, Math.Sqrt(x * x + y * y))];      // gone before the patch ends
        double[] bright = dice.Between(0.5, 1, places.Count), cycles = dice.Whole(Cycles(9), Cycles(3.5), places.Count), starts = dice.Turns(places.Count);
        for (int i = 0; i < places.Count; i++)
        {
            int at = (places[i].Y * width + places[i].X) * 3;
            double[] colour = [.. Enumerable.Range(at, 3).Select(k => (double)soft.Bytes[k] + _source.Bytes[k])];
            double most = Math.Max(1, colour.Max());                           // the light's own colour, towards white
            _glints.Add((new(places[i].X - glint, places[i].Y - glint, [.. shape.SelectMany(s => colour.Select(c => s * (0.55 * (c / most) + 0.45) * (bright[i] * (60 + 150 * q))))]), cycles[i], starts[i]));
        }
    }

    /// <summary>The first points that are at least this far apart, so that their patches never overlap.</summary>
    private static List<(int X, int Y)> Spaced(IEnumerable<(int X, int Y)> points, int most, int gap, Dictionary<(int, int), List<(int X, int Y)>> taken)
    {
        var kept = new List<(int, int)>();
        foreach (var (x, y) in points)
        {
            if (kept.Count >= most) break;
            int cx = x / gap, cy = y / gap;
            if ((from v in Enumerable.Range(cy - 1, 3) from u in Enumerable.Range(cx - 1, 3) from p in taken.GetValueOrDefault((u, v), []) select p)
                .Any(p => Math.Abs(p.X - x) < gap && Math.Abs(p.Y - y) < gap)) continue;
            if (!taken.TryGetValue((cx, cy), out var cell)) taken[(cx, cy)] = cell = [];
            cell.Add((x, y));
            kept.Add((x, y));
        }
        return kept;
    }

    private void Twinkle(Picture picture, double t)
    {
        void Put(Patch patch, int size, Func<int, int, double> value)
        {
            for (int v = 0, k = 0; v < size; v++)
                for (int i = ((patch.Y + v) * picture.Width + patch.X) * 3, end = i + size * 3; i < end; i++, k++)
                    picture.Bytes[i] = (byte)Math.Clamp(value(k, picture.Bytes[i]), 0, 255);
        }
        foreach (var l in _lights)
        {
            double v = 0.6 * Math.Sin(Math.Tau * l.Cycles1 * t + l.Start1) + 0.4 * Math.Sin(Math.Tau * l.Cycles2 * t + l.Start2);
            double gain = v > 0 ? l.Strength * Math.Pow(v, 1.5) : 0.8 * v;     // brighter, or dimmer towards the sky
            Put(l.Base, _lightSize, (k, _) => l.Base.Values[k] + l.Extra[k] * gain);
        }
        foreach (var (glint, cycles, start) in _glints)
        {
            double flash = Math.Pow(Math.Max(0, Math.Sin(Math.Tau * cycles * t + start)), 8);
            Put(glint, _glintSize, (k, now) => now + glint.Values[k] * flash);
        }
    }
}
