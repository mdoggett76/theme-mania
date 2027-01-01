using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;

namespace ThemeMania.Tests;

/// <summary>
/// The parts of the theme engine that are C# write what the Python they replaced wrote. Python-output.json holds that, from
/// the last version of the Python (Theme Mania 3.0.1): the palette of each theme as it then was, and the SHA-256 of every
/// file made from it (line ends as \n; a zip as the names and contents inside it), but for the pictures. "my-t2" is a made-up user theme with
/// words that need escaping. When an output is meant to change, set THEME_MANIA_KEEP=&lt;file&gt; to write the new sums there.
/// </summary>
public class Builders : IDisposable
{
    private readonly string _folder = Directory.CreateTempSubdirectory("tm_builders_").FullName;

    public void Dispose() => Directory.Delete(_folder, recursive: true);

    private static readonly JsonObject Kept =
        JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Python-output.json")))!.AsObject();

    [Fact]
    public void Every_file_is_what_the_python_engine_wrote()
    {
        var now = Kept.DeepClone().AsObject();
        foreach (var (slug, theme) in now)
        {
            string build = Directory.CreateDirectory(Path.Combine(_folder, "build", slug)).FullName;
            Directory.CreateDirectory(Path.Combine(build, "backdrop"));
            var p = new Builder.Palette(theme!["palette"]!.AsObject());
            Checks(64, 36).SavePng(Path.Combine(build, "backdrop", p.BackdropStill));
            Checks(8, 8).SavePng(Path.Combine(build, "browser_icon.png"));
            File.WriteAllText(Path.Combine(build, "palette.json"), theme!["palette"]!.ToJsonString());
            foreach (string step in Builder.Program.Steps.Keys) Assert.Equal(0, Builder.Program.Main([step, build]));
            theme["files"] = new JsonObject(Directory.EnumerateFiles(build, "*", SearchOption.AllDirectories)
                .Select(f => (Name: Path.GetRelativePath(build, f).Replace('\\', '/'), File: f)).Where(f => f.Name is not ("palette.json" or "browser_icon.png") && !f.Name.StartsWith("backdrop/") && !IsPicture(f.Name))
                .OrderBy(f => f.Name, StringComparer.Ordinal).Select(f => KeyValuePair.Create(f.Name, (JsonNode?)Sum(f.File))));
        }
        if (Environment.GetEnvironmentVariable("THEME_MANIA_KEEP") is { Length: > 0 } keep) File.WriteAllText(keep, now.ToJsonString());
        Assert.Equal(Lines(Kept), Lines(now));
    }

    private static IEnumerable<string> Lines(JsonObject themes) =>
        from theme in themes from file in theme.Value!["files"]!.AsObject() select $"{theme.Key}/{file.Key} {file.Value}";

    private static bool IsPicture(string name) => Path.GetExtension(name) is ".png" or ".jpg";

    private static Picture Checks(int width, int height)
    {
        var picture = new Picture(width, height);
        for (int y = 0; y < height; y++)
            for (int x = 0; x < width; x++) picture[x, y] = new((x * 37 + y * 11) % 256, (x * x * 5 + y * 90) % 256, x * y * 29 % 256);
        return picture;
    }

    private static string Pixels(Picture picture) => string.Concat(from y in Enumerable.Range(0, picture.Height) from x in Enumerable.Range(0, picture.Width)
                                                                   let c = picture[x, y] select $"{c.R:x2}{c.G:x2}{c.B:x2}");

    [Fact]
    public void A_picture_is_made_smaller_as_python_did()
    {
        Assert.Equal("1b390672622bbf864c32925e67aa0cca773143804c2f752f847d8cd85d73478b90806e4bbd6498406e78416d51a6888ca67c7b346a66aa8a6f98749e288194546a52bc7c638e848d3e6284bf6476a08883428b846aa184c6ac9e4684975b6a50cd6f71517fb5588085",
            Pixels(Checks(16, 9).Resize(7, 5)));
        string file = Path.Combine(_folder, "p.png");
        Checks(16, 9).SavePng(file);
        Assert.Equal(Pixels(Checks(16, 9)), Pixels(Picture.Load(file)));
        Assert.Equal((16, 9), Picture.SizeOf(file));
        Assert.Throws<FileNotFoundException>(() => Picture.Load(file + "x"));
    }

