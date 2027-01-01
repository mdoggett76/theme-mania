using System.IO.Compression;
using System.Text;
using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Art;

/// <summary>
/// Stardock CursorFX's .CursorFX files. Stardock does not describe them; this was worked out from the themes it installs.
///
/// A file is a header of 184 bytes and then its body, packed with zlib. The header: 1, 184, the body's size, 2003; a copyright
/// line at 0x10; 1 at 0x68 and at 0x74; the packed size at 0x78; and from 0x88 six pairs (length, end) for the words that start
/// the body (name, author, version, site, mail, other: UTF-16, each ending in a nought). All else is nought.
///
/// Then the pointers, each with a header of 88 bytes, which Record.Write names. The pictures of a moving one stand side by side.
/// Their pixels are blue, green, red, alpha, from the bottom row up.
///
/// The pointers' numbers: 0 normal, 1 help, 2 working, 3 busy, 4 precision, 5 text, 6 handwriting, 7 unavailable, 8 and 9 resize
/// up and down, 10 and 11 across, 12 and 13 from top left, 14 and 15 from top right, 16 move, 17 alternate, 18 link.
/// </summary>
public static class CursorFx
{
    private const int HeaderSize = 184, RecordSize = 88;

    /// <param name="Time">how long each picture of a moving pointer shows, in thousandths of a second</param>
    /// <param name="Scale">the screen scale it is for: 1 for 100%</param>
    public sealed record Record(int Id, Layer Pictures, int Frames, int Time, (int X, int Y) PointsAt, double Scale)
    {
        internal void Write(BinaryWriter to)
        {
            int size = Pictures.Bytes.Length;
            foreach (int value in new[] { 2, RecordSize, RecordSize + size, 3, Id, 1, 0, Frames, Pictures.Width, Pictures.Height, Time, Frames > 1 ? 2 : 0, 0,
                                          PointsAt.X, PointsAt.Y, RecordSize, size, RecordSize, 0, 0 }) to.Write(value);
            to.Write(Scale);
            for (int y = Pictures.Height - 1; y >= 0; y--)
                for (int x = 0; x < Pictures.Width; x++)
                {
                    var c = Pictures[x, y];
                    to.Write(c.B | c.G << 8 | c.R << 16 | c.A << 24);
                }
        }
    }

    public static void Write(string path, IEnumerable<Record> pointers, string name, string author, string version)
    {
        var words = new[] { name, author, version, "", "", "" }.Select(w => w == "" ? [] : Encoding.Unicode.GetBytes(w + "\0")).ToArray();
        using var body = new MemoryStream();
        using var writer = new BinaryWriter(body);
        foreach (var word in words) writer.Write(word);
        foreach (var pointer in pointers) pointer.Write(writer);
        writer.Flush();
        using var packed = new MemoryStream();
        using (var zip = new ZLibStream(packed, CompressionLevel.SmallestSize, leaveOpen: true)) body.WriteTo(zip);

        var header = new byte[HeaderSize];
        void Put(int at, int value) => BitConverter.TryWriteBytes(header.AsSpan(at), value);
        Put(0, 1);
        Put(4, HeaderSize);
        Put(8, (int)body.Length);
        Put(12, 2003);
        Encoding.Latin1.GetBytes("Copyright \u00a9 2007-2013 Stardock Corporation").CopyTo(header, 0x10);
        Put(0x68, 1);
        Put(0x74, 1);
        Put(0x78, (int)packed.Length);
        for (int i = 0, end = 0; i < words.Length; i++)
        {
            Put(0x88 + 8 * i, words[i].Length);
            Put(0x8c + 8 * i, end += words[i].Length);
        }
        using var file = File.Create(path);
        file.Write(header);
        packed.WriteTo(file);
    }
}
