using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;
using ThemeMania.Builder.Art;
using ThemeMania.Builder.Drawing;
using ThemeMania.Builder.Skin;

namespace ThemeMania.Tests;

/// <summary>
/// The artwork, emblems, icons, cursor and window skin. Python-pictures.json holds what the Python they replaced drew: each
/// picture as the average colour of its parts, in a grid of 4 by 4 (8 by 8 for the emblems), because the last digit of a
/// colour can differ between PCs. Pictures with words are not in it. When a drawing is meant to change, set
/// THEME_MANIA_KEEP_PICTURES=&lt;file&gt; to write the new ones there.
/// </summary>
public sealed class Drawings : IDisposable
{
    private readonly string _library = Directory.CreateTempSubdirectory("tm_drawings_").FullName;

    public void Dispose() => Directory.Delete(_library, recursive: true);

    private static JsonObject Json(string name) => JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, name)))!.AsObject();
    private static readonly JsonObject Themes = Json("Python-output.json");
    private static Builder.Palette PaletteOf(string slug) => new(Themes[slug]!["palette"]!.DeepClone().AsObject());

    private string Folder(string slug)
    {
        string build = Directory.CreateDirectory(Path.Combine(_library, "build", slug)).FullName;
        File.WriteAllText(Path.Combine(build, "palette.json"), Themes[slug]!["palette"]!.ToJsonString());
        return build;
    }

    private static void Run(params string[] args) => Assert.Equal(0, Builder.Program.Main(args));

    private static string Averages(Layer picture, int grid = 4)
    {
        var sums = new double[grid * grid, 5];
        for (int y = 0; y < picture.Height; y++)
            for (int x = 0; x < picture.Width; x++)
            {
                var c = picture[x, y];
                int cell = y * grid / picture.Height * grid + x * grid / picture.Width;
                double[] parts = [c.R * c.A / 255.0, c.G * c.A / 255.0, c.B * c.A / 255.0, c.A, 1];
                for (int i = 0; i < 5; i++) sums[cell, i] += parts[i];
            }
        return string.Concat(from cell in Enumerable.Range(0, grid * grid) from i in Enumerable.Range(0, 4) select ((int)Math.Round(sums[cell, i] / Math.Max(1, sums[cell, 4]))).ToString("x2"));
    }

    [Fact]
    public void Pictures_are_what_the_python_engine_drew()
    {
        var now = new JsonObject();
        foreach (var (slug, _) in Themes) now[$"{slug} emblem"] = Averages(new Artwork(PaletteOf(slug)).BrowserIcon(), 8);
        string build = Folder("aqua"), artwork = Path.Combine(build, "artwork", "100"), icons = Path.Combine(_library, "shared", "icons");
        Checks(64, 48).SavePng(Path.Combine(icons, "src", "a.png"));
        File.WriteAllText(Path.Combine(icons, "machine.txt"), Environment.GetEnvironmentVariable("COMPUTERNAME") ?? "");      // made on this PC: or the icons it has of the real programs are taken
        File.WriteAllText(Path.Combine(icons, "shortcuts.json"), """[{"id":"a","name":"A program","loc":"user_desktop"},{"id":"gone","name":"Gone","loc":"taskbar"}]""");
        Run("artwork", build);
        Run("icons", build);
        Assert.Equal(471, Directory.GetFiles(Path.Combine(build, "artwork"), "*.png", SearchOption.AllDirectories).Length);
        foreach (string file in Directory.GetFiles(artwork, "*.png", SearchOption.AllDirectories).Where(f => !f.Contains("_wide_") || f.Contains("taskbutton")).Order(StringComparer.Ordinal))
            now[Path.GetRelativePath(artwork, file).Replace('\\', '/')] = Averages(Layer.Load(file));
        string made = Path.Combine(build, "icons", "out");
        foreach (string file in Directory.GetFiles(made, "*.ico", SearchOption.AllDirectories).Order(StringComparer.Ordinal))
            now[Path.GetRelativePath(made, file).Replace('\\', '/')] = Averages(Largest(file));

        if (Environment.GetEnvironmentVariable("THEME_MANIA_KEEP_PICTURES") is { Length: > 0 } keep)
            File.WriteAllText(keep, "{\n" + string.Join(",\n", now.Select(n => $"{JsonValue.Create(n.Key).ToJsonString()}: {n.Value!.ToJsonString()}")) + "\n}\n");
        var kept = Json("Python-pictures.json");
        Assert.Equal(kept.Select(k => k.Key), now.Select(n => n.Key));
        Assert.Empty(now.Where(n => !Alike(n.Value!.GetValue<string>(), kept[n.Key]!.GetValue<string>())).Select(n => n.Key));
    }

    private static bool Alike(string a, string b) =>
        a.Length == b.Length && Convert.FromHexString(a).Zip(Convert.FromHexString(b)).All(v => Math.Abs(v.First - v.Second) <= 2);

    private static Layer Checks(int width, int height) => Layer.Make(width, height, (x, y) => new((x * 37 + y * 11) % 256, (x * x * 5 + y * 90) % 256, x * y * 29 % 256, x < 8 ? 0 : 255));

    /// <summary>The last picture in an .ico file, which is the largest.</summary>
    private Layer Largest(string file)
    {
        byte[] icon = File.ReadAllBytes(file);
        int at = 6 + 16 * (icon[4] - 1), size = BinaryPrimitives.ReadInt32LittleEndian(icon.AsSpan(at + 8)), start = BinaryPrimitives.ReadInt32LittleEndian(icon.AsSpan(at + 12));
        string png = Path.Combine(_library, "one.png");
        File.WriteAllBytes(png, icon[start..(start + size)]);
        var picture = Layer.Load(png);
        Assert.Equal((256, 256), (picture.Width, picture.Height));
        return picture;
    }

    [Fact]
    public void The_cursor_file_and_its_overview_are_made()
    {
        string build = Folder("aqua");
        Run("cursor", build);
        Assert.True(new FileInfo(Path.Combine(build, "Aqua.CursorFX")).Length > 10_000);
        Assert.True(Picture.SizeOf(Path.Combine(build, "cursors", "preview_1x.png"))!.Value.Width > 500);
    }

    // ---------------------------------------------------------------- the window skin
    private static readonly Encoding Ansi = Encoding.Latin1;

    /// <summary>A small stand-in for the SkinStudio template, which is not in the repository.</summary>
    private string Template()
    {
        string folder = Directory.CreateDirectory(Path.Combine(_library, "shared", "template_backup")).FullName;
        void Text(string name, string text) => File.WriteAllBytes(Path.Combine(folder, name), Ansi.GetBytes(text.Replace("\n", "\r\n")));
        void Plain(string name, int width, int height, Rgba colour) => SkinPictures.Save(Path.Combine(folder, name), new Layer(width, height, colour));
        Text("Reactor.uis", "; \u00e9 by hand\n[TitlebarSkin]\nSkinName=Reactor\n\n[WindowFrame.TopPerPixel]\n leftwidth = 9\nImage=Reactor\\old.tga\nOdd=a=b\n\n[Fonts]\nFont0=Reactor\\segoeuib.ttf\nFont1=Segoe UI\n");
        Text("Reactor.SSD", "[SkinStyle0]\nName=Reactor\nSkin=Reactor.uis\n");
        Text("Reactor.sss", "[X]\nSkinAuthor=Somebody\n");
        Text("Diamond (Windows 7).xp", "[Taskbar.Horz]\nImage=Reactor\\taskbar_win7.tga\n");
        Text("Diamond (Windows 7).xps", "[PleaseWait.BackgroundPerPixel]\nImage=Reactor\\panel.tga\n[PleaseWait.Animation]\nX=1\n[Last]\nY=2\n");
        Text("segoeuib.TTF", "a font");
        foreach (string name in new[] { "menu_bar.bmp", "menu_bar_2.bmp" }) Plain(name, 5, 3, Rgba.White);
        Plain("tooltip_arrows.bmp", 4, 4, SkinPictures.Magenta);
        Plain("but_glow_min.tga", 6, 6, Rgba.White);
        Plain("sunk_edge.bmp", 7, 5, Rgba.White);
        Plain("list_view_header.bmp", 7, 5, Rgba.White);
        Plain("toolbar_back.bmp", 7, 5, Rgba.White);
        return folder;
    }

    [Fact]
    public void A_skin_is_the_template_with_the_themes_pictures_and_colours()
    {
        string build = Folder("aqua"), skin = Path.Combine(build, "skin"), template = Template();
        Run("artwork", build);
        Run("skin", build);
        var p = PaletteOf("aqua");

        string text = Ansi.GetString(File.ReadAllBytes(Path.Combine(skin, "Aqua.uis")));
        Assert.StartsWith("; \u00e9 by hand\r\n[TitlebarSkin]\r\nSkinName=Aqua\r\nSkinAuthor=", text);
        Assert.Contains("[WindowFrame.TopPerPixel]\r\nleftwidth=4\r\nImage=Aqua\\frame_top.tga\r\nOdd=a=b\r\nRightWidth=4\r\n", text);
        Assert.Contains("[Fonts]\r\nFont1=Segoe UI\r\n", text);
        Assert.DoesNotContain("Reactor", text);
        Assert.StartsWith("[SkinStyle0]\r\nName=Aqua\r\nSkin=Aqua.uis\r\n", File.ReadAllText(Path.Combine(skin, "Aqua.SSD")));
        Assert.Contains($"SkinAuthor={p.Author}", File.ReadAllText(Path.Combine(skin, "Aqua.sss")));
        Assert.Equal("[PleaseWait.BackgroundPerPixel]\r\nImage=Aqua\\please_wait_splash.tga\r\n[Last]\r\nY=2\r\n", File.ReadAllText(Path.Combine(skin, "Diamond (Windows 7).xps")));

        Rgb At(string name) => SkinPictures.Load(Path.Combine(skin, name))[1, 1].Solid;
        Assert.Equal(p.Bg1, At("sunk_edge.bmp"));                               // light becomes the dark panel
        Assert.Equal(p.UiText, At("list_view_header.bmp"));                     // headings stay light: Explorer writes on them in black
        Assert.Equal(new(255, 255, 255), At("toolbar_back.bmp"));               // WindowBlinds takes the clock's colour from it
        Assert.Equal(SkinPictures.Magenta.Solid, At("tooltip_arrows.bmp"));
        Assert.Equal(0, SkinPictures.Load(Path.Combine(skin, "but_glow_min.tga"))[1, 1].A);
        Assert.Equal((636, 376), (SkinPictures.Load(Path.Combine(skin, "please_wait_splash.tga")).Width, SkinPictures.Load(Path.Combine(skin, "please_wait_splash.tga")).Height));
        Assert.Equal((240, 145), Picture.SizeOf(Path.Combine(skin, "Aqua.uis.preview10")));

        using var package = ZipFile.OpenRead(Path.Combine(build, "Aqua.wba"));
        Assert.Equal(Directory.GetFiles(skin).Select(Path.GetFileName).Order(StringComparer.Ordinal), package.Entries.Select(e => e.FullName).Order(StringComparer.Ordinal));
        Assert.DoesNotContain(package.Entries, e => e.FullName.EndsWith(".ttf", StringComparison.OrdinalIgnoreCase));
        Assert.True(File.Exists(Path.Combine(template, "segoeuib.TTF")));        // the template itself is left alone
    }

    [Fact]
    public void Skin_pictures_of_every_kind_are_read()
    {
        string path = Path.Combine(_library, "p.tga");
        static byte[] Head(byte table, byte kind, byte bits, byte flags, params byte[] rest) =>
            [0, table, kind, 0, 0, (byte)(table * 2), 0, (byte)(table * 24), 0, 0, 0, 0, 3, 0, 2, 0, bits, flags, .. rest];
        Rgba red = new(200, 10, 20, 255), blue = new(1, 2, 250, 255);
        void Reads(byte[] file, params Rgba[] pixels)
        {
            File.WriteAllBytes(path, file);
            var picture = SkinPictures.Load(path);
            Assert.Equal((3, 2), (picture.Width, picture.Height));
            Assert.Equal(pixels, from y in Enumerable.Range(0, 2) from x in Enumerable.Range(0, 3) select picture[x, y]);
        }
        byte[] r = [20, 10, 200], b = [250, 2, 1];
        Reads(Head(0, 10, 24, 0x20, [0x83, .. r, 1, .. b, .. r]), red, red, red, red, blue, red);                     // packed, from the top, a run over two rows
        Reads(Head(0, 2, 24, 0, [.. r, .. r, .. r, .. b, .. b, .. r]), blue, blue, red, red, red, red);               // from the bottom
        Reads(Head(1, 1, 8, 0x20, [.. r, .. b, 0, 1, 0, 1, 1, 0]), red, blue, red, blue, blue, red);                  // with a colour table
        Reads(Head(0, 11, 8, 0x20, [0x85, 77]), [.. Enumerable.Repeat(new Rgba(77, 77, 77, 255), 6)]);                // greys
        var mixed = Layer.Make(5, 4, (x, y) => new(x * 40, y * 50, 9, x * 60));
        SkinPictures.Save(path, mixed);
        Assert.Equal(mixed.Bytes, SkinPictures.Load(path).Bytes);
        File.WriteAllBytes(path, [1, 2, 3]);
        Assert.Throws<InvalidDataException>(() => SkinPictures.Load(path));
    }
}
