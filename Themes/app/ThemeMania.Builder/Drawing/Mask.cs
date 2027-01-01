namespace ThemeMania.Builder.Drawing;

/// <summary>One number (0 to 255) for each pixel: how solid a picture is there, or how far a blend has come.</summary>
public sealed class Mask(int width, int height, byte[]? bytes = null)
{
    public int Width => width;
    public int Height => height;
    public byte[] Bytes { get; } = bytes ?? new byte[width * height];

    public byte this[int x, int y] => Bytes[y * width + x];

    /// <summary>256 by 256, from black at the top (or the left) to white at the other side.</summary>
    public static readonly Mask Down = Make(256, 256, (_, y) => y), Right = Make(256, 256, (x, _) => x);

    public static Mask Make(int width, int height, Func<int, int, int> value)
    {
        var mask = new Mask(width, height);
        for (int y = 0; y < height; y++)
            for (int x = 0; x < width; x++) mask.Bytes[y * width + x] = (byte)value(x, y);
        return mask;
    }

    /// <summary>Every value replaced by what <paramref name="change"/> makes of it.</summary>
    public Mask With(Func<int, int> change)
    {
        var table = new byte[256];
        for (int v = 0; v < 256; v++) table[v] = (byte)Math.Clamp(change(v), 0, 255);
        return new(width, height, Array.ConvertAll(Bytes, v => table[v]));
    }

    /// <summary>Two masks of one size, put together pixel by pixel.</summary>
    public Mask With(Mask other, Func<int, int, int> change)
    {
        var to = new byte[Bytes.Length];
        for (int i = 0; i < to.Length; i++) to[i] = (byte)Math.Clamp(change(Bytes[i], other.Bytes[i]), 0, 255);
        return new(width, height, to);
    }

    public Mask Times(Mask other) => With(other, (a, b) => a * b / 255);

    /// <summary>Every pixel takes the largest value within this many pixels of it: shapes grow.</summary>
    public Mask Grow(int by) => Make(width, height, (x, y) =>
    {
        byte most = 0;
        for (int v = Math.Max(0, y - by); v <= Math.Min(height - 1, y + by); v++)
            for (int u = Math.Max(0, x - by); u <= Math.Min(width - 1, x + by); u++) most = Math.Max(most, this[u, v]);
        return most;
    });

    public Mask Blur(double radius) => new(width, height, Blurring.Blur(Bytes, width, height, 1, radius));

    public Mask Resize(int newWidth, int newHeight, Smoothing smoothing = Smoothing.Bicubic) =>
        new(newWidth, newHeight, Scaling.Resize(Bytes, width, height, 1, newWidth, newHeight, smoothing));

    public Pen Pen() => new(Bytes, width, height, 1);
}
