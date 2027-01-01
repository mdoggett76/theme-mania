using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;

namespace ThemeMania.Tests;

/// <summary>
/// The parts of the theme engine that are C# write what the Python they replaced wrote. Python-output.json holds that, from
/// the last version of the Python (Theme Mania 3.0.1): the palette of each theme as it then was, and the SHA-256 of every
/// file made from it (line ends as \n; a zip as the names and contents inside it). "my-t2" is a made-up user theme with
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
            string build = Directory.CreateDirectory(Path.Combine(_folder, slug)).FullName;
            File.WriteAllText(Path.Combine(build, "palette.json"), theme!["palette"]!.ToJsonString());
            foreach (string step in Builder.Program.Steps.Keys) Assert.Equal(0, Builder.Program.Main([step, build]));
            theme["files"] = new JsonObject(Directory.EnumerateFiles(build, "*", SearchOption.AllDirectories)
                .Select(f => (Name: Path.GetRelativePath(build, f).Replace('\\', '/'), File: f)).Where(f => f.Name != "palette.json")
                .OrderBy(f => f.Name, StringComparer.Ordinal).Select(f => KeyValuePair.Create(f.Name, (JsonNode?)Sum(f.File))));
        }
        if (Environment.GetEnvironmentVariable("THEME_MANIA_KEEP") is { Length: > 0 } keep) File.WriteAllText(keep, now.ToJsonString());
        Assert.Equal(Lines(Kept), Lines(now));
    }

    private static IEnumerable<string> Lines(JsonObject themes) =>
        from theme in themes from file in theme.Value!["files"]!.AsObject() select $"{theme.Key}/{file.Key} {file.Value}";

    private static string Sum(string file)
    {
        using var all = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        if (Path.GetExtension(file) is ".vsix" or ".xpi")
        {
            using var zip = ZipFile.OpenRead(file);
            foreach (var entry in zip.Entries)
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
