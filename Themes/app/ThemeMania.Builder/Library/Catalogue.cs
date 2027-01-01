using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Library;

/// <summary>
/// The theme catalogue: every theme's name and colours, for the other Mania programs. Retro Mania and System Mania read it each
/// time they start, so a new theme here needs no new version of them. mania-common's docs/suite-contract.md sets out the form:
/// change that first, then this. MANIA_SHARED names another shared folder, for tests.
/// </summary>
public sealed class Catalogue(ThemeLibrary library)
{
    private const int Format = 1;

    /// <summary>What the catalogue calls a colour, and the palette names that give it: the first one the theme has.</summary>
    private static readonly (string Role, string[] Names)[] Roles =
    [
        ("surface0", ["BG_0"]), ("surface1", ["BG_1"]), ("surface2", ["BG_2"]), ("surface3", ["BG_3"]), ("surface4", ["BG_4"]),
        ("line", ["LINE"]), ("accent", ["GREEN"]), ("accentHigh", ["GREEN_HI"]), ("accentLow", ["GREEN_LO"]),
        ("gradientEnd", ["GRAD_END", "RED"]), ("alert", ["RED_HI"]),
        ("bad", ["STATUS_BAD", "RED_HI"]),                  // RED_HI is white, blue or violet in some themes: those set STATUS_BAD
        ("warning", ["WARN"]), ("text", ["TEXT"]), ("textSecondary", ["TEXT_2"]), ("textControls", ["UI_TEXT"]), ("onAccent", ["TEXT_ON_GREEN"]),
        ("selection", ["SKIN_SELECTION"]), ("scrollThumb", ["SCROLL_THUMB"]),
    ];

    private static readonly JsonSerializerOptions Form = new() { WriteIndented = true, NewLine = "\n", Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    public static string SharedFolder => Environment.GetEnvironmentVariable("MANIA_SHARED") is { Length: > 0 } named ? named
        : Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") is { Length: > 0 } local ? local : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Mania");

    private JsonObject Entry(string slug)
    {
        var p = library.Palette(slug);
        var colours = new JsonObject();
        foreach (var (role, names) in Roles)
            if (names.FirstOrDefault(n => p.Find(n) != null) is { } name) colours[role] = p.Colour(name).Hex();
        return new()
        {
            ["id"] = slug, ["name"] = p.Name, ["about"] = p.Find("ABOUT")?.DeepClone() ?? p.Description, ["author"] = p.Author,
            ["userMade"] = library.IsUserTheme(slug), ["colours"] = colours,
        };
    }

    /// <summary>The whole catalogue. One damaged theme does not lose the others: it is left out, and named.</summary>
    public JsonObject Make(bool shippedOnly = false, Action<string>? say = null)
    {
        var themes = new JsonArray();
        foreach (string slug in library.Slugs().Where(s => !(shippedOnly && library.IsUserTheme(s))))
        {
            try { themes.Add(Entry(slug)); }
            catch (Exception e) { say?.Invoke($"catalogue: {slug} left out: {e.Message}"); }
        }
        return new() { ["format"] = Format, ["themes"] = themes };
    }

    /// <summary>Writes the catalogue and gives its path. A file that already says the same is left alone.</summary>
    public string Write(string? path = null, bool shippedOnly = false, Action<string>? say = null)
    {
        path ??= Path.Combine(SharedFolder, "themes.json");
        var all = Make(shippedOnly, say);
        if (all["themes"]!.AsArray().Count == 0) throw new InvalidOperationException($"no themes found in {library.Themes}");
        try { if (JsonNode.DeepEquals(JsonNode.Parse(File.ReadAllText(path)), all)) return path; }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { }
        SwapIn(path, all);
        return path;
    }

    private static void SwapIn(string path, JsonObject data)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        string made = $"{path}.{Environment.ProcessId}.new";
        File.WriteAllBytes(made, Output.Utf8(data.ToJsonString(Form) + "\n"));
        File.Move(made, path, overwrite: true);
    }

    /// <summary>Makes this the theme that programs wear when they are set to follow the suite.</summary>
    public void SetSuiteTheme(string slug)
    {
        if (!library.Has(slug)) throw new ThemeException($"There is no theme '{slug}'.");
        string path = Path.Combine(SharedFolder, "suite.json");
        Directory.CreateDirectory(SharedFolder);
        using (Locked(path))
        {
            // a damaged file stops this, and is left as it is
            var data = File.Exists(path) ? JsonNode.Parse(File.ReadAllText(path)) as JsonObject : new JsonObject();
            if (data == null || (data["format"]?.GetValue<int>() ?? Format) > Format) throw new InvalidDataException($"{path} was written by a newer Mania program");
            data["format"] = Format;
            data["theme"] = slug;
            SwapIn(path, data);
        }
    }

    /// <summary>The suite's lock: a file made beside the one being changed. One older than 30 seconds was abandoned.</summary>
    private static FileStream Locked(string path)
    {
        string held = path + ".lock";
        var until = DateTime.UtcNow.AddSeconds(5);
        while (true)
        {
            try { return new FileStream(held, FileMode.CreateNew, FileAccess.Write, FileShare.Delete, 1, FileOptions.DeleteOnClose); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                try { if (File.Exists(held) && DateTime.UtcNow - File.GetLastWriteTimeUtc(held) > TimeSpan.FromSeconds(30)) File.Delete(held); }
                catch (Exception busy) when (busy is IOException or UnauthorizedAccessException) { }
                if (DateTime.UtcNow >= until) throw new TimeoutException($"{path} is in use by another Mania program");
                Thread.Sleep(50);
            }
        }
    }
}
