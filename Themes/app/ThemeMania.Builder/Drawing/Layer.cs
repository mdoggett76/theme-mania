using SkiaSharp;

namespace ThemeMania.Builder.Drawing;

/// <summary>A colour and how solid it is (0 = clear, 255 = solid).</summary>
public readonly record struct Rgba(int R, int G, int B, int A)
{
    public static readonly Rgba White = new(255, 255, 255, 255), Clear = new(0, 0, 0, 0);

    public Rgb Solid => new(R, G, B);
}

/// <summary>A picture with see-through parts, and putting pictures together. The sums are Pillow's, to the last digit.</summary>
public sealed class Layer
{
    public Layer(int width, int height, Rgba? colour = null, byte[]? bytes = null)
    {
        (Width, Height, Bytes) = (width, height, bytes ?? new byte[width * height * 4]);
        if (colour is not { } c || c == Rgba.Clear) return;
        for (int i = 0; i < Bytes.Length; i += 4) Put(i, c);
    }

    public int Width { get; }
    public int Height { get; }
    public byte[] Bytes { get; }

    private void Put(int i, Rgba c) => (Bytes[i], Bytes[i + 1], Bytes[i + 2], Bytes[i + 3]) = ((byte)c.R, (byte)c.G, (byte)c.B, (byte)c.A);

    public Rgba this[int x, int y]
    {
        get => (y * Width + x) * 4 is var i ? new(Bytes[i], Bytes[i + 1], Bytes[i + 2], Bytes[i + 3]) : default;
        set => Put((y * Width + x) * 4, value);
    }

    public static Layer Make(int width, int height, Func<int, int, Rgba> colour)
    {
        var layer = new Layer(width, height);
        for (int y = 0; y < height; y++)
            for (int x = 0; x < width; x++) layer[x, y] = colour(x, y);
        return layer;
    }

    public Layer Copy() => new(Width, Height, bytes: (byte[])Bytes.Clone());

    public Pen Pen() => new(Bytes, Width, Height, 4);

    /// <summary>How solid the picture is, pixel by pixel.</summary>
    public Mask Alpha
    {
        get
        {
            var mask = new Mask(Width, Height);
            for (int i = 0; i < mask.Bytes.Length; i++) mask.Bytes[i] = Bytes[i * 4 + 3];
            return mask;
        }
    }

    /// <summary>The same colours, as solid as the mask says.</summary>
    public Layer WithAlpha(Mask mask)
    {
        var to = Copy();
        for (int i = 0; i < mask.Bytes.Length; i++) to.Bytes[i * 4 + 3] = mask.Bytes[i];
        return to;
    }

    private static int By255(int v) => (v >> 8) + v >> 8;

    /// <summary>The rows of another picture that fall on this one, when its corner is put at a place: how many pixels, and where they start in each.</summary>
    private IEnumerable<(int Count, int From, int To)> Rows(int width, int height, int left, int top)
    {
        int x0 = Math.Max(0, -left), x1 = Math.Min(width, Width - left);
        if (x0 >= x1) yield break;
        for (int y = Math.Max(0, -top); y < Math.Min(height, Height - top); y++) yield return (x1 - x0, y * width + x0, (y + top) * Width + x0 + left);
    }

    /// <summary>Lays a see-through picture over this one.</summary>
    public Layer Lay(Layer top, int left = 0, int down = 0)
    {
        foreach (var (count, from, to) in Rows(top.Width, top.Height, left, down))
        {
            var s = top.Bytes.AsSpan(from * 4, count * 4);
            var d = Bytes.AsSpan(to * 4, count * 4);
            for (int i = 0; i < s.Length; i += 4)
            {
                uint alpha = s[i + 3];
                if (alpha == 0) continue;
                uint sum = alpha * 255 + d[i + 3] * (255 - alpha), mine = alpha * 255 * 255 * 128 / sum, its = 255 * 128 - mine;
                for (int c = i; c < i + 3; c++)
                {
                    uint v = s[c] * mine + d[c] * its + (128 << 7);
                    d[c] = (byte)((v >> 8) + v >> 8 >> 7);
                }
                sum += 128;
                d[i + 3] = (byte)((sum >> 8) + sum >> 8);
            }
        }
        return this;
    }

    /// <summary>Puts another picture in place of this one's pixels, see-through parts and all; where the mask is grey, partly.</summary>
    public Layer Paste(Layer picture, int left = 0, int top = 0, Mask? mask = null)
    {
        foreach (var (count, from, to) in Rows(picture.Width, picture.Height, left, top))
        {
            var s = picture.Bytes.AsSpan(from * 4, count * 4);
            var d = Bytes.AsSpan(to * 4, count * 4);
            if (mask is null)
            {
                s.CopyTo(d);
                continue;
            }
            var m = mask.Bytes.AsSpan(from, count);
            for (int i = 0; i < s.Length; i++) d[i] = (byte)By255(d[i] * (255 - m[i / 4]) + s[i] * m[i / 4] + 128);
        }
        return this;
    }

