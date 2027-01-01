using System.Text.Json.Nodes;
using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Art;

/// <summary>
/// The theme's versions of the icons of this PC's own programs, in two styles: each icon on a tile in the theme's colours
/// (icons\out\apps), and each icon in the theme's colours itself (icons\out\recolor), which is the one that is put in place.
/// </summary>
public sealed class AppIcons(Palette p) : IStep
{
    /// <summary>The list of the collected icons: the library's own, or the one THEME_ICON_SRC names.</summary>
    public static string List(string build) => Path.Combine(Source(build), "shortcuts.json");

    /// <summary>
    /// The folder THEME_ICON_SRC names, or else the library's own. On a PC the library was not made on, its icons are of no use:
    /// there, the ones that Setup-Theme.ps1 has collected on this PC are taken, if it has.
    /// </summary>
    private static string Source(string build)
    {
        if (Environment.GetEnvironmentVariable("THEME_ICON_SRC") is { Length: > 0 } folder) return folder;
        string own = Path.Combine(Output.Library(build), "shared", "icons"), machine = Path.Combine(own, "machine.txt");
        string here = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "ThemeMania", "icons");
        bool mine = File.Exists(machine) && File.ReadAllText(machine).Trim() == (Environment.GetEnvironmentVariable("COMPUTERNAME") ?? "");
        return !mine && File.Exists(Path.Combine(here, "shortcuts.json")) ? here : own;
    }

    public void Build(string build, Action<string> say)
    {
        string source = Source(build), icons = Path.Combine(build, "icons"), tiles = Path.Combine(icons, "out", "apps"), recoloured = Path.Combine(icons, "out", "recolor");
        var made = JsonNode.Parse(File.ReadAllText(List(build)))!.AsArray()
            .Select(s => (Id: s!["id"]!.GetValue<string>(), Name: s["name"]!.GetValue<string>(), Place: s["loc"]!.GetValue<string>()))
            .Where(s => File.Exists(Path.Combine(source, "src", s.Id + ".png")))
            .AsParallel().AsOrdered().Select(s =>
            {
                var icon = Layer.Load(Path.Combine(source, "src", s.Id + ".png"));
                IReadOnlyList<Layer> pictures = [.. IconFile.Sizes.Select(size => Tile(icon, size))];
                IconFile.Save(Path.Combine(tiles, s.Id + ".ico"), pictures);
                IconFile.Save(Path.Combine(recoloured, s.Id + ".ico"), [.. IconFile.Sizes.Select(size => Recoloured(icon, size))]);
                return (s.Name, s.Place, pictures);
            }).ToList();
        IconFile.Overview(Path.Combine(icons, "preview_tiles.png"),
            [.. made.Where(m => m.Place is "user_desktop" or "public_desktop" or "taskbar").Take(24).Select(m => (m.Name[..Math.Min(14, m.Name.Length)], m.pictures))]);
        say($"{made.Count} app tiles -> {tiles}");
        say($"{made.Count} recoloured icons -> {recoloured}");
    }

    private static int Even(double v) => (int)Math.Round(v, MidpointRounding.ToEven);

    /// <summary>The icon without the empty space (and faint shadow) around it.</summary>
    private static Layer Content(Layer icon)
    {
        int left = icon.Width, top = icon.Height, right = 0, bottom = 0;
        for (int y = 0; y < icon.Height; y++)
            for (int x = 0; x < icon.Width; x++)
                if (icon[x, y].A > 150) (left, top, right, bottom) = (Math.Min(left, x), Math.Min(top, y), Math.Max(right, x + 1), y + 1);
        return right == 0 ? icon : icon.Crop(left, top, right, bottom);
    }

    /// <summary>The size of the icon in a square of <paramref name="size"/>: a small one is not made much larger, which would blur it.</summary>
    private static (int Width, int Height) Fitted(Layer art, int size, double small, double usual)
    {
        int box = Even(size * (Math.Max(art.Width, art.Height) < 100 ? small : usual));
        double k = Math.Min((double)box / art.Width, (double)box / art.Height);
        return (Math.Max(1, Even(art.Width * k)), Math.Max(1, Even(art.Height * k)));
    }

    /// <summary>The icon on a dark rounded tile with an outline in the signature gradient.</summary>
    public Layer Tile(Layer icon, int size)
    {
        var c = new Canvas(256, 256, size / 256.0, p.GradientSharp);
        const double Margin = 256 * 0.035, Radius = 256 * 0.22;
        SystemIcons.Body(p, c, (m, fill, outline, width) => m.RoundRect(Margin, Margin, 256 - Margin, 256 - Margin, Radius, fill, outline, width), SystemIcons.Stroke(size, 7), p.Bg3, p.Bg1);
        c.Tint(p.Green, p.GradEnd, 26, 8, Way.Slant);
        var (tile, art) = (c.Done(), Content(icon));
        var (w, h) = Fitted(art, size, 0.56, 0.70);
        art = art.Resize(w, h);
        if (size >= 48)                                                        // a soft shadow lifts the icon off the tile
            tile.Lay(new Layer(w, h).WithAlpha(art.Alpha.With(v => v * 90 / 255)).Blur(size / 80.0), (size - w) / 2, (size - h) / 2 + Math.Max(1, size / 64));
        return tile.Lay(art, (size - w) / 2, (size - h) / 2);
    }

    /// <summary>The icon in the theme's colours, with a thin rim in the signature gradient that ties the set together.</summary>
    public Layer Recoloured(Layer icon, int size)
    {
        var art = Content(icon);
        var (w, h) = Fitted(art, size, 0.78, 0.92);
        art = Recolour(art).Resize(w, h);
        var made = new Layer(size, size);
        int left = (size - w) / 2, top = (size - h) / 2;
        if (size >= 24)
        {
            var solid = new Layer(size, size).Paste(art, left, top).Alpha.With(v => v > 110 ? 255 : 0);
            var ring = solid.Grow(Math.Max(1, Even(size / 48.0))).With(solid, (around, inside) => around - inside);
            var slant = Mask.Down.Resize(size, size).With(Mask.Right.Resize(size, size), (a, b) => (a + b) / 2);
            made.Lay(Layer.Blend(p.GreenHi.With(255), p.GradEndHi.With(255), slant).WithAlpha(ring.With(v => v * 200 / 255)));
        }
        return made.Lay(art, left, top);
    }

    private static double Turn(double hue) => hue - Math.Floor(hue);

    /// <summary>
    /// Every pixel keeps its brightness and shading. Its hue moves onto the line between two of the theme's hues: warm colours
    /// to one, cool colours to the other, so that icons keep their contrast. Greys pick up a faint wash of both.
    /// </summary>
    private Layer Recolour(Layer icon)
    {
        var r = p.Recolour;
        double warm = r.WarmHue / 360, cool = r.CoolHue / 360, span = r.Direction > 0 ? Turn(cool - warm) : -Turn(warm - cool);
        return Layer.Make(icon.Width, icon.Height, (x, y) =>
        {
            var c = icon[x, y];
            double red = c.R / 255.0, green = c.G / 255.0, blue = c.B / 255.0;
            double high = Math.Max(red, Math.Max(green, blue)), range = high - Math.Min(red, Math.Min(green, blue));
            double hue = range <= 1e-6 ? 0 : blue == high ? (red - green) / range + 4 : green == high ? (blue - red) / range + 2 : Turn((green - blue) / range / 6) * 6;
            double saturation = high > 0 ? range / Math.Max(high, 1e-6) : 0, value = high;
            hue /= 6;
            if (saturation <= 0.08)
            {
                double across = (x / (double)Math.Max(icon.Width - 1, 1) + y / (double)Math.Max(icon.Height - 1, 1)) / 2;
                hue = Turn(cool + across * Turn(warm - cool));
                saturation = 0.10;
            }
            else
            {
                double f = (1 + Math.Cos(2 * Math.PI * (hue - r.SplitHue / 360))) / 2;             // 0 = warm, 1 = cool
                f = f * f * (3 - 2 * f);                                                           // pushed towards the two ends
                f = f * f * (3 - 2 * f);
                hue = Turn(warm + f * span);
                saturation = Math.Clamp(saturation * 1.1 + 0.08, 0, 0.95) * (1 - f * (1 - r.CoolSaturation));
                value *= 1 - f * (1 - r.CoolValue);
            }
            return Colour(hue, saturation, value, c.A);
        });
    }

    private static Rgba Colour(double hue, double saturation, double value, int alpha)
    {
        double part = hue * 6 - Math.Floor(hue * 6);
        double p = value * (1 - saturation), q = value * (1 - saturation * part), t = value * (1 - saturation * (1 - part));
        var (r, g, b) = ((int)Math.Floor(hue * 6) % 6) switch { 0 => (value, t, p), 1 => (q, value, p), 2 => (p, value, t), 3 => (p, q, value), 4 => (t, p, value), _ => (value, p, q) };
        return new(Even(r * 255), Even(g * 255), Even(b * 255), alpha);
    }
}
