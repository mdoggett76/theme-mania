namespace ThemeMania.Builder.Drawing;

/// <summary>A soft blur: three box blurs one after the other look like a Gaussian one. In whole numbers, as Pillow does it.</summary>
internal static class Blurring
{
    private const int Passes = 3;

    public static byte[] Blur(byte[] from, int width, int height, int channels, double radius)
    {
        float box = BoxRadius((float)radius);
        var bytes = (byte[])from.Clone();
        if (box == 0 || width == 0 || height == 0) return bytes;
        Lines(bytes, height, width, channels, channels, width * channels, box);
        Lines(bytes, width, height, channels, width * channels, channels, box);
        return bytes;
    }

    private static float BoxRadius(float radius)
    {
        float sigma2 = radius * radius / Passes;
        float length = (float)Math.Sqrt(12.0 * sigma2 + 1.0);
        float whole = (float)Math.Floor((length - 1.0) / 2.0);
        float part = (2 * whole + 1) * (whole * (whole + 1) - 3 * sigma2);
        part /= 6 * (sigma2 - (whole + 1) * (whole + 1));
        return whole + part;
    }

    /// <summary>Blurs every row, or every column: <paramref name="step"/> is from one pixel of a line to the next.</summary>
    private static void Lines(byte[] bytes, int lines, int length, int channels, int step, int lineStep, float box)
    {
        int radius = (int)box, last = length - 1;
        uint whole = (uint)((1 << 24) / (box * 2 + 1)), far = ((1u << 24) - (uint)(radius * 2 + 1) * whole) / 2;
        Parallel.For(0, lines, () => (new byte[length], new byte[length]), (line, _, rows) =>
        {
            var (row, done) = rows;
            for (int c = 0; c < channels; c++)
            {
                int start = line * lineStep + c;
                for (int i = 0; i < length; i++) row[i] = bytes[start + i * step];
                for (int pass = 0; pass < Passes; pass++)
                {
                    uint sum = (uint)(row[0] * (radius + 1));
                    for (int i = 0; i < radius; i++) sum += row[Math.Min(i, last)];
                    for (int i = 0; i < length; i++)
                    {
                        sum += (uint)(row[Math.Min(i + radius, last)] - row[Math.Max(i - radius - 1, 0)]);
                        uint value = sum * whole + (uint)(row[Math.Max(i - radius - 1, 0)] + row[Math.Min(i + radius + 1, last)]) * far;
                        done[i] = (byte)(value + (1 << 23) >> 24);
                    }
                    (row, done) = (done, row);
                }
                for (int i = 0; i < length; i++) bytes[start + i * step] = row[i];
            }
            return (row, done);
        }, _ => { });
    }
}