    /// <summary>Puts one colour on, as strongly as the mask says: how words are written.</summary>
    public Layer Ink(Mask mask, Rgba colour, int left = 0, int top = 0)
    {
        foreach (var (count, from, to) in Rows(mask.Width, mask.Height, left, top))
            for (int x = 0; x < count; x++)
            {
                int m = mask.Bytes[from + x], i = (to + x) * 4;
                if (m == 0) continue;
                int strong = Bytes[i + 3] == 0 ? 255 : m;                      // on clear ground the colour is the ink's own
                Bytes[i] = (byte)By255(Bytes[i] * (255 - strong) + colour.R * strong + 128);
                Bytes[i + 1] = (byte)By255(Bytes[i + 1] * (255 - strong) + colour.G * strong + 128);
                Bytes[i + 2] = (byte)By255(Bytes[i + 2] * (255 - strong) + colour.B * strong + 128);
                Bytes[i + 3] = (byte)By255(Bytes[i + 3] * (255 - m) + colour.A * m + 128);
            }
        return this;
    }

    /// <summary>From one colour or picture to another: the second where the mask is white.</summary>
    public static Layer Blend(Layer first, Layer second, Mask mask) => first.Copy().Paste(second, mask: mask);

    public static Layer Blend(Rgba first, Rgba second, Mask mask) =>
        Blend(new Layer(mask.Width, mask.Height, first), new Layer(mask.Width, mask.Height, second), mask);

    public Layer Crop(int left, int top, int right, int bottom) => new Layer(right - left, bottom - top).Paste(this, -left, -top);

    public Layer Blur(double radius) => new(Width, Height, bytes: Blurring.Blur(Bytes, Width, Height, 4, radius));

    /// <summary>The picture in another size. Clear pixels lend no colour to those beside them.</summary>
    public Layer Resize(int width, int height, Smoothing smoothing = Smoothing.Lanczos)
    {
        if (width == Width && height == Height) return Copy();
        var full = Copy();
        for (int i = 0; i < full.Bytes.Length; i += 4)
            for (int c = 0; c < 3; c++) full.Bytes[i + c] = (byte)By255(full.Bytes[i + c] * full.Bytes[i + 3] + 128);
        var scaled = new Layer(width, height, bytes: Scaling.Resize(full.Bytes, Width, Height, 4, width, height, smoothing));
        for (int i = 0; i < scaled.Bytes.Length; i += 4)
            if (scaled.Bytes[i + 3] is var alpha and not 0 and not 255)
                for (int c = 0; c < 3; c++) scaled.Bytes[i + c] = (byte)Math.Min(255, 255 * scaled.Bytes[i + c] / alpha);
        return scaled;
    }

    public static Layer Load(string path)
    {
        if (!File.Exists(path)) throw new FileNotFoundException($"{path} is missing");
        using var codec = SKCodec.Create(path) ?? throw new InvalidDataException($"{path} is not a picture that can be read");
        return Read(codec, path);
    }

    /// <summary>A picture that is part of another file.</summary>
    public static Layer Read(byte[] file)
    {
        using var data = SKData.CreateCopy(file);
        using var codec = SKCodec.Create(data) ?? throw new InvalidDataException("this is not a picture that can be read");
        return Read(codec, "the picture");
    }

    private static Layer Read(SKCodec codec, string name)
    {
        var info = new SKImageInfo(codec.Info.Width, codec.Info.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
        using var bitmap = new SKBitmap(info);
        if (codec.GetPixels(info, bitmap.GetPixels()) is not (SKCodecResult.Success or SKCodecResult.IncompleteInput))
            throw new InvalidDataException($"{name} is damaged");
        return new(info.Width, info.Height, bytes: bitmap.GetPixelSpan().ToArray());
    }

    public void SavePng(string path)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllBytes(path, Png());
    }

    public byte[] Png()
    {
        using var bitmap = new SKBitmap(new SKImageInfo(Width, Height, SKColorType.Rgba8888, SKAlphaType.Unpremul));
        Bytes.CopyTo(bitmap.GetPixelSpan());
        using var pixels = bitmap.PeekPixels();
        using var file = new MemoryStream();
        return pixels.Encode(file, SKPngEncoderOptions.Default) ? file.ToArray() : throw new IOException("the picture could not be written");
    }
}
