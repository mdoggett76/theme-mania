using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Art;

/// <summary>Windows' .ico files: one picture in several sizes, each kept as a PNG.</summary>
public static class IconFile
{
    /// <summary>The sizes the theme's icons have: what Windows shows at 100 to 200%, in lists, on the desktop and as large icons.</summary>
    public static readonly int[] Sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256];

    public static void Save(string path, IReadOnlyList<Layer> pictures)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        using var file = new BinaryWriter(File.Create(path));
        var pngs = pictures.Select(p => p.Png()).ToArray();
        file.Write((ushort)0);
        file.Write((ushort)1);
        file.Write((ushort)pictures.Count);
        int at = 6 + 16 * pictures.Count;
        for (int i = 0; i < pictures.Count; i++)
        {
            file.Write((byte)pictures[i].Width);                               // 256 is written as 0
            file.Write((byte)pictures[i].Height);
            file.Write((ushort)0);
            file.Write((ushort)0);
            file.Write((ushort)32);
            file.Write(pngs[i].Length);
            file.Write(at);
            at += pngs[i].Length;
        }
        foreach (var png in pngs) file.Write(png);
    }

    /// <summary>An icon as a picture this large, made from the size in the file that is nearest above (or else the largest).</summary>
    public static Layer Load(string path, int size)
    {
        byte[] file = File.ReadAllBytes(path);
        var kept = Enumerable.Range(0, BitConverter.ToUInt16(file, 4)).Select(i => 6 + 16 * i)
            .Select(at => (Width: file[at] == 0 ? 256 : file[at], Length: BitConverter.ToInt32(file, at + 8), Start: BitConverter.ToInt32(file, at + 12))).OrderBy(p => p.Width).ToList();
        var nearest = kept.FirstOrDefault(p => p.Width >= size) is { Length: > 0 } above ? above : kept[^1];
        return Layer.Read(file.AsSpan(nearest.Start, nearest.Length).ToArray()).Resize(size, size);
    }

    /// <summary>An overview of icons, two beside each other, with their names and a few of their sizes.</summary>
    public static void Overview(string path, IReadOnlyList<(string Name, IReadOnlyList<Layer> Pictures)> icons)
    {
        int[] show = [16, 24, 32, 48, 96];
        int width = show.Sum() + 12 * show.Length + 10;
        const int Height = 110;
        var sheet = new Layer(width * 2, Height * ((icons.Count + 1) / 2) + 4, new(11, 13, 16, 255));
        using var words = new Words("segoeui.ttf", 11);
        for (int i = 0; i < icons.Count; i++)
        {
            int x = i % 2 * width + 6, y = i / 2 * Height;
            words.Write(sheet, icons[i].Name, x, y + 3 + words.Above, new(200, 200, 200, 255));
            foreach (int size in show)
            {
                sheet.Lay(icons[i].Pictures[Array.IndexOf(Sizes, size)], x, y + 18 + (96 - size) / 2);
                x += size + 12;
            }
        }
        sheet.SavePng(path);
    }
}
