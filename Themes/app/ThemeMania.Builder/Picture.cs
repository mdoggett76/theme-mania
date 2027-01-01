using SkiaSharp;
using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder;

/// <summary>
/// A picture without see-through parts, and the little that the builders do with one. Reading and writing files is
/// Skia's work, the library the app's own window is drawn with; making a picture smaller is done here, the way the
/// Python engine's Pillow does it, so that the themes look as they always have.
/// </summary>
public sealed class Picture(int width, int height)
{
    private const int Channels = 3;

    private byte[] _bytes = new byte[width * height * Channels];

    public Picture(int width, int height, byte[] bytes) : this(width, height) => _bytes = bytes;

    /// <summary>Red, green and blue of each pixel, row by row.</summary>
    public byte[] Bytes => _bytes;

    public int Width => width;
    public int Height => height;

    public Rgb this[int x, int y]
    {
        get => (y * width + x) * Channels is var i ? new(_bytes[i], _bytes[i + 1], _bytes[i + 2]) : default;
        set
        {
            int i = (y * width + x) * Channels;
            (_bytes[i], _bytes[i + 1], _bytes[i + 2]) = ((byte)value.R, (byte)value.G, (byte)value.B);
        }
    }

    /// <summary>A picture's size, without reading the whole of it; null when it is not a picture.</summary>
    public static (int Width, int Height)? SizeOf(string path)
    {
        using var codec = SKCodec.Create(path);
        return codec is null ? null : (codec.Info.Width, codec.Info.Height);
    }

    /// <summary>Reads a PNG, JPEG, WebP, BMP or GIF. See-through parts are dropped, colour profiles are not looked at.</summary>
    public static Picture Load(string path) => Load(path, upright: false, onBlack: false);

    /// <summary>Reads someone's own picture: turned the way the camera was held and, if asked, with black behind its see-through parts.</summary>
    public static Picture LoadUpright(string path, bool onBlack = false) => Load(path, upright: true, onBlack);

