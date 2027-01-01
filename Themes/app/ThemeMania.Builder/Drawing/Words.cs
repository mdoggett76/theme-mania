using System.Buffers.Binary;
using SkiaSharp;

namespace ThemeMania.Builder.Drawing;

/// <summary>
/// Words in one of Windows' own fonts, drawn from the letters' outlines. Heights are read from the font file, so that the
/// words stand where they always did, whatever program library reads the font.
/// </summary>
public sealed class Words : IDisposable
{
    private readonly SKTypeface _face;
    private readonly SKFont _font;

    /// <param name="file">the font's file in Windows' font folder; without it, the PC's usual font is used</param>
    /// <param name="size">the size in pixels</param>
    public Words(string file, int size)
    {
        string path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Fonts), file);
        _face = (File.Exists(path) ? SKTypeface.FromFile(path) : null) ?? SKTypeface.Default;
        _font = new(_face, size) { Hinting = SKFontHinting.None, Subpixel = true, LinearMetrics = true, Edging = SKFontEdging.Antialias };
        (Above, Below) = Heights(size);
    }

    /// <summary>From the line the letters stand on to the top of the tallest (Above) and the foot of the lowest (Below), in pixels.</summary>
    public int Above { get; }
    public int Below { get; }

    private (int, int) Heights(int size)
    {
        static uint Tag(string name) => name.Aggregate(0u, (tag, c) => tag << 8 | c);
        if (!_face.TryGetTableData(Tag("hhea"), out byte[] lines) || !_face.TryGetTableData(Tag("head"), out byte[] head))
            return ((int)Math.Ceiling(-_font.Metrics.Ascent), (int)Math.Ceiling(_font.Metrics.Descent));
        double unit = (double)size / BinaryPrimitives.ReadUInt16BigEndian(head.AsSpan(18));
        double above = BinaryPrimitives.ReadInt16BigEndian(lines.AsSpan(4)) * unit, below = -BinaryPrimitives.ReadInt16BigEndian(lines.AsSpan(6)) * unit;
        bool whole = (BinaryPrimitives.ReadUInt16BigEndian(head.AsSpan(16)) & 8) != 0;             // the font asks for its heights in whole pixels
        return whole ? ((int)Math.Round(above), (int)Math.Round(below)) : ((int)Math.Ceiling(above), (int)Math.Ceiling(below));
    }

    /// <summary>Where each letter starts, from the start of the words, and where the last one ends. Pairs such as "TA" stand closer.</summary>
    private float[] Places(ushort[] letters)
    {
        var widths = _font.GetGlyphWidths(letters);
        var closer = _face.GetKerningPairAdjustments(letters);
        var places = new float[letters.Length + 1];
        for (int i = 0; i < letters.Length; i++)
            places[i + 1] = places[i] + widths[i] + (i < closer.Length ? closer[i] * _font.Size / _face.UnitsPerEm : 0);
        return places;
    }

    public double Width(string text) => Places(_font.GetGlyphs(text))[^1];

    /// <summary>Writes on a picture. <paramref name="y"/> is the line the letters stand on.</summary>
    public void Write(Layer on, string text, double x, double y, Rgba colour) => on.Ink(Shape(on.Width, on.Height, text, x, y), colour);

    /// <summary>Where words cover a picture of a size. With <paramref name="border"/> the letters are that many pixels fatter all around.</summary>
    public Mask Shape(int width, int height, string text, double x, double y, int border = 0)
    {
        var letters = _font.GetGlyphs(text);
        var places = Places(letters);
        using var bitmap = new SKBitmap(new SKImageInfo(width, height, SKColorType.Alpha8, SKAlphaType.Premul));
        using (var canvas = new SKCanvas(bitmap))
        using (var paint = new SKPaint { Color = SKColors.White, IsAntialias = true, StrokeWidth = border * 2, StrokeJoin = SKStrokeJoin.Round,
                                         Style = border > 0 ? SKPaintStyle.StrokeAndFill : SKPaintStyle.Fill })
        {
            canvas.Clear(SKColors.Transparent);
            for (int i = 0; i < letters.Length; i++)
            {
                using var outline = _font.GetGlyphPath(letters[i]);
                if (outline is null) continue;
                outline.Transform(SKMatrix.CreateTranslation((float)x + places[i], (float)y));
                canvas.DrawPath(outline, paint);
            }
        }
        var mask = new Mask(width, height);
        var from = bitmap.GetPixelSpan();
        for (int row = 0; row < height; row++) from.Slice(row * bitmap.RowBytes, width).CopyTo(mask.Bytes.AsSpan(row * width));
        return mask;
    }

    public void Dispose()
    {
        _font.Dispose();
        _face.Dispose();
    }
}
