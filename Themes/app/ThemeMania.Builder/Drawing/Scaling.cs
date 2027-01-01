namespace ThemeMania.Builder.Drawing;

/// <summary>How much the pixels around a place count towards it, when a picture is made larger or smaller.</summary>
public enum Smoothing { Lanczos, Bicubic, Bilinear }

/// <summary>The part of a picture that is used: it may begin and end between two pixels.</summary>
public readonly record struct Part(double Left, double Top, double Width, double Height);

/// <summary>
/// Making a picture larger or smaller: in whole numbers, across and then down, as the Python engine's Pillow does it, so
/// that the themes look as they always have.
/// </summary>
internal static class Scaling
{
    private const int Bits = 22;

    public static byte[] Resize(byte[] from, int width, int height, int channels, int newWidth, int newHeight, Smoothing smoothing = Smoothing.Lanczos, Part? part = null)
    {
        var (left, top, wide, high) = part ?? new(0, 0, width, height);
        byte[] Across(byte[] bytes, int rows) => newWidth == width && left == 0 && wide == width ? bytes : Pass(bytes, rows, Weights(width, left, wide, newWidth, smoothing), channels, width * channels, channels, newWidth * channels, channels);
        byte[] Down(byte[] bytes, int columns) => newHeight == height && top == 0 && high == height ? bytes : Pass(bytes, columns, Weights(height, top, high, newHeight, smoothing), columns * channels, channels, columns * channels, channels, channels);

        // when the height shrinks by far the most it goes first: that leaves fewer sums for the width
        bool downFirst = height > newHeight && height - newHeight > (width - newWidth) * 2;
        var to = downFirst ? Across(Down(from, width), newHeight) : Down(Across(from, height), newWidth);
        return to == from ? [.. from] : to;
    }

    /// <summary>Resizes every line in one direction. A step is from one pixel of a line to the next, a line step from one line to the next.</summary>
    private static byte[] Pass(byte[] from, int lines, (int First, int[] Parts)[] weights, int step, int lineStep, int newStep, int newLineStep, int channels)
    {
        int newSize = weights.Length;
        var to = new byte[lines * newSize * channels];
        void One(int line, int i) => Add(from, line * lineStep + weights[i].First * step, step, weights[i].Parts, to, line * newLineStep + i * newStep, channels);
        if (step == channels)
            Parallel.For(0, lines, line => { for (int i = 0; i < newSize; i++) One(line, i); });
        else
            Parallel.For(0, newSize, i => { for (int line = 0; line < lines; line++) One(line, i); });
        return to;
    }

    private static void Add(byte[] from, int at, int step, int[] parts, byte[] to, int place, int channels)
    {
        for (int c = 0; c < channels; c++)
        {
            int sum = 1 << Bits - 1, i = at + c;
            foreach (int part in parts)
            {
                sum += from[i] * part;
                i += step;
            }
            to[place + c] = (byte)Math.Clamp(sum >> Bits, 0, 255);
        }
    }

    /// <summary>For each new pixel: the first old one that counts towards it, and how much it and those after it count.</summary>
    private static (int First, int[] Parts)[] Weights(int size, double from, double span, int newSize, Smoothing smoothing)
    {
        var (weight, radius) = smoothing switch { Smoothing.Lanczos => ((Func<double, double>)Lanczos, 3.0), Smoothing.Bicubic => (Bicubic, 2.0), _ => (Bilinear, 1.0) };
        double scale = (double)((float)(from + span) - (float)from) / newSize, wide = Math.Max(scale, 1), reach = radius * wide;
        var all = new (int, int[])[newSize];
        for (int i = 0; i < newSize; i++)
        {
            double centre = (float)from + (i + 0.5) * scale;
            int first = Math.Max(0, (int)(centre - reach + 0.5)), end = Math.Min(size, (int)(centre + reach + 0.5));
            var parts = new double[end - first];
            for (int x = 0; x < parts.Length; x++) parts[x] = weight((x + first - centre + 0.5) * (1 / wide));
            double sum = 0;
            foreach (double part in parts) sum += part;
            all[i] = (first, [.. parts.Select(part => part / sum * (1 << Bits)).Select(v => (int)(v < 0 ? v - 0.5 : v + 0.5))]);
        }
        return all;
    }

    private static double Lanczos(double x)
    {
        static double Sinc(double v) => v == 0 ? 1 : Math.Sin(v * Math.PI) / (v * Math.PI);
        return x is >= -3 and < 3 ? Sinc(x) * Sinc(x / 3) : 0;
    }

    private static double Bicubic(double x)
    {
        x = Math.Abs(x);
        return x < 1 ? (1.5 * x - 2.5) * x * x + 1 : x < 2 ? (((x - 5) * x + 8) * x - 4) * -0.5 : 0;
    }

    private static double Bilinear(double x) => Math.Max(0, 1 - Math.Abs(x));

    /// <summary>The picture a whole number of times smaller: each new pixel is the plain average of a block.</summary>
    public static byte[] Reduce(byte[] from, int width, int height, int channels, int across, int down)
    {
        int newWidth = (width + across - 1) / across, newHeight = (height + down - 1) / down;
        var to = new byte[newWidth * newHeight * channels];
        for (int y = 0; y < newHeight; y++)
            for (int x = 0; x < newWidth; x++)
            {
                int columns = Math.Min(across, width - x * across), rows = Math.Min(down, height - y * down), count = columns * rows;
                uint share = (uint)((1L << 32) / (256L * count));
                for (int c = 0; c < channels; c++)
                {
                    uint sum = (uint)(count / 2);
                    for (int v = 0; v < rows; v++)
                        for (int u = 0; u < columns; u++) sum += from[((y * down + v) * width + x * across + u) * channels + c];
                    to[(y * newWidth + x) * channels + c] = (byte)(sum * share >> 24);
                }
            }
        return to;
    }
}
