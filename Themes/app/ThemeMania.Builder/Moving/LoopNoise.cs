using System.Numerics;

namespace ThemeMania.Builder.Moving;

/// <summary>
/// Soft noise, for mist and clouds, that drifts at any speed and still loops exactly.
///
/// The field is built from its waves, so it can be slid by parts of a pixel with no blur. At a moment t of the loop (0 to 1) it
/// is a blend of the field slid by shift*t and the same field slid by shift*(t-1): the second copy is exactly one loop behind,
/// so at t = 1 the picture is the field as it began. The blend's shares are the cosine and sine of a quarter turn, which keeps
/// the contrast steady.
/// </summary>
internal sealed class LoopNoise
{
    private readonly int _width, _height, _half;
    private readonly Complex[] _waves;
    private readonly double[] _ramp;

    /// <param name="feature">how wide the blobs are, as a part of the picture's width</param>
    /// <param name="stretch">how much flatter than wide they are</param>
    public LoopNoise(Dice dice, int width, int height, double feature, double stretch, double across, double down)
    {
        (_width, _height, _half) = (width, height, width / 2 + 1);
        int count = _height * _half;
        double[] real = dice.Bell(1, count), imaginary = dice.Bell(1, count);
        (_waves, _ramp) = (new Complex[count], new double[count]);
        for (int y = 0; y < _height; y++)
            for (int x = 0; x < _half; x++)
            {
                double fx = (double)x / _width, fy = (double)(y < (_height + 1) / 2 ? y : y - _height) / _height;
                double k = Math.Sqrt(fx * fx + stretch * fy * (stretch * fy)) * _width * feature;
                int i = y * _half + x;
                _waves[i] = k / Math.Pow(1 + k * k, 1.9) * new Complex(real[i], imaginary[i]);      // blobs, with soft detail
                _ramp[i] = -Math.Tau * (fx * across + fy * down);
            }
        _waves[0] = 0;
        double[] field = Field(_waves);
        double mean = field.Average(), spread = Math.Sqrt(field.Average(v => (v - mean) * (v - mean)));
        for (int i = 0; i < count; i++) _waves[i] /= spread;
    }

    public double[] At(double t)
    {
        double now = Math.Cos(Math.PI / 2 * t), before = Math.Sin(Math.PI / 2 * t);
        var waves = new Complex[_waves.Length];
        for (int i = 0; i < waves.Length; i++)
        {
            var (s0, c0) = Math.SinCos(_ramp[i] * t);
            var (s1, c1) = Math.SinCos(_ramp[i] * (t - 1));
            waves[i] = _waves[i] * new Complex(now * c0 + before * c1, now * s0 + before * s1);
        }
        return Field(waves);
    }

    /// <summary>The field its waves add up to (an inverse Fourier transform).</summary>
    private double[] Field(Complex[] waves)
    {
        var columns = new Complex[_half][];
        for (int x = 0; x < _half; x++)
        {
            var column = new Complex[_height];
            for (int y = 0; y < _height; y++) column[y] = waves[y * _half + x];
            columns[x] = Sum(column);
        }
        var field = new double[_width * _height];
        for (int y = 0; y < _height; y++)
        {
            var row = new Complex[_width];
            for (int x = 0; x < _half; x++)
            {
                row[x] = columns[x][y];
                if (x > 0 && x < _width - x) row[_width - x] = Complex.Conjugate(row[x]);
            }
            row[0] = row[0].Real;
            if (_width % 2 == 0) row[_width / 2] = row[_width / 2].Real;
            var sums = Sum(row);
            for (int x = 0; x < _width; x++) field[y * _width + x] = sums[x].Real / (_width * _height);
        }
        return field;
    }

    /// <summary>The fast Fourier transform: a list is split by its smallest divisor, and the parts' sums are put together.</summary>
    private static Complex[] Sum(Complex[] from)
    {
        int n = from.Length, by = 2;
        if (n == 1) return from;
        while (n % by != 0) by++;
        int part = n / by;
        var parts = new Complex[by][];
        for (int p = 0; p < by; p++)
        {
            var some = new Complex[part];
            for (int i = 0; i < part; i++) some[i] = from[i * by + p];
            parts[p] = Sum(some);
        }
        var turns = Turns(n);
        var to = new Complex[n];
        for (int i = 0; i < n; i++)
        {
            var sum = parts[0][i % part];
            for (int p = 1; p < by; p++) sum += parts[p][i % part] * turns[(int)((long)i * p % n)];
            to[i] = sum;
        }
        return to;
    }

    private static readonly System.Collections.Concurrent.ConcurrentDictionary<int, Complex[]> Known = new();

    private static Complex[] Turns(int n) => Known.GetOrAdd(n, count => [.. Enumerable.Range(0, count).Select(i => Complex.FromPolarCoordinates(1, Math.Tau * i / count))]);
}
