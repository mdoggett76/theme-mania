using System.Text.Json;
using System.Text.Json.Nodes;
using Mania.Common.Ai.Skills;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Library;
using ThemeMania.Builder.Lighting;
using ThemeMania.Builder.Moving;
using ThemeMania.Builder.Preview;

namespace ThemeMania.Builder.Creator;

/// <summary>
/// What the app asks of the engine: the theme creator, the previews and the catalogue, downloads, the AI and the device lights.
/// Disposing of it gives the lights back and lets go of the Ollama the Mania programs share.
/// </summary>
public sealed partial class Calls : IDisposable
{
    /// <summary>One call being answered: what it was given, what it says meanwhile, and whether it was asked to stop.</summary>
    /// <param name="Happened">raises an event: its name and data</param>
    private sealed record Call(JsonObject Args, Action<string, JsonObject> Happened, CancellationToken Cancel)
    {
        public string Words(string name) => UserThemes.Words(Args[name]);
        public string[] List(string name) => [.. (Args[name] as JsonArray ?? []).Select(UserThemes.Words)];
        public double Number(string name, double usual) => Args[name]?.GetValue<double>() ?? usual;
        public bool Flag(string name) => Args[name]?.GetValue<bool>() ?? false;
        public (int Width, int Height) Size(string name) => ((int)Args[name]![0]!.GetValue<double>(), (int)Args[name]![1]!.GetValue<double>());
    }

    private const int PreviewWidth = 480, PreviewHeight = 270, PreviewRate = 15;

    private readonly ThemeLibrary _library;
    private readonly UserThemes _themes;
    private readonly Python _python;
    private readonly Dictionary<string, Func<Call, JsonNode?>> _calls;
    private readonly Downloads _downloads;
    private readonly AskAi _ai;
    private readonly Lights _lights;

    /// <param name="python">runs the sound scripts</param>
    /// <param name="log">told what goes wrong with the lights</param>
    /// <param name="downloads">this and what follows: in place of the real ones, for tests</param>
    public Calls(ThemeLibrary library, Python python, Action<string> log, Downloads? downloads = null, AskAi? ai = null, Lights? lights = null)
    {
        (_library, _themes, _python) = (library, new(library), python);
        (_downloads, _ai, _lights) = (downloads ?? new(Release.Load(library.Root).Repository), ai ?? new(new()), lights ?? new(log, LightMake.All(log)));
        _calls = new()
        {
            ["creator"] = _ => new JsonObject
            {
                ["library"] = library.Root, ["default_seeds"] = Seeds.Default.Json(), ["picture_types"] = Json(UserThemes.PictureTypes), ["video_types"] = Json(UserThemes.VideoTypes),
                ["effects"] = Json(Motion.Effects),
            },
            ["refresh_catalogue"] = _ => new Catalogue(library).Write(),
            ["expand"] = Expand,
            ["check_name"] = CheckName,
            ["seeds_from_picture"] = c => Seeds.FromPicture(c.Words("path")) is var (seeds, tags, notes) ? With(seeds.Json(), ("tags", Json(tags)), ("notes", Json(notes))) : null,
            ["seeds_from_ai"] = c => FromAi(c, Setup.Skill(SkillLibrary.ThemeDesigner), c.Args["previous"] as JsonObject),
            ["try_skill"] = c => FromAi(c, Setup.Skill(c.Words("skill")) with { Additions = c.Args["additions"]?.Deserialize<SkillAddition[]>() ?? [] }, null),
            ["load_theme"] = Load,
            ["make_theme"] = Make,
            ["delete_theme"] = c => Done(() => _themes.Delete(c.Words("slug"))),
            ["export_theme"] = c => Done(() => _themes.Export(c.Words("slug"), c.Words("file"))),
            ["import_theme"] = c => _themes.Import(c.Words("file"), c.Flag("replace")),
            ["picture_size"] = c => Picture.SizeOf(c.Words("path")) is var (width, height) ? new JsonArray(width, height) : throw new ThemeException("it is not a picture that can be read"),
            ["small_picture"] = c => Done(() => Picture.LoadUpright(c.Words("path")).Fill(c.Size("size").Width, c.Size("size").Height, Drawing.Smoothing.Bilinear).SavePng(c.Words("out"))),
            ["video_still"] = VideoStill,
            ["backdrop_still"] = c => Done(() => Still(c).SavePng(c.Words("out"))),
            ["play_motion"] = Play,
            ["wallpaper_prompt"] = c => Ai.WallpaperPrompt(c.Words("description"), c.Args["seeds"] as JsonObject, c.Words("name"), Setup.Skill(SkillLibrary.ThemeDesigner)),
            ["paint"] = Paint,
            ["ffmpeg"] = _ => new JsonObject { ["path"] = Ffmpeg.Find(library.Root)?.Path, ["download"] = FfmpegItems().Sum(i => i["size"]!.GetValue<long>()) },
            ["get_ffmpeg"] = GetFfmpeg,
            ["download"] = c => Done(() => _downloads.Install(library.Build(c.Words("slug")), c.Args["item"]!.AsObject(), Told(c), c.Cancel)),
            ["preview"] = c => new ThemePreview(library, c.Words("slug")).Pieces(c.Args["sizes"]!.AsObject(), c.Words("out")),
            ["preview_frames"] = c => Json(ThemePreview.Frames(Ffmpeg.Needed(library.Root), c.Words("video"), c.Size("size").Width, c.Size("size").Height, cancel: c.Cancel)),
        };
        foreach (var (name, answer) in ServiceCalls()) _calls[name] = answer;
    }

