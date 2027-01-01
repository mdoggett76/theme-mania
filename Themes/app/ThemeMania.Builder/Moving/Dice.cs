using System.Text;

namespace ThemeMania.Builder.Moving;

/// <summary>
/// Random numbers that are the same on every PC and in every version: those of NumPy's default_rng (PCG64), which the motion
/// was designed with. Each effect has its own, so that adding one effect does not change another.
/// </summary>
internal sealed class Dice
{
    private static readonly UInt128 Multiplier = new(0x2360ED051FC65DA4, 0x4385DF649FCCF645);

    private readonly UInt128 _step;
    private UInt128 _state;
    private uint? _spare;

    public Dice(uint seed, string name)
    {
        uint[] pool = [seed, (uint)(Encoding.ASCII.GetBytes(name).Sum(b => b) * 7919 + name.Length), 0, 0];
        uint mixer = 0x43b0d7e5;
        uint Hash(uint value, uint factor)
        {
            value ^= mixer;
            mixer *= factor;
            value *= mixer;
            return value ^ value >> 16;
        }
        for (int i = 0; i < 4; i++) pool[i] = Hash(pool[i], 0x931e8875);
        for (int from = 0; from < 4; from++)
            for (int to = 0; to < 4; to++)
                if (from != to)
                {
                    uint mixed = pool[to] * 0xca01f9dd - Hash(pool[from], 0x931e8875) * 0x4973f715;
                    pool[to] = mixed ^ mixed >> 16;
                }
        mixer = 0x8b51f9dd;
        var words = new ulong[4];
        for (int i = 0; i < 8; i++) words[i / 2] |= (ulong)Hash(pool[i % 4], 0x58f38ded) << i % 2 * 32;
        _step = new UInt128(words[2], words[3]) << 1 | 1;
        _state = (_step + new UInt128(words[0], words[1])) * Multiplier + _step;
    }

    private ulong Next()
    {
        _state = _state * Multiplier + _step;
        return ulong.RotateRight((ulong)(_state >> 64) ^ (ulong)_state, (int)(_state >> 122));
    }

    private uint NextHalf()
    {
        if (_spare is { } kept)
        {
            _spare = null;
            return kept;
        }
        ulong both = Next();
        _spare = (uint)(both >> 32);
        return (uint)both;
    }

    private double Share() => (Next() >> 11) * (1.0 / (1L << 53));

    private static double[] Many(int count, Func<double> one)
    {
        var all = new double[count];
        for (int i = 0; i < count; i++) all[i] = one();
        return all;
    }

    /// <summary>Numbers anywhere between two others.</summary>
    public double[] Between(double low, double high, int count) => Many(count, () => low + (high - low) * Share());

    /// <summary>A turn: an angle for a wave to start at.</summary>
    public double[] Turns(int count) => Between(0, Math.Tau, count);

    /// <summary>Whole numbers from the first to the last.</summary>
    public double[] Whole(int first, int last, int count)
    {
        uint sides = (uint)(last - first + 1);
        return Many(count, () =>
        {
            if (sides == 1) return first;
            ulong product;
            do product = (ulong)NextHalf() * sides;
            while ((uint)product < sides && (uint)product < (uint.MaxValue - (sides - 1)) % sides);
            return first + (double)(product >> 32);
        });
    }

    /// <summary>Places in a list, each as likely as its weight says.</summary>
    public int[] Places(double[] weights, int count)
    {
        var sums = new double[weights.Length];
        double sum = 0;
        for (int i = 0; i < sums.Length; i++) sums[i] = sum += weights[i];
        for (int i = 0; i < sums.Length; i++) sums[i] /= sum;
        return [.. Many(count, Share).Select(share =>
        {
            int low = 0, high = sums.Length;
            while (low < high)
                if (sums[(low + high) / 2] <= share) low = (low + high) / 2 + 1;
                else high = (low + high) / 2;
            return low;
        })];
    }

    // ------------------------------------------------------------------ the bell curve, by the ziggurat method
    private const double Edge = 3.6541528853610087963519472518, Slice = 0.0049286732339746551;

    private static readonly (ulong[] Inside, double[] Width, double[] Height) Ziggurat = MakeZiggurat();

    private static (ulong[], double[], double[]) MakeZiggurat()
    {
        const double Full = 1L << 52;
        static double Bell(double x) => Math.Exp(-0.5 * x * x);
        var x = new double[256];
        x[255] = Edge;
        for (int i = 254; i > 0; i--) x[i] = Math.Sqrt(-2 * Math.Log(Slice / x[i + 1] + Bell(x[i + 1])));
        var (inside, width, height) = (new ulong[256], new double[256], new double[256]);
        (inside[0], width[0], height[0]) = ((ulong)(Edge * Bell(Edge) / Slice * Full), Slice / Bell(Edge) / Full, 1);
        for (int i = 1; i < 256; i++) (inside[i], width[i], height[i]) = (i == 1 ? 0 : (ulong)(x[i - 1] / x[i] * Full), x[i] / Full, Bell(x[i]));
        return (inside, width, height);
    }

    private double Normal()
    {
        var (inside, width, height) = Ziggurat;
        while (true)
        {
            ulong bits = Next();
            int i = (int)(bits & 0xff);
            ulong size = bits >> 9 & 0x000fffffffffffff;
            double x = size * width[i] * ((bits >> 8 & 1) == 1 ? -1 : 1);
            if (size < inside[i]) return x;
            if (i > 0)
            {
                if ((height[i - 1] - height[i]) * Share() + height[i] < Math.Exp(-0.5 * x * x)) return x;
                continue;
            }
            while (true)
            {
                double far = -Math.Log(1 - Share()) / Edge, y = -Math.Log(1 - Share());
                if (y + y > far * far) return (size >> 8 & 1) == 1 ? -(Edge + far) : Edge + far;
            }
        }
    }

    /// <summary>Numbers around zero, spread as a bell curve.</summary>
    public double[] Bell(double spread, int count) => Many(count, () => spread * Normal());
}
