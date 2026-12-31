using System.Text.Json;
using System.Text.Json.Nodes;
using Avalonia.Media;

namespace ThemeMania;

public sealed record Credit(string What, string Title, string Author, string Url);

/// <summary>A built theme, as the engine describes it in build\&lt;slug&gt;\theme.json.</summary>
public sealed class ThemeInfo
{
    private ThemeInfo(JsonObject json, string library)
    {
        Slug = json["slug"]!.GetValue<string>();
        Name = json["name"]!.GetValue<string>();
        Author = json["author"]?.GetValue<string>() ?? "";
        Folder = Path.Combine(library, "build", Slug);
        // As theme_maker.is_user_theme: the marker is what makes a theme the user's own.
        Mine = Slug.StartsWith("my-") && File.Exists(Path.Combine(library, "themes", Slug, "user_theme.json"));
        Ui = json["ui"] as JsonObject ?? new JsonObject();
        AccentEnd = (json["accentShades"] as JsonArray)?.ElementAtOrDefault(2) is JsonArray shade ? Look.Colour(shade) : null;
        Highlight = json["start11"]?["highlight"] is JsonArray highlight ? Look.Colour(highlight) : null;
        var credits = json["credits"] as JsonObject;
        CreditNote = credits?["note"]?.GetValue<string>() ?? "";
        LicenceUrl = credits?["licenceUrl"]?.GetValue<string>() ?? "";
        Credits = (credits?["items"] as JsonArray)?.OfType<JsonObject>().Select(i => new Credit(i["what"]?.GetValue<string>() ?? "",
            i["title"]?.GetValue<string>() ?? "", i["author"]?.GetValue<string>() ?? "", i["url"]?.GetValue<string>() ?? "")).ToList() ?? [];
    }

    public string Slug { get; }
    public string Name { get; }
    public string Author { get; }
    public string Folder { get; }

    /// <summary>One of the user's own, made with the theme creator.</summary>
    public bool Mine { get; }

    public JsonObject Ui { get; }
    public Color? AccentEnd { get; }
    public Color? Highlight { get; }
    public string CreditNote { get; }
    public string LicenceUrl { get; }
    public IReadOnlyList<Credit> Credits { get; }

    /// <summary>The name in the theme list: the user's own themes are marked.</summary>
    public override string ToString() => Mine ? Name + "  (mine)" : Name;

    /// <summary>The still picture of the backdrop; null when there is none here.</summary>
    public string? Still
    {
        get
        {
            var folder = Path.Combine(Folder, "backdrop");
            if (!Directory.Exists(folder)) return null;
            return new[] { "still_0300.png", "still_0225.png", "still_0000.png" }.Select(f => Path.Combine(folder, f))
                .Concat(Directory.GetFiles(folder, "still_*").Order(StringComparer.Ordinal)).FirstOrDefault(File.Exists);
        }
    }

    /// <summary>Every theme that is built and can be applied, by slug.</summary>
    public static IReadOnlyList<ThemeInfo> Built(string library)
    {
        var build = Path.Combine(library, "build");
        var themes = new List<ThemeInfo>();
        foreach (var folder in Directory.Exists(build) ? Directory.GetDirectories(build).Order(StringComparer.Ordinal) : Enumerable.Empty<string>())
        {
            var file = Path.Combine(folder, "theme.json");
            if (!File.Exists(file)) continue;
            try
            {
                var theme = new ThemeInfo(JsonNode.Parse(File.ReadAllText(file))!.AsObject(), library);
                if (File.Exists(Path.Combine(folder, theme.Name + ".wba")) || Environment.GetEnvironmentVariable("THEME_MANIA_ALL") == "1")
                    themes.Add(theme);
            }
            catch (Exception e) when (e is IOException or JsonException or InvalidOperationException or NullReferenceException or UnauthorizedAccessException)
            {
                Log.Write($"theme left out of the list: {file}: {e.Message}");       // one damaged file must not hide the rest
            }
        }
        return themes;
    }
}

/// <summary>A published file that a part of a theme needs (an entry of theme_files.json).</summary>
public sealed record ThemeFile(JsonObject Item)
{
    public string Destination => Item["dest"]!.GetValue<string>();
    public long Size => Item["size"]!.GetValue<long>();

    public string What => Item["what"]?.GetValue<string>() switch
    {
        "backdrop" => "backdrop video", "sounds" => "sounds", _ => Destination.Split('\\', '/')[^1],
    };

    /// <summary>Is it already in place as published? (By its size, or for a zip by the note left when it was unpacked.)</summary>
    public bool IsPresent(string themeFolder)
    {
        var here = Path.Combine(themeFolder, Destination.Replace('\\', Path.DirectorySeparatorChar));
        if (Item["kind"]?.GetValue<string>() != "zip") return new FileInfo(here) is { Exists: true } file && file.Length == Size;
        var marker = Path.Combine(here, ".package");
        return File.Exists(marker) && File.ReadAllText(marker).Trim() == Item["sha256"]?.GetValue<string>();
    }
}

/// <summary>theme_files.json: the installed app has no backdrop videos or sounds, and this says what each part downloads.</summary>
public sealed class ThemeFiles
{
    private readonly JsonObject _all;

    public ThemeFiles(string library)
    {
        try { _all = JsonNode.Parse(File.ReadAllText(Path.Combine(library, "theme_files.json"))) as JsonObject ?? new JsonObject(); }
        catch (Exception e) when (e is IOException or JsonException) { _all = new JsonObject(); }
    }

    /// <summary>The files this part still has to download.</summary>
    public IReadOnlyList<ThemeFile> Missing(ThemeInfo theme, string part) =>
        (_all[theme.Slug]?[part] as JsonArray)?.OfType<JsonObject>().Select(i => new ThemeFile(i)).Where(f => !f.IsPresent(theme.Folder)).ToList() ?? [];

    /// <summary>
    /// What these parts still have to download, each with the parts that need it. The backdrop and the screensaver play the
    /// same video: it is listed, and downloaded, once.
    /// </summary>
    public IReadOnlyList<(ThemeFile File, IReadOnlyList<string> Parts)> Missing(ThemeInfo theme, IEnumerable<string> parts) =>
        parts.SelectMany(p => Missing(theme, p).Select(f => (File: f, Part: p))).GroupBy(x => x.File.Destination)
            .Select(g => (g.First().File, (IReadOnlyList<string>)g.Select(x => x.Part).ToList())).ToList();
}
