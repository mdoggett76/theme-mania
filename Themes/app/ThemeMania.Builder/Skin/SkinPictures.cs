using System.Buffers.Binary;
using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Skin;

/// <summary>
/// The two kinds of picture a skin has: .tga (Targa), with see-through parts, and .bmp, where pure magenta stands for
/// see-through. Skia reads no Targa files, and takes the spare byte of a 32-bit .bmp for how solid it is, so both are read here.
/// </summary>
public static class SkinPictures
{
    public static readonly Rgba Magenta = new(255, 0, 255, 255);

    public static void Save(string path, Layer picture)
    {
        if (Path.GetExtension(path).Equals(".bmp", StringComparison.OrdinalIgnoreCase)) SaveBmp(path, picture);
        else SaveTga(path, picture);
    }

    /// <summary>32 bits for each pixel, not packed, from the bottom row up.</summary>
    private static void SaveTga(string path, Layer picture)
    {
        using var file = new BinaryWriter(File.Create(path));
        file.Write([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
        file.Write((ushort)picture.Width);
        file.Write((ushort)picture.Height);
        file.Write([32, 8]);
        for (int y = picture.Height - 1; y >= 0; y--)
            for (int x = 0; x < picture.Width; x++)
            {
                var c = picture[x, y];
                file.Write(c.B | c.G << 8 | c.R << 16 | c.A << 24);
            }
        file.Write(new byte[8]);
        file.Write("TRUEVISION-XFILE.\0"u8);
    }

    /// <summary>24 bits for each pixel, from the bottom row up; each row is filled up to a multiple of 4 bytes.</summary>
    private static void SaveBmp(string path, Layer picture)
    {
        int stride = picture.Width * 3 + 3 & ~3, size = stride * picture.Height;
        const int Start = 54, PerMetre = 3780;                                 // 96 dots to the inch
        using var file = new BinaryWriter(File.Create(path));
        file.Write("BM"u8);
        foreach (int value in new[] { Start + size, 0, Start, 40, picture.Width, picture.Height, 1 | 24 << 16, 0, size, PerMetre, PerMetre, 0, 0 }) file.Write(value);
        for (int y = picture.Height - 1; y >= 0; y--)
        {
            for (int x = 0; x < picture.Width; x++)
            {
                var c = picture[x, y];
                file.Write([(byte)c.B, (byte)c.G, (byte)c.R]);
            }
            file.Write(new byte[stride - picture.Width * 3]);
        }
    }

    public static Layer Load(string path)
    {
        byte[] file = File.ReadAllBytes(path);
        try
        {
            return file is [(byte)'B', (byte)'M', ..] ? ReadBmp(file) ?? Layer.Load(path)
                : Path.GetExtension(path).Equals(".tga", StringComparison.OrdinalIgnoreCase) ? ReadTga(file) : Layer.Load(path);
        }
        catch (Exception e) when (e is IndexOutOfRangeException or ArgumentException)
        {
            throw new InvalidDataException($"{path} is damaged, or a kind of picture that can not be read");
        }
    }

    private static int Word(byte[] file, int at) => BinaryPrimitives.ReadUInt16LittleEndian(file.AsSpan(at));
    private static int Number(byte[] file, int at) => BinaryPrimitives.ReadInt32LittleEndian(file.AsSpan(at));

    /// <summary>A colour of 16, 24 or 32 bits. Of 16 bits, each part has five, made eight by repeating them.</summary>
    private static Rgba Colour(byte[] file, int at, int bytes, bool alpha)
    {
        if (bytes > 2) return new(file[at + 2], file[at + 1], file[at], alpha && bytes == 4 ? file[at + 3] : 255);
        int v = Word(file, at);
        int Part(int shift) => (v >> shift & 31) * 255 / 31;
        return new(Part(10), Part(5), Part(0), 255);
    }

    /// <summary>A plain .bmp, with or without a colour table; null when it is packed or has colours of its own making, which Skia can read.</summary>
    private static Layer? ReadBmp(byte[] file)
    {
        int start = Number(file, 10), header = Number(file, 14), width = Number(file, 18), height = Number(file, 22), bits = Word(file, 28);
        if (header < 40 || Number(file, 30) != 0) return null;
        int table = 14 + header, stride = (width * bits + 31) / 32 * 4, rows = Math.Abs(height);
        return Layer.Make(width, rows, (x, y) =>
        {
            int row = start + (height > 0 ? rows - 1 - y : y) * stride;
            if (bits > 8) return Colour(file, row + x * bits / 8, bits / 8, alpha: false);
            int index = file[row + x * bits / 8] >> 8 - bits - x * bits % 8 & (1 << bits) - 1;
            return Colour(file, table + index * 4, 4, alpha: false);
        });
    }

    /// <summary>A .tga of any kind: with a colour table, in full colour or in greys, and packed (equal pixels told once) or not.</summary>
    private static Layer ReadTga(byte[] file)
    {
        int kind = file[2], first = Word(file, 3), entries = Word(file, 5), entry = (file[7] + 7) / 8, width = Word(file, 12), height = Word(file, 14);
        int bytes = (file[16] + 7) / 8, table = 18 + file[0], at = table + (file[1] == 1 ? entries * entry : 0);
        bool packed = kind > 8, down = (file[17] & 0x20) != 0;
        kind &= 7;
        if (kind is < 1 or > 3) throw new ArgumentException("not a picture");
        Rgba Pixel(int from) => kind switch
        {
            1 => Colour(file, table + (file[from] - first) * entry, entry, alpha: true),
            2 => Colour(file, from, bytes, alpha: true),
            _ => new(file[from], file[from], file[from], bytes == 2 ? file[from + 1] : 255),
        };
        var picture = new Layer(width, height);
        for (int i = 0; i < width * height;)
        {
            int count = packed ? (file[at] & 127) + 1 : width * height;
            bool same = packed && file[at] > 127;
            if (packed) at++;
            for (int n = 0; n < count && i < width * height; n++, i++)
            {
                picture[i % width, down ? i / width : height - 1 - i / width] = Pixel(at);
                if (!same) at += bytes;
            }
            if (same) at += bytes;
        }
        return picture;
    }

    // ---------------------------------------------------------------- putting pictures together
    /// <summary>A button's looks, one beside the other, as WindowBlinds wants them.</summary>
    public static Layer Beside(params IReadOnlyList<Layer> pictures)
    {
        var strip = new Layer(pictures[0].Width * pictures.Count, pictures[0].Height);
        for (int i = 0; i < pictures.Count; i++) strip.Paste(pictures[i], i * pictures[0].Width);
        return strip;
    }

    public static Layer Below(params IReadOnlyList<Layer> pictures)
    {
        var strip = new Layer(pictures[0].Width, pictures[0].Height * pictures.Count);
        for (int i = 0; i < pictures.Count; i++) strip.Paste(pictures[i], 0, i * pictures[0].Height);
        return strip;
    }

    /// <summary>A quarter turn to the left.</summary>
    public static Layer Turned(Layer picture) => Layer.Make(picture.Height, picture.Width, (x, y) => picture[picture.Width - 1 - y, x]);
}