    private static Picture Load(string path, bool upright, bool onBlack)
    {
        if (!File.Exists(path)) throw new FileNotFoundException($"{path} is missing");
        using var codec = SKCodec.Create(path) ?? throw new InvalidDataException($"{path} is not a picture that can be read");
        var info = new SKImageInfo(codec.Info.Width, codec.Info.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
        using var bitmap = new SKBitmap(info);
        if (codec.GetPixels(info, bitmap.GetPixels()) is not (SKCodecResult.Success or SKCodecResult.IncompleteInput))
            throw new InvalidDataException($"{path} is damaged");
        var picture = new Picture(info.Width, info.Height);
        var from = bitmap.GetPixelSpan();
        for (int i = 0, o = 0; o < picture._bytes.Length; i += 4, o += Channels)
        {
            from.Slice(i, Channels).CopyTo(picture._bytes.AsSpan(o));
            if (onBlack && from[i + 3] is var alpha and < 255)
                for (int c = o; c < o + Channels; c++) picture._bytes[c] = (byte)Math.Round(picture._bytes[c] * alpha / 255.0);
        }
        return upright ? picture.Turned(codec.EncodedOrigin) : picture;
    }

    /// <summary>A picture that was stored lying down or mirrored, as it is meant to be seen.</summary>
    private Picture Turned(SKEncodedOrigin stored)
    {
        if (stored is SKEncodedOrigin.TopLeft or SKEncodedOrigin.Default) return this;
        bool lying = stored is SKEncodedOrigin.LeftTop or SKEncodedOrigin.RightTop or SKEncodedOrigin.RightBottom or SKEncodedOrigin.LeftBottom;
        var (w, h) = lying ? (height, width) : (width, height);
        var turned = new Picture(w, h);
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                turned[x, y] = stored switch
                {
                    SKEncodedOrigin.TopRight => this[width - 1 - x, y],
                    SKEncodedOrigin.BottomRight => this[width - 1 - x, height - 1 - y],
                    SKEncodedOrigin.BottomLeft => this[x, height - 1 - y],
                    SKEncodedOrigin.LeftTop => this[y, x],
                    SKEncodedOrigin.RightTop => this[y, height - 1 - x],
                    SKEncodedOrigin.RightBottom => this[width - 1 - y, height - 1 - x],
                    _ => this[width - 1 - y, x],
                };
        return turned;
    }

    public void SavePng(string path) => Save(path, (pixels, file) => pixels.Encode(file, SKPngEncoderOptions.Default));

    /// <param name="fullColour">keeps the colour of every pixel; otherwise one colour serves four, as most JPEGs do</param>
    public void SaveJpeg(string path, int quality, bool fullColour = false)
    {
        using var file = File.Create(path);
        file.Write(Jpeg(quality, fullColour));
    }

    public byte[] Jpeg(int quality, bool fullColour = false)
    {
        using var data = new MemoryStream();
        Save(data, (pixels, file) => pixels.Encode(file, new SKJpegEncoderOptions(quality,
            fullColour ? SKJpegEncoderDownsample.Downsample444 : SKJpegEncoderDownsample.Downsample420, SKJpegEncoderAlphaOption.Ignore)));
        return data.ToArray();
    }

    private void Save(string path, Func<SKPixmap, Stream, bool> encode)
    {
        using var file = File.Create(path);
        Save(file, encode);
    }

    private void Save(Stream file, Func<SKPixmap, Stream, bool> encode)
    {
        using var bitmap = new SKBitmap(new SKImageInfo(width, height, SKColorType.Rgba8888, SKAlphaType.Opaque));
        var to = bitmap.GetPixelSpan();
        for (int i = 0, o = 0; i < _bytes.Length; i += Channels, o += 4)
        {
            _bytes.AsSpan(i, Channels).CopyTo(to[o..]);
            to[o + 3] = 255;
        }
        using var pixels = bitmap.PeekPixels();
        if (!encode(pixels, file)) throw new IOException("the picture could not be written");
    }

    public Picture Crop(int left, int top, int newWidth, int newHeight)
    {
        var part = new Picture(newWidth, newHeight);
        for (int y = 0; y < newHeight; y++)
            _bytes.AsSpan(((top + y) * width + left) * Channels, newWidth * Channels).CopyTo(part._bytes.AsSpan(y * newWidth * Channels));
        return part;
    }

    /// <summary>The picture scaled to fill a size exactly, keeping its shape: the overhang is cut off equally on both sides.</summary>
    public Picture Cover(int newWidth, int newHeight)
    {
        double k = Math.Max((double)newWidth / width, (double)newHeight / height);
        var scaled = Resize(Math.Max(newWidth, (int)Math.Round(width * k)), Math.Max(newHeight, (int)Math.Round(height * k)));
        return scaled.Crop((scaled.Width - newWidth) / 2, (scaled.Height - newHeight) / 2, newWidth, newHeight);
    }

    public Picture Resize(int newWidth, int newHeight, Smoothing smoothing = Smoothing.Lanczos) =>
        new(newWidth, newHeight, Scaling.Resize(_bytes, width, height, Channels, newWidth, newHeight, smoothing));

    /// <summary>The middle of the picture, in the shape of the new size and filling it: cut first, to parts of a pixel, and scaled once.</summary>
    public Picture Fill(int newWidth, int newHeight, Smoothing smoothing = Smoothing.Lanczos)
    {
        double have = (double)width / height, want = (double)newWidth / newHeight;
        double wide = have > want ? want * height : width, high = have < want ? width / want : height;
        return new(newWidth, newHeight, Scaling.Resize(_bytes, width, height, Channels, newWidth, newHeight, smoothing,
            new((width - wide) * 0.5, (height - high) * 0.5, wide, high)));
    }

    /// <summary>The picture in a small size for looking at its colours: no larger than this either way, never enlarged.</summary>
    public Picture Small(int most)
    {
        if (width <= most && height <= most) return this;
        double shape = (double)width / height;
        int Nearest(double number, Func<int, double> off) =>
            Math.Max(1, off((int)Math.Floor(number)) <= off((int)Math.Ceiling(number)) ? (int)Math.Floor(number) : (int)Math.Ceiling(number));
        int w = shape <= 1 ? Nearest(most * shape, n => Math.Abs(shape - (double)n / most)) : most;
        int h = shape <= 1 ? most : Nearest(most / shape, n => n == 0 ? 0 : Math.Abs(shape - (double)most / n));
        int across = Math.Max(1, (int)((double)width / w / 2)), down = Math.Max(1, (int)((double)height / h / 2));
        if (across == 1 && down == 1) return Resize(w, h, Smoothing.Bicubic);
        int lessWide = (width + across - 1) / across, lessHigh = (height + down - 1) / down;
        return new(w, h, Scaling.Resize(Scaling.Reduce(_bytes, width, height, Channels, across, down), lessWide, lessHigh, Channels, w, h, Smoothing.Bicubic,
            new(0, 0, (double)width / across, (double)height / down)));
    }

    public Picture Blur(double radius) => new(width, height, Blurring.Blur(_bytes, width, height, Channels, radius));

    /// <summary>How light each pixel is.</summary>
    public Mask Lightness()
    {
        var mask = new Mask(width, height);
        for (int i = 0, o = 0; o < mask.Bytes.Length; i += Channels, o++)
            mask.Bytes[o] = (byte)(_bytes[i] * 19595 + _bytes[i + 1] * 38470 + _bytes[i + 2] * 7471 + 0x8000 >> 16);
        return mask;
    }
}