    [Fact]
    public void The_lock_screen_picture_fills_the_screen_and_keeps_the_middle()
    {
        var wide = new Picture(400, 100);
        for (int y = 0; y < 100; y++) for (int x = 0; x < 400; x++) wide[x, y] = x is >= 150 and < 250 ? new(0, 0, 255) : new(255, 0, 0);
        var cut = wide.Cover(160, 90);
        Assert.Equal((160, 90), (cut.Width, cut.Height));
        Assert.True(cut[80, 45].B > 200);
        Assert.Equal(450, LockScreenPicture.FrameOf("still_0450.png"));
    }

    [Fact]
    public void Steams_own_colours_become_the_themes()
    {
        string steam = Path.Combine(_folder, "steam"), css = Path.Combine(steam, "steamui", "css"), build = Path.Combine(_folder, "build", "aqua");
        Directory.CreateDirectory(css);
        Directory.CreateDirectory(Path.Combine(build, "backdrop"));
        var p = new Builder.Palette(Kept["aqua"]!["palette"]!.DeepClone().AsObject());
        File.WriteAllText(Path.Combine(build, "palette.json"), Kept["aqua"]!["palette"]!.ToJsonString());
        Checks(64, 36).SavePng(Path.Combine(build, "backdrop", p.BackdropStill));
        File.WriteAllText(Path.Combine(css, "a.css"), ".a,.b{color:#1a9fff !important;width:3px}.c{color:#fff}@media (x){.d{fill:#1b2838}}@font-face{color:#1a9fff}"
            + "@keyframes k{0%{color:#1a9fff}to{left:0}}:root{color:red}html.e{border:1px solid rgba(92,126,16,0.5)}");
        string config = Path.Combine(_folder, "config.json");
        File.WriteAllText(config, """{"general":{"x":1.50},"themes":{"activeTheme":"Other","allowed":true}}""");

        Assert.Equal(0, Builder.Program.Main(["steam", build, steam]));
        Assert.Equal(0, Builder.Program.Main(["steam-select", build, config]));

        string folder = Path.Combine(steam, "millennium", "themes", "Aqua");
        string[] lines = File.ReadAllLines(Path.Combine(folder, "libraryroot.custom.css"));
        var steamTheme = new SteamTheme(p);
        Assert.Equal([$"html .a,html .b{{color:{steamTheme.Themed("#1a9fff")} !important}}", $"@media (x){{html .d{{fill:{steamTheme.Themed("#1b2838")}}}}}",
            $"@keyframes k{{0%{{color:{steamTheme.Themed("#1a9fff")}}}to{{left:0}}}}", "html.e{border:1px solid rgba(255,196,64,0.500)}"], lines[1..5]);
        Assert.Null(steamTheme.Themed("#ffffff"));
        Assert.Equal((480, 270), Picture.SizeOf(Path.Combine(folder, "header.jpg")));
        Assert.Equal("""{"general":{"x":1.50},"themes":{"activeTheme":"Aqua","allowed":true}}""", JsonNode.Parse(File.ReadAllText(config))!.ToJsonString());
    }

    private static string Sum(string file)
    {
        using var all = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        if (Path.GetExtension(file) is ".vsix" or ".xpi" or ".dlt")
        {
            using var zip = ZipFile.OpenRead(file);
            foreach (var entry in zip.Entries.Where(e => !IsPicture(e.FullName)))
            {
                all.AppendData(Encoding.UTF8.GetBytes(entry.FullName + "\n"));
                using var data = new MemoryStream();
                using (var stream = entry.Open()) stream.CopyTo(data);
                all.AppendData(Plain(data.ToArray()));
            }
        }
        else all.AppendData(Plain(File.ReadAllBytes(file)));
        return Convert.ToHexStringLower(all.GetHashAndReset());
    }

    private static byte[] Plain(byte[] text) => [.. text.Where(b => b != '\r')];

    [Fact]
    public void A_palette_it_cannot_use_stops_the_step_with_the_reason()
    {
        Assert.Equal(1, Builder.Program.Main(["vscode", _folder]));                              // no palette.json
        Assert.Equal(2, Builder.Program.Main(["skin", _folder]));                                // a step that is still Python
        var palette = Kept["aqua"]!["palette"]!.DeepClone().AsObject();
        palette["values"]!.AsObject().Remove("LINE");
        Assert.Contains("LINE", Assert.Throws<InvalidDataException>(() => new NotepadTheme(new Builder.Palette(palette)).Build(_folder, _ => { })).Message);
        palette["format"] = 99;
        Assert.Throws<InvalidDataException>(() => new Builder.Palette(palette));
    }
}
