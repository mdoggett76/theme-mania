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
    public static Picture Load(string path)
    {
        if (!File.Exists(path)) throw new FileNotFoundException($"{path} is missing");
        using var codec = SKCodec.Create(path) ?? throw new InvalidDataException($"{path} is not a picture that can be read");
        var info = new SKImageInfo(codec.Info.Width, codec.Info.Height, SKColorType.Rgba8888, SKAlphaType.Unpremul);
        using var bitmap = new SKBitmap(info);
        if (codec.GetPixels(info, bitmap.GetPixels()) is not (SKCodecResult.Success or SKCodecResult.IncompleteInput))
            throw new InvalidDataException($"{path} is damaged");
        var picture = new Picture(info.Width, info.Height);
        var from = bitmap.GetPixelSpan();
        for (int i = 0, o = 0; o < picture._bytes.Length; i += 4, o += Channels) from.Slice(i, Channels).CopyTo(picture._bytes.AsSpan(o));
        return picture;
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

    public Picture Resize(int newWidth, int newHeight) =>
        new(newWidth, newHeight) { _bytes = Scaling.Resize(_bytes, width, height, Channels, newWidth, newHeight) };
}