    public void Dispose()
    {
        _lights.Dispose();
        _ai.Dispose();
    }

    /// <summary>Keeps the Ollama the Mania programs share running while the app is open, when it is the chosen AI.</summary>
    public void KeepOllama() => _ai.KeepOllama();

    public bool Has(string call) => _calls.ContainsKey(call);

    /// <summary>Answers a call, on the thread it is made from. Problems: ThemeException when the words are for the user.</summary>
    public JsonNode? Answer(string call, JsonObject args, Action<string, JsonObject> happened, CancellationToken cancel) => _calls[call](new(args, happened, cancel));

    private static JsonArray Json(IEnumerable<string> words) => [.. words.Select(w => (JsonNode)w)];

    private static JsonObject With(JsonObject to, params (string Name, JsonNode? Value)[] more)
    {
        foreach (var (name, value) in more) to[name] = value;
        return to;
    }

    private static JsonNode? Done(Action action)
    {
        action();
        return null;
    }

    private static Action<long, long> Told(Call c) => (done, total) => c.Happened("progress", new() { ["done"] = done, ["total"] = total });

    /// <summary>A theme's colours from the AI, going by the skill given.</summary>
    private JsonObject FromAi(Call c, AiSkill skill, JsonObject? before) => Ai.Seeds(c.Words("request"), before, question => Asked(() => _ai.Ask(UserThemes.Words(question["system"]),
        UserThemes.Words(question["user"]), question["schema"]!.AsObject(), question["temperature"]!.GetValue<double>(), cancel: c.Cancel)), skill);

    private static JsonNode Expand(Call c)
    {
        var palette = new UserPalette(c.Args["seeds"] as JsonObject);
        var colours = new JsonObject(palette.Colours.Select(p => KeyValuePair.Create(p.Key, (JsonNode?)new JsonArray(p.Value.R, p.Value.G, p.Value.B)))) { ["TINT_EDGE"] = palette.Values["TINT_EDGE"]!.DeepClone() };
        return new JsonObject { ["seeds"] = Seeds.Clean(c.Args["seeds"] as JsonObject).Json(), ["corrected"] = palette.Seeds.Json(), ["palette"] = colours, ["notes"] = Json(palette.Notes) };
    }

    /// <summary>The name tidied, and its slug. A name already taken is refused, unless it is "mine": the theme the same window has already written.</summary>
    private JsonNode CheckName(Call c)
    {
        string name = UserThemes.CleanName(c.Words("name")), slug = UserThemes.SlugFor(name);
        _themes.CheckFree(name, slug, slug == c.Words("mine"));
        return new JsonObject { ["name"] = name, ["slug"] = slug };
    }

    /// <summary>A user theme's definition, and where its picture or video is.</summary>
    private JsonNode Load(Call c)
    {
        var theme = _themes.Load(c.Words("slug"));
        string source = "";
        try { source = _themes.Source(theme); }
        catch (ThemeException) { }
        theme["source"] = File.Exists(source) ? source : "";
        theme["seeds"] = Seeds.Clean(theme["seeds"] as JsonObject).Json();
        if (theme["backdrop"] is not JsonObject backdrop) theme["backdrop"] = backdrop = [];
        backdrop["effects"] = Json((backdrop["effects"] as JsonArray ?? []).Select(e => UserThemes.Words(e).Split(':')[0]));
        return theme;
    }

    /// <summary>Writes the theme and builds it. Events: created {slug}, progress {done, total, text}, log {line}.</summary>
    private JsonNode Make(Call c)
    {
        string slug = _themes.Create(new(c.Words("name"), c.Args["seeds"] as JsonObject, c.Args["backdrop"] as JsonObject, c.Words("description"), Tags: c.Args["tags"]), c.Flag("replace"));
        c.Happened("created", new() { ["slug"] = slug });
        var result = new ThemeBuild(_library, _python).Build(slug, (done, total, text) => c.Happened("progress", new() { ["done"] = done, ["total"] = total, ["text"] = text }),
            line => c.Happened("log", new() { ["line"] = line }), c.Cancel);
        return new JsonObject { ["slug"] = slug, ["missing"] = Json(result.Missing), ["contrast_ok"] = result.Readable };
    }

