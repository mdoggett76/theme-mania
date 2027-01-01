using System.Runtime.CompilerServices;
using System.Runtime.Intrinsics;
using System.Runtime.Intrinsics.X86;

namespace ThemeMania.Builder.Drawing;

/// <summary>
/// Which place of a picture a pixel of the new one shows: X = X0 + XRight * x + XDown * y + XBoth * x * y, and Y likewise. A
/// window on the picture at some scale, or a tile whose four corners were moved.
/// </summary>
internal readonly record struct Place(double X0, double XRight, double XDown, double XBoth, double Y0, double YRight, double YDown, double YBoth)
{
    public static Place Window(double scale, double left, double top) => new(left, scale, 0, 0, top, 0, scale, 0);

    /// <summary>A tile of this size that shows what is between four places of the picture: top left, bottom left, bottom right, top right.</summary>
    public static Place Tile(int width, int height, (double X, double Y) a, (double X, double Y) b, (double X, double Y) c, (double X, double Y) d)
    {
        double right = 1.0 / width, down = 1.0 / height;
        return new(a.X, (d.X - a.X) * right, (b.X - a.X) * down, (c.X - b.X - d.X + a.X) * right * down,
            a.Y, (d.Y - a.Y) * right, (b.Y - a.Y) * down, (c.Y - b.Y - d.Y + a.Y) * right * down);
    }
}

/// <summary>Moving, scaling and bending a picture smoothly (by bicubic steps between its pixels), as Pillow does it.</summary>
internal static class Bending
{
    private const int Channels = 3;

    /// <summary>Draws one tile of the new picture. Places outside the old one stay black.</summary>
    public static void Draw(Picture from, Picture to, int left, int top, int right, int bottom, Place place)
    {
        for (int y = top; y < bottom; y++)
            for (int x = left; x < right; x++)
            {
                double u = x - left + 0.5, v = y - top + 0.5;
                double px = place.X0 + place.XRight * u + place.XDown * v + place.XBoth * u * v, py = place.Y0 + place.YRight * u + place.YDown * v + place.YBoth * u * v;
                if (px < 0 || px >= from.Width || py < 0 || py >= from.Height) continue;
                Pixel(from, px - 0.5, py - 0.5, to.Bytes.AsSpan((y * to.Width + x) * Channels, Channels));
            }
    }

    private static void Pixel(Picture from, double px, double py, Span<byte> to)
    {
        int width = from.Width, height = from.Height, x = (int)Math.Floor(px), y = (int)Math.Floor(py);
        double dx = px - x, dy = py - y;
        int a = Math.Clamp(x - 1, 0, width - 1) * Channels, b = Math.Clamp(x, 0, width - 1) * Channels, c = Math.Clamp(x + 1, 0, width - 1) * Channels, d = Math.Clamp(x + 2, 0, width - 1) * Channels;
        var bytes = from.Bytes;
        Vector256<double> Row(int line)
        {
            int start = Math.Clamp(line, 0, height - 1) * width * Channels;
            return Between(Read(bytes, start + a), Read(bytes, start + b), Read(bytes, start + c), Read(bytes, start + d), dx);
        }
        var sum = Between(Row(y - 1), Row(y), Row(y + 1), Row(y + 2), dy);
        for (int i = 0; i < Channels; i++) to[i] = (byte)Math.Clamp(sum[i], 0, 255);
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static Vector256<double> Read(byte[] bytes, int at) => Sse41.IsSupported && Avx.IsSupported && at + 4 <= bytes.Length
        ? Avx.ConvertToVector256Double(Sse41.ConvertToVector128Int32(Vector128.CreateScalarUnsafe(Unsafe.ReadUnaligned<uint>(ref bytes[at])).AsByte()))
        : Vector256.Create(bytes[at], bytes[at + 1], bytes[at + 2], 0.0);

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    private static Vector256<double> Between(Vector256<double> a, Vector256<double> b, Vector256<double> c, Vector256<double> d, double part)
    {
        var p2 = c - a;
        var p3 = Vector256.Create(2.0) * (a - b) + c - d;
        var p4 = b - a - c + d;
        var t = Vector256.Create(part);
        return b + t * (p2 + t * (p3 + t * p4));
    }
}
