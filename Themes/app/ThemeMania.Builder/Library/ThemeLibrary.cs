using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder.Library;

/// <summary>Something the user can put right, said in plain English (a bad name, a missing picture, no ffmpeg …).</summary>
public class ThemeException(string message) : Exception(message);

/// <summary>
/// The theme library: the folder with Setup-Theme.ps1, themes\ and build\.
///
/// A theme of Theme Mania's own is defined by themes\&lt;slug&gt;\theme.jsonc: JSON with comments, every name and colour by its
/// palette name. A theme the user made is defined by themes\&lt;slug&gt;\user_theme.json alone (see UserTheme): its palette is
/// worked out from five colours each time, so nothing in the folder is ever run. A folder with neither is a planned theme.
/// </summary>
public sealed partial class ThemeLibrary(string root)
{
    public const string Definition = "theme.jsonc", UserDefinition = "user_theme.json";

    private static readonly JsonDocumentOptions WithComments = new() { CommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true };

    public string Root { get; } = Path.GetFullPath(root);
    public string Themes => Path.Combine(Root, "themes");
    public string Folder(string slug) => Path.Combine(Themes, slug);
    public string Build(string slug) => Path.Combine(Root, "build", slug);

    [GeneratedRegex(@"^[a-z0-9][a-z0-9-]{0,60}\z")]
    private static partial Regex SlugRule();

    public static bool IsSlug(string? slug) => slug != null && SlugRule().IsMatch(slug);

    public bool IsUserTheme(string slug) => IsSlug(slug) && File.Exists(Path.Combine(Folder(slug), UserDefinition));
    public bool IsOwnTheme(string slug) => IsSlug(slug) && !IsUserTheme(slug) && File.Exists(Path.Combine(Folder(slug), Definition));
    public bool Has(string slug) => IsUserTheme(slug) || IsOwnTheme(slug);

    /// <summary>Every folder in themes\, by name: planned themes too.</summary>
    public IEnumerable<string> Folders() => Directory.Exists(Themes) ? Directory.GetDirectories(Themes).Select(d => Path.GetFileName(d)!).Order(StringComparer.Ordinal) : [];

    /// <summary>The themes that can be built, by name.</summary>
    public IEnumerable<string> Slugs() => Folders().Where(Has);

    /// <summary>Every value of a theme by its palette name, as its definition has them.</summary>
    public JsonObject Values(string slug)
    {
        if (IsUserTheme(slug)) return Creator.UserTheme.Values(new Creator.UserThemes(this).Load(slug));
        string path = Path.Combine(Folder(slug), Definition);
        if (!IsOwnTheme(slug)) throw new ThemeException($"There is no theme '{slug}'. Themes: {string.Join(", ", Slugs())}");
        try { return JsonNode.Parse(File.ReadAllText(path), documentOptions: WithComments)!.AsObject(); }
        catch (JsonException e) { throw new ThemeException($"{path} can not be read: {e.Message}"); }
    }

    public Palette Palette(string slug) => new(slug, WithDefaults(Values(slug)));

    /// <summary>
    /// What a theme may leave out. The signature gradient then ends on its close colour; title bar and taskbar are the base
    /// surfaces, which a theme may lift (Frontier: steel).
    /// </summary>
    private static JsonObject WithDefaults(JsonObject values)
    {
        foreach (var (name, other) in new[]
        {
            ("GRAD_END", "RED"), ("GRAD_END_HI", "RED_HI"), ("GRAD_END_LO", "RED_LO"), ("TITLE_BG", "BG_2"), ("TITLE_BG_INACTIVE", "BG_1"),
            ("TASKBAR_BG", "BG_0"), ("TASKBAR_HOVER", "BG_4"), ("TASKBAR_ACTIVE", "BG_3"),
        })
            if (!values.ContainsKey(name) && values[other] is { } value) values[name] = value.DeepClone();
        return values;
    }

    /// <summary>theme_files.json: what the installed app downloads, for each theme and for the theme creator. Empty in the repository.</summary>
    public JsonObject Downloads()
    {
        try { return JsonNode.Parse(File.ReadAllText(Path.Combine(Root, "theme_files.json"))) as JsonObject ?? []; }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return []; }
    }

    /// <summary>
    /// The palette for a build folder: from the theme's definition, or from the palette.json in the folder when the folder is
    /// not in a library that has the theme.
    /// </summary>
    public static Palette PaletteFor(string build)
    {
        string slug = Path.GetFileName(Path.TrimEndingDirectorySeparator(build));
        var library = new ThemeLibrary(Output.Library(build));
        return library.Has(slug) ? library.Palette(slug) : Builder.Palette.Load(Path.Combine(build, "palette.json"));
    }
}