    // ------------------------------------------------------------------ the creator's small preview
    /// <summary>A frame of the video, a quarter of the way in, and what the video is like. Nothing when it cannot be read.</summary>
    private JsonNode? VideoStill(Call c)
    {
        var ffmpeg = Ffmpeg.Needed(_library.Root);
        VideoFacts facts;
        try { facts = ffmpeg.Facts(c.Words("path")); }
        catch (ThemeException) { return null; }
        ffmpeg.Make("take a still from the video", ["-ss", FormattableString.Invariant($"{facts.Seconds * 0.25:F2}"), "-i", c.Words("path"), "-frames:v", "1",
            "-vf", $"scale={PreviewWidth}:{PreviewHeight}:force_original_aspect_ratio=increase,crop={PreviewWidth}:{PreviewHeight}", "-c:v", "png", "-f", "image2", c.Words("out")], c.Cancel);
        return new JsonObject { ["width"] = facts.Width, ["height"] = facts.Height, ["seconds"] = facts.Seconds };
    }

    private static Motion Moving(Call c) => new(c.Words("path"), c.List("effects"), c.Number("seconds", 20), PreviewRate, PreviewWidth, PreviewHeight, c.Number("strength", 0.5));

    /// <summary>The picture as it is, or one moment of it with its motion.</summary>
    private static Picture Still(Call c) =>
        c.List("effects").Length == 0 ? Picture.LoadUpright(c.Words("path")).Fill(PreviewWidth, PreviewHeight) : Moving(c) is var motion ? motion.Frame(motion.Frames / 3) : null!;

    /// <summary>Sends the loop's frames (event frame {jpeg}) at the preview's speed until it is cancelled.</summary>
    private static JsonNode? Play(Call c)
    {
        var motion = Moving(c);
        var clock = System.Diagnostics.Stopwatch.StartNew();
        double due = 0;
        for (int i = 0; ; i = (i + 1) % motion.Frames)
        {
            c.Cancel.ThrowIfCancellationRequested();
            c.Happened("frame", new() { ["jpeg"] = Convert.ToBase64String(motion.Frame(i).Jpeg(88)) });
            due = Math.Max(due + 1000.0 / PreviewRate, clock.Elapsed.TotalMilliseconds);       // a slow PC drops behind rather than piling up
            c.Cancel.WaitHandle.WaitOne((int)Math.Max(0, due - clock.Elapsed.TotalMilliseconds));
        }
    }

    /// <summary>A picture painted by the chosen AI, kept in the "painted" folder.</summary>
    private JsonNode Paint(Call c)
    {
        string stem = "wallpaper";
        try { stem = UserThemes.SlugFor(c.Words("name")); }
        catch (ThemeException) { }
        string to = Path.Combine(c.Words("folder") is { Length: > 0 } folder ? folder : Ai.PaintedFolder, $"{stem}-{DateTime.Now:yyyyMMdd-HHmmss}.png");
        byte[] painted = Asked(() => _ai.Paint(c.Words("prompt"), UserBackdrop.Width, UserBackdrop.Height, cancel: c.Cancel));
        var (width, height, enlarged) = Ai.KeepPainted(painted, to);
        return new JsonObject { ["path"] = to, ["width"] = width, ["height"] = height, ["enlarged"] = enlarged };
    }

    // ------------------------------------------------------------------ ffmpeg
    /// <summary>
    /// What to download when ffmpeg is not on the PC: the "tools": {"ffmpeg": […]} entry of theme_files.json. Whatever an item
    /// says, its files go into the library's ffmpeg folder.
    /// </summary>
    private List<JsonObject> FfmpegItems()
    {
        var entry = _library.Downloads()["tools"]?["ffmpeg"];
        List<JsonObject> items = [.. (entry as JsonArray ?? [entry?.DeepClone()]).OfType<JsonObject>().Where(i => i["parts"] is JsonArray { Count: > 0 } && i["tag"] != null && i["sha256"] != null
            && i["size"]?.GetValueKind() == JsonValueKind.Number).Select(i => i.DeepClone().AsObject())];
        foreach (var item in items)
        {
            bool zip = UserThemes.Words(item["kind"]) == "zip";
            string name = UserThemes.Words(item["dest"]).Replace('\\', '/').Split('/')[^1];
            (item["kind"], item["dest"]) = zip ? ("zip", "ffmpeg") : ("file", "ffmpeg/" + (name == "" ? "ffmpeg.exe" : name));
        }
        return items;
    }

    private JsonNode? GetFfmpeg(Call c)
    {
        const string Yourself = " Install it yourself (for example, type “winget install ffmpeg” in a PowerShell window), then try again.";
        if (Ffmpeg.Find(_library.Root) is { } here) return here.Path;
        var items = FfmpegItems();
        if (items.Count == 0) throw new ThemeException("ffmpeg, the free video program that makes the backdrop, is not on this PC, and this version of Theme Mania cannot download it." + Yourself);
        long total = items.Sum(i => i["size"]!.GetValue<long>()), before = 0;
        var tell = Told(c);
        foreach (var item in items)
        {
            long start = before;
            _downloads.Install(_library.Root, item, (done, _) => tell(start + done, total), c.Cancel);
            before += item["size"]!.GetValue<long>();
        }
        return Ffmpeg.Find(_library.Root)?.Path ?? throw new ThemeException("ffmpeg was downloaded, but ffmpeg.exe was not in the download." + Yourself);
    }
}
