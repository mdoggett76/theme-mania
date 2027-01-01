using System.IO.Compression;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using SkiaSharp;
using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Creator;

/// <summary>
/// The themes the user has made. They live in the library beside Theme Mania's own, so the whole engine, Setup-Theme.ps1 and
/// the app's theme list find them. An update of the app keeps them: it only adds and replaces the files it carries. Every slug
/// starts with "my-", which no theme of Theme Mania's own does, so a theme added by an update never lands on top of a user's.
///   themes\my-&lt;name&gt;\user_theme.json   the definition: name, description, five colours, the choice of backdrop
///   themes\my-&lt;name&gt;\source\           a copy of the picture or video the backdrop is made from
/// </summary>
public sealed partial class UserThemes(ThemeLibrary library)
{
    public const string ExportType = ".tmtheme";

    public static readonly string[] PictureTypes = [".png", ".jpg", ".jpeg", ".bmp", ".webp"];
    public static readonly string[] VideoTypes = [".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".wmv"];

    private const string Prefix = "my-", Definition = ThemeLibrary.UserDefinition;
    private const int Format = 1;
    private const long MostDescription = 1 << 20, MostSource = 4L << 30;

    private static readonly JsonDocumentOptions Strict = new() { AllowDuplicateProperties = false };
    private static readonly JsonSerializerOptions Form = new() { WriteIndented = true, NewLine = "\n" };

    [GeneratedRegex(@"^[A-Za-z0-9][A-Za-z0-9 _-]{0,38}[A-Za-z0-9]\z")]
    private static partial Regex NameRule();

    [GeneratedRegex(@"^source/[^/]+\z")]
    private static partial Regex SourceRule();

    // ------------------------------------------------------------------ names and words
    /// <summary>
    /// The name to show, tidied. It becomes file, folder and scheme names all over Windows, so it is kept to letters, digits,
    /// spaces, hyphens and underscores.
    /// </summary>
    public static string CleanName(string? name)
    {
        name = OneLine(name, 1000);
        return NameRule().IsMatch(name) ? name : throw new ThemeException(
            "A theme name needs 2 to 40 characters: letters, digits, spaces, hyphens and underscores, starting and ending with a letter or digit.");
    }

    /// <summary>"Creator Test" becomes "my-creator-test".</summary>
    public static string SlugFor(string name) => Prefix + Regex.Replace(CleanName(name).ToLowerInvariant(), "[^a-z0-9]+", "-").Trim('-');

    internal static string OneLine(string? text, int most = 200) => Regex.Replace(text ?? "", @"\s+", " ").Trim() is var line && line.Length > most ? line[..most] : line;

    internal static List<string> CleanTags(JsonNode? tags, int most = 6) => (tags as JsonArray ?? []).Select(t => t?.ToString() ?? "")
        .Select(t => Regex.Replace(t.ToLowerInvariant(), "[^a-z0-9-]", "")).Select(t => t[..Math.Min(20, t.Length)]).Where(t => t != "").Distinct().Take(most).ToList();

    /// <summary>A string of a definition or an answer; empty when it is something else.</summary>
    internal static string Words(JsonNode? node) => node?.GetValueKind() == JsonValueKind.String ? node.GetValue<string>() : "";

    /// <summary>Refuses a name that one of Theme Mania's own themes, or another theme of the user's, already has.</summary>
    public void CheckFree(string name, string slug, bool replace)
    {
        foreach (string own in library.Folders().Where(f => !library.IsUserTheme(f)))
        {
            string called = own;
            try { if (library.IsOwnTheme(own)) called = Words(library.Values(own)["NAME"]); }
            catch (ThemeException) { }
            if (name.Equals(called, StringComparison.OrdinalIgnoreCase) || own.Equals(slug[Prefix.Length..], StringComparison.OrdinalIgnoreCase) || own.Equals(slug, StringComparison.OrdinalIgnoreCase))
                throw new ThemeException($"'{name}' is the name of one of Theme Mania's own themes. Choose another name.");
        }
        foreach (string mine in library.Folders().Where(library.IsUserTheme))
        {
            if (mine == slug && replace) continue;
            string called = "";
            try { called = Words(Load(mine)["name"]); }
            catch (ThemeException) { }
            if (mine == slug || called.Equals(name, StringComparison.OrdinalIgnoreCase))
                throw new ThemeException($"You already have a theme called '{(called == "" ? mine : called)}'. Choose another name, or change that one.");
        }
    }

    // ------------------------------------------------------------------ reading, writing, deleting
    /// <summary>A theme's definition: what its user_theme.json holds.</summary>
    public JsonObject Load(string slug)
    {
        if (!library.IsUserTheme(slug)) throw new ThemeException($"There is no user-made theme '{slug}'.");
        try
        {
            var theme = JsonNode.Parse(File.ReadAllText(Path.Combine(library.Folder(slug), Definition)), documentOptions: Strict)!.AsObject();
            theme["slug"] = slug;
            return theme;
        }
        catch (Exception e) when (e is IOException or JsonException or InvalidOperationException or NullReferenceException)
        {
            throw new ThemeException($"The theme '{slug}' is damaged (its {Definition} cannot be read: {e.Message}).");
        }
    }

    /// <summary>The picture or video a theme's backdrop is made from.</summary>
    public string Source(JsonObject theme)
    {
        string folder = Path.Combine(library.Folder(Words(theme["slug"])), "source"), file = Words(theme["backdrop"]?["file"]);
        string path = Path.GetFullPath(Path.Combine(folder, "..", file));
        return Path.GetDirectoryName(path) == Path.GetFullPath(folder) ? path : throw new ThemeException("The theme's backdrop file name is not valid.");
    }

    /// <summary>What a theme is made with.</summary>
    /// <param name="Backdrop">{"video": path} or {"picture": path, "effects": [], "seconds": 20, "strength": 0.5}: the file is copied into the theme. Null keeps the one it has.</param>
    /// <param name="Tags">words for the theme list; none: the words for its colours</param>
    /// <param name="Sounds">the slug of the theme whose sound design is borrowed</param>
    public sealed record Choices(string Name, JsonObject? Seeds, JsonObject? Backdrop, string Description = "", string Author = "", JsonNode? Tags = null, string Sounds = "");

    /// <summary>Writes a theme's definition and returns its slug. Building it comes after (see ThemeBuild).</summary>
    /// <param name="replace">write over the user's own theme of the same name; never over one of Theme Mania's own</param>
    public string Create(Choices want, bool replace = false)
    {
        string name = CleanName(want.Name), slug = SlugFor(name), folder = library.Folder(slug);
        CheckFree(name, slug, replace);
        var old = library.IsUserTheme(slug) ? Load(slug) : null;
        var palette = new UserPalette(want.Seeds);

        string description = OneLine(want.Description), author = OneLine(want.Author, 60), sounds = want.Sounds;
        if (description == "") description = $"{name}: a theme made with the Theme Mania theme creator.";
        if (author == "") author = Words(old?["author"]) is { Length: > 0 } before ? before : "Theme Mania user";
        var tags = CleanTags(want.Tags, 8);
        if (tags.Count == 0) tags = [.. new[] { "dark", palette.Seeds.Primary.Word(), palette.Seeds.Secondary.Word(), "custom" }.Distinct()];
        if (sounds == "") sounds = Words(old?["sounds"]);
        if (!library.IsOwnTheme(sounds = sounds.ToLowerInvariant()) || !File.Exists(Path.Combine(library.Folder(sounds), "sounds.py"))) sounds = UserTheme.DefaultSounds;

        var backdrop = want.Backdrop is { } chosen ? Keep(chosen, folder)
            : old?["backdrop"]?.DeepClone() ?? throw new ThemeException("Choose a picture or a video for the backdrop.");
        string now = DateTime.Now.ToString("yyyy-MM-ddTHH:mm:ss");
        var theme = new JsonObject
        {
            ["format"] = Format, ["maker"] = "Theme Mania theme creator", ["slug"] = slug, ["name"] = name, ["description"] = description, ["author"] = author,
            ["tags"] = new JsonArray([.. tags.Select(t => (JsonNode)t)]), ["seeds"] = Seeds.Clean(want.Seeds).Json(), ["backdrop"] = backdrop, ["sounds"] = sounds,
            ["created"] = Words(old?["created"]) is { Length: > 0 } first ? first : now, ["modified"] = now, ["notes"] = new JsonArray([.. palette.Notes.Select(n => (JsonNode)n)]),
        };
        Directory.CreateDirectory(folder);
        string path = Path.Combine(folder, Definition);                        // last: this file is what makes the folder a theme
        File.WriteAllText(path + ".new", theme.ToJsonString(Form));
        File.Move(path + ".new", path, overwrite: true);
        return slug;
    }

    /// <summary>Checks the chosen picture or video and copies it into the theme, in place of the one before.</summary>
    private static JsonObject Keep(JsonObject chosen, string folder)
    {
        string kind = Words(chosen["video"]) != "" ? "video" : Words(chosen["picture"]) != "" ? "picture" : throw new ThemeException("Choose a picture or a video for the backdrop.");
        string path = Path.GetFullPath(Words(chosen[kind])), type = Path.GetExtension(path).ToLowerInvariant();
        string[] types = kind == "video" ? VideoTypes : PictureTypes;
        if (!File.Exists(path)) throw new ThemeException($"The backdrop {kind} was not found: {path}");
        if (!types.Contains(type)) throw new ThemeException($"That is not a {kind} file Theme Mania can use ({string.Join(", ", types)}).");
        var backdrop = new JsonObject { ["kind"] = kind, ["file"] = $"source/{kind}{type}" };
        if (kind == "picture")
        {
            AddMotion(backdrop, chosen);
            using var codec = SKCodec.Create(path);                            // it really is a picture
            if (codec is null) throw new ThemeException("That picture could not be opened: it is not a picture, or it is damaged.");
        }
        string source = Path.Combine(folder, "source"), kept = Path.Combine(source, kind + type);
        if (string.Equals(kept, path, OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)) return backdrop;
        Directory.CreateDirectory(source);
        File.Copy(path, kept + ".new", overwrite: true);
        foreach (string file in Directory.GetFiles(source).Where(f => f != kept + ".new")) File.Delete(file);
        File.Move(kept + ".new", kept);
        return backdrop;
    }

    /// <summary>The motion asked for a picture, checked: known effects only, each with its own strength if it has one, and sensible numbers.</summary>
    private static void AddMotion(JsonObject backdrop, JsonObject chosen)
    {
        var effects = new JsonArray();
        var seen = new HashSet<string>();
        foreach (string effect in (chosen["effects"] as JsonArray ?? []).Select(e => e?.ToString().Trim().ToLowerInvariant() ?? ""))
        {
            string name = effect.Split(':')[0];
            if (!Moving.Motion.Effects.Contains(name)) throw new ThemeException($"'{name}' is not an effect. Choose from: {string.Join(", ", Moving.Motion.Effects)}.");
            if (seen.Add(name)) effects.Add(effect.Contains(':') && double.TryParse(effect[(name.Length + 1)..], out double own) ? FormattableString.Invariant($"{name}:{Math.Clamp(own, 0, 1.5):0.######}") : name);
        }
        double Number(string key, double usual, double least, double most) =>
            chosen[key]?.GetValueKind() == JsonValueKind.Number ? Math.Clamp(chosen[key]!.GetValue<double>(), least, most) : usual;
        backdrop["effects"] = effects;
        backdrop["seconds"] = Number("seconds", 20, 4, 120);
        backdrop["strength"] = Number("strength", 0.5, 0, 1.5);
    }

    /// <summary>
    /// Removes a theme of the user's and what was built from it. What it already put on the PC (skin, cursor, sounds …) is not
    /// touched: switch to another theme first.
    /// </summary>
    public void Delete(string slug)
    {
        if (!library.IsUserTheme(slug)) throw new ThemeException($"'{slug}' is not a user-made theme, so it cannot be deleted here.");
        foreach (string folder in new[] { library.Build(slug), library.Folder(slug) })        // the definition last: a half-done delete can be repeated
            if (Directory.Exists(folder)) Directory.Delete(folder, recursive: true);
    }

    // ------------------------------------------------------------------ to a file, and from one
    /// <summary>Writes the theme's definition and its picture or video (not what was built) into one file, which is a zip.</summary>
    public void Export(string slug, string file)
    {
        var theme = Load(slug);
        string source = Source(theme);
        if (!File.Exists(source)) throw new ThemeException($"The theme's source {Words(theme["backdrop"]?["kind"])} is missing, so it cannot be exported.");
        var kept = new JsonObject();
        foreach (string key in new[] { "format", "maker", "name", "description", "author", "tags", "seeds", "backdrop", "sounds", "created", "modified" })
            if (theme[key] is { } value) kept[key] = value.DeepClone();
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(file))!);
        using var zip = new ZipArchive(File.Create(file), ZipArchiveMode.Create);
        using (var entry = zip.CreateEntry(Definition).Open()) entry.Write(Output.Utf8(kept.ToJsonString(Form)));
        zip.CreateEntryFromFile(source, "source/" + Path.GetFileName(source), CompressionLevel.NoCompression);      // pictures and videos don't shrink
    }

    /// <summary>
    /// Adds a theme from a file made by Export and returns its slug.
    ///
    /// The file is not trusted. Only two entries are accepted: user_theme.json and one picture or video under source/; anything
    /// else (other kinds of file, paths that leave the folder, entries that are too large) refuses the whole file. Nothing in it
    /// is ever run: the definition is written afresh from the checked name, colours and choice of backdrop.
    /// </summary>
    public string Import(string file, bool replace = false)
    {
        ZipArchive zip;
        try { zip = ZipFile.OpenRead(file); }
        catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException) { throw new ThemeException("That file is not a Theme Mania theme."); }
        using (zip)
        {
            ZipArchiveEntry? definition = null, source = null;
            foreach (var entry in zip.Entries.Where(e => !e.FullName.EndsWith('/')))
            {
                string path = entry.FullName;
                if (path.Contains('\\') || path.StartsWith('/') || path.Contains(':') || path.Split('/').Contains("..") || path != path.Trim())
                    throw new ThemeException("That theme file is not safe to open (it names a path outside the theme).");
                if (path == Definition)
                {
                    if (entry.Length > MostDescription) throw new ThemeException("That theme file is damaged (its description is far too large).");
                    if (definition != null) throw new ThemeException("That file is not a Theme Mania theme.");
                    definition = entry;
                }
                else if (SourceRule().IsMatch(path) && PictureTypes.Concat(VideoTypes).Contains(Path.GetExtension(path).ToLowerInvariant()))
                {
                    if (source != null || entry.Length > MostSource) throw new ThemeException("That theme file is not one Theme Mania made (more than one backdrop, or one too large).");
                    source = entry;
                }
                else throw new ThemeException($"That theme file holds something that does not belong in a theme ({path[..Math.Min(60, path.Length)]}).");
            }
            if (definition is null || source is null) throw new ThemeException("That file is not a Theme Mania theme.");

            JsonObject? theme;
            try { theme = JsonNode.Parse(Unpacked(definition, MostDescription), documentOptions: Strict) as JsonObject; }
            catch (Exception e) when (e is JsonException or InvalidDataException or DecoderFallbackException) { throw new ThemeException("That theme file is damaged (its description cannot be read)."); }
            if (theme?["seeds"] is not JsonObject given) throw new ThemeException("That theme file is damaged (it has no colours).");
            if (theme["format"]?.GetValueKind() == JsonValueKind.Number && theme["format"]!.GetValue<double>() > Format)
                throw new ThemeException("That theme was made by a newer Theme Mania. Update Theme Mania, then import it again.");
            var seeds = new JsonObject();
            foreach (string seed in Seeds.Names)
                seeds[seed] = Tone.Read(given[seed])?.Hex() ?? throw new ThemeException($"That theme file is damaged (its {seed} colour cannot be read).");
            string name = CleanName(Words(theme["name"])), type = Path.GetExtension(source.FullName).ToLowerInvariant();
            string kind = PictureTypes.Contains(type) ? "picture" : "video";
            CheckFree(name, SlugFor(name), replace);                           // before unpacking anything

            string made = Path.Combine(Path.GetTempPath(), "tm_import_" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(made);
            try
            {
                string picture = Path.Combine(made, kind + type);              // a file name of our own
                using (var from = source.Open())
                using (var to = File.Create(picture)) Copy(from, to, MostSource);
                var backdrop = new JsonObject { [kind] = picture };
                foreach (string key in new[] { "effects", "seconds", "strength" })
                    if (theme["backdrop"] is JsonObject b && b[key] is { } value) backdrop[key] = value.DeepClone();
                return Create(new(name, seeds, backdrop, Words(theme["description"]), Words(theme["author"]), theme["tags"], Words(theme["sounds"])), replace);
            }
            finally { Directory.Delete(made, recursive: true); }
        }
    }

    private static string Unpacked(ZipArchiveEntry entry, long most)
    {
        using var from = entry.Open();
        using var to = new MemoryStream();
        Copy(from, to, most);
        return new UTF8Encoding(false, throwOnInvalidBytes: true).GetString(to.ToArray()) is var text ? text.TrimStart('\uFEFF') : "";
    }

    /// <summary>Copies no more than an entry may hold, whatever size it says it has.</summary>
    private static void Copy(Stream from, Stream to, long most)
    {
        var bytes = new byte[1 << 20];
        for (int read; (read = from.Read(bytes)) > 0;)
        {
            if ((most -= read) < 0) throw new ThemeException("That theme file is damaged (its backdrop is larger than it says).");
            to.Write(bytes, 0, read);
        }
    }
}
