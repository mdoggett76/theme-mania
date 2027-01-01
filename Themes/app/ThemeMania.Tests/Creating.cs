using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Creator;
using ThemeMania.Builder.Library;
using ThemeMania.Builder.Lighting;
using ThemeMania.Builder.Moving;

namespace ThemeMania.Tests;

/// <summary>These tests change what the whole program sees (PATH, the shared folder), so they run by themselves.</summary>
[CollectionDefinition("Alone", DisableParallelization = true)]
public class AloneCollection;

/// <summary>
/// The theme library: its definitions, the catalogue, the themes a user makes. Everything is done to a library made for the
/// test, with three of Theme Mania's own themes in it. No AI is asked and nothing is downloaded from the internet.
/// </summary>
[Collection("Alone")]
public sealed class Creating : IDisposable
{
    private const string Mine = "Zz Maker Test";

    private static readonly ThemeLibrary Real = new(Paths.FindLibrary()!);
    private static readonly Dictionary<string, string> Good = new()
        { ["surface"] = "#0C131D", ["primary"] = "#56CEF6", ["secondary"] = "#1C4CC4", ["alert"] = "#EC4848", ["text"] = "#F2F8FF" };

    private readonly string _folder = Directory.CreateTempSubdirectory("tm_creating_").FullName;
    private readonly ThemeLibrary _library;
    private readonly UserThemes _themes;
    private readonly string _picture, _shared;
    private readonly string? _path = Environment.GetEnvironmentVariable("PATH");

    public Creating()
    {
        _library = new(Path.Combine(_folder, "library"));
        _themes = new(_library);
        foreach (string slug in new[] { "aqua", "lava", "reactor" })
        {
            Directory.CreateDirectory(_library.Folder(slug));
            foreach (string file in new[] { "theme.jsonc", "sounds.py" }) File.Copy(Path.Combine(Real.Folder(slug), file), Path.Combine(_library.Folder(slug), file));
        }
        _picture = Painted("wall.png", 320, 180, new(20, 40, 90), new(230, 120, 30), new(40, 160, 200));
        Environment.SetEnvironmentVariable("MANIA_SHARED", _shared = Path.Combine(_folder, "Mania"));
    }

    public void Dispose()
    {
        Environment.SetEnvironmentVariable("MANIA_SHARED", null);
        Environment.SetEnvironmentVariable("PATH", _path);
        Directory.Delete(_folder, recursive: true);
    }

    private string Painted(string name, int width, int height, params Rgb[] stripes)
    {
        var picture = new Picture(width, height);
        for (int y = 0; y < height; y++)
            for (int x = 0; x < width; x++) picture[x, y] = stripes[x * stripes.Length / width];
        string path = Path.Combine(_folder, name);
        picture.SavePng(path);
        return path;
    }

    private static JsonObject Colours(params (string Name, string? Colour)[] changes)
    {
        var seeds = new JsonObject(Good.Select(s => KeyValuePair.Create(s.Key, (JsonNode?)s.Value)));
        foreach (var (name, colour) in changes) seeds[name] = colour;
        return seeds;
    }

    private static JsonObject Json(string text) => JsonNode.Parse(text)!.AsObject();

    private JsonObject FromPicture(string more = "") => Json($$"""{"picture": {{JsonValue.Create(_picture).ToJsonString()}}{{more}}}""");

    private string Create(string name = Mine, string more = "", bool replace = false) => _themes.Create(new(name, Colours(), FromPicture(more), "A test.", "Tester"), replace);

    // ------------------------------------------------------------------ definitions and the catalogue
    [Fact]
    public void Every_theme_of_our_own_can_be_read()
    {
        string[] slugs = [.. Real.Slugs().Where(Real.IsOwnTheme)];
        Assert.True(slugs.Length >= 15);
        foreach (string slug in slugs)
        {
            string build = Path.Combine(_folder, "facts", slug);
            var p = Real.Palette(slug);
            new ThemeFacts(p).Build(build, _ => { });
            var facts = Json(File.ReadAllText(Path.Combine(build, "theme.json")));
            Assert.Equal((slug, p.Name), (facts["slug"]!.GetValue<string>(), facts["name"]!.GetValue<string>()));
            Assert.Equal(File.Exists(Path.Combine(Real.Folder(slug), "CREDITS.md")), facts["credits"]!["items"]!.AsArray().Count > 0);
            Assert.True(JsonNode.DeepEquals(p.File(), Builder.Palette.Load(Path.Combine(build, "palette.json")).File()), slug);
        }
        Assert.Throws<ThemeException>(() => Real.Palette("no-such-theme"));
        Assert.Throws<ThemeException>(() => Real.Palette(".."));
    }

    [Fact]
    public void The_catalogue_has_every_theme_with_every_colour()
    {
        var themes = new Catalogue(Real).Make(shippedOnly: true)["themes"]!.AsArray();
        Assert.True(themes.Count >= 15);
        Assert.All(themes, t =>
        {
            Assert.Equal(19, t!["colours"]!.AsObject().Count);
            Assert.All(t["colours"]!.AsObject(), c => Assert.Matches("^#[0-9A-F]{6}$", c.Value!.GetValue<string>()));
            Assert.True(t["about"]!.GetValue<string>().Length <= 60);
        });
        Assert.Equal("#DA1636", themes.Single(t => t!["id"]!.GetValue<string>() == "reactor")!["colours"]!["gradientEnd"]!.GetValue<string>());      // it has no end of its own: its close colour
    }

    [Fact]
    public void The_catalogue_marks_a_users_theme_leaves_out_a_damaged_one_and_is_written_once()
    {
        Create();
        Directory.CreateDirectory(_library.Folder("my-bad"));
        File.WriteAllText(Path.Combine(_library.Folder("my-bad"), "user_theme.json"), "{");
        var catalogue = new Catalogue(_library);
        string path = catalogue.Write();
        Assert.Equal([("aqua", false), ("lava", false), ("my-zz-maker-test", true), ("reactor", false)],
            Json(File.ReadAllText(path))["themes"]!.AsArray().Select(t => (t!["id"]!.GetValue<string>(), t["userMade"]!.GetValue<bool>())));
        var then = new DateTime(2020, 1, 1, 0, 0, 0, DateTimeKind.Utc);
        File.SetLastWriteTimeUtc(path, then);
        catalogue.Write();
        Assert.Equal(then, File.GetLastWriteTimeUtc(path));
        Assert.Single(Directory.GetFiles(_shared));
        Assert.Equal(3, catalogue.Make(shippedOnly: true)["themes"]!.AsArray().Count);
    }

    [Fact]
    public void The_suites_file_keeps_what_others_wrote_and_is_never_overwritten_when_newer_or_damaged()
    {
        string suite = Path.Combine(_shared, "suite.json");
        var catalogue = new Catalogue(_library);
        Directory.CreateDirectory(_shared);
        File.WriteAllText(suite, """{"format": 1, "later": 1, "programs": {"retro-mania": {"name": "Retro Mania"}}}""");
        catalogue.SetSuiteTheme("lava");
        var now = Json(File.ReadAllText(suite));
        Assert.Equal(("lava", 1, "Retro Mania"), (now["theme"]!.GetValue<string>(), now["later"]!.GetValue<int>(), now["programs"]!["retro-mania"]!["name"]!.GetValue<string>()));
        Assert.Throws<ThemeException>(() => catalogue.SetSuiteTheme("no-such-theme"));
        foreach (string text in new[] { """{"format": 2}""", "damaged" })
        {
            File.WriteAllText(suite, text);
            Assert.ThrowsAny<Exception>(() => catalogue.SetSuiteTheme("lava"));
            Assert.Equal(text, File.ReadAllText(suite));
            Assert.Single(Directory.GetFiles(_shared));
        }
        File.Delete(suite);
        string held = suite + ".lock";                                         // another program is changing it: waited for
        File.WriteAllText(held, "");
        var started = DateTime.UtcNow;
        using var gone = new Timer(_ => File.Delete(held), null, 300, Timeout.Infinite);
        catalogue.SetSuiteTheme("lava");
        Assert.True(DateTime.UtcNow - started > TimeSpan.FromMilliseconds(250));
    }

    // ------------------------------------------------------------------ colours
    private static UserPalette Readable(JsonObject? seeds)
    {
        var made = new UserPalette(seeds);
        Rgb C(string name) => made.Colours[name];
        foreach (var (words, under, least) in new[]
        {
            ("TEXT", "BG_1", 4.5), ("TEXT", "BG_2", 4.5), ("TEXT", "BG_3", 4.5), ("TEXT", "SKIN_SELECTION", 4.5), ("TEXT_ON_GREEN", "GREEN", 4.5), ("TEXT_ON_GREEN", "GREEN_LO", 4.5),
            ("TEXT_ON_RED", "RED", 3), ("TEXT_ON_RED", "RED_LO", 3), ("TEXT_INACTIVE", "BG_2", 4.5), ("TEXT_2", "BG_1", 4.5), ("GREEN", "BG_1", 3), ("GRAD_END", "BG_1", 2.3), ("RED", "BG_2", 3),
        })
            Assert.True(Rgb.Contrast(C(words), C(under)) >= least, $"{words} on {under} with {seeds?.ToJsonString()}");
        Assert.True(C("BG_0").Luminance < C("BG_1").Luminance && C("BG_3").Luminance < C("BG_4").Luminance && C("BG_1").Luminance < 0.02);
        return made;
    }

    [Fact]
    public void Whatever_colours_are_chosen_the_theme_can_be_read()
    {
        var good = Readable(Colours());
        Assert.Empty(good.Notes);
        Assert.Equal(Good["primary"], good.Colours["GREEN"].Hex());
        Assert.Contains(Readable(Colours(("surface", "#C0C8D0"))).Notes, n => n.Contains("dark themes only"));
        Readable(null);
        foreach (string seeds in new[]
        {
            """{"surface":"#C0C8D0","primary":"#1010A0","secondary":"#1010A0","alert":"#400000","text":"#202020"}""", """{"surface":"#000000","primary":"#FFFFFF","secondary":"#FFFFFF","alert":"#FF0000","text":"#FFFFFF"}""",
            """{"surface":"#300030","primary":"#00FF00","secondary":"#FF00FF"}""", """{"primary":"#FF0000"}""", """{"primary":"#808080","secondary":"#808080","alert":"#808080"}""",
            """{"surface":"#FFFFFF","primary":"#000000","secondary":"#000000","alert":"#000000","text":"#000000"}""", """{"surface":"#201000","primary":"#FFFF00","secondary":"#FFE000","alert":"#FFA000"}""",
        }) Readable(Json(seeds));

        // and it comes out as it did in Python, to the last digit: the sum is of what both made of these
        var all = new StringBuilder();
        for (int hue = 0; hue < 360; hue += 30)
            foreach (var (strength, bright) in new[] { (1, 1), (0.6, 0.5), (0.2, 0.9), (1, 0.25) })
                all.Append(string.Join(' ', Readable(Colours(("surface", Tone.FromHsv(hue + 180, 0.5, 0.1).Hex()), ("primary", Tone.FromHsv(hue, strength, bright).Hex()),
                    ("secondary", Tone.FromHsv(hue + 90, strength, bright).Hex()), ("alert", Tone.FromHsv(hue + 200, strength, bright).Hex()), ("text", null))).Colours.Select(c => c.Key + c.Value.Hex()))).Append('\n');
        Assert.Equal("48b80054bf545d49fd51276e11507e76f484d46fc4949a706c663fc18601fa17", Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(all.ToString()))));
    }

    [Fact]
    public void Colours_come_from_a_picture()
    {
        var (seeds, tags, notes) = Seeds.FromPicture(_picture);
        Assert.True(seeds.Surface.Luminance < 0.012);
        Assert.True(Tone.HueGap(seeds.Primary.Hue(), seeds.Secondary.Hue()) >= 30);
        Assert.Contains("dark", tags);
        Assert.Empty(notes);
        Assert.Empty(Readable(seeds.Json()).Notes);
        var grey = Seeds.FromPicture(Painted("grey.png", 320, 180, new(20, 20, 20), new(120, 120, 120), new(230, 230, 230)));
        Assert.NotEmpty(grey.Notes);
        Readable(grey.Seeds.Json());
        File.WriteAllText(Path.Combine(_folder, "p.png"), "not a picture");
        Assert.Throws<ThemeException>(() => Seeds.FromPicture(Path.Combine(_folder, "p.png")));
    }

    // ------------------------------------------------------------------ the AI
    [Fact]
    public void The_ai_is_asked_for_everything_first_and_then_only_for_changes()
    {
        JsonObject asked = [];
        JsonObject Ask(string request, JsonObject? before, string answer) => Ai.Seeds(request, before, question =>
        {
            asked = question;
            return JsonNode.Parse(answer);
        });
        var first = Ask("a night thunderstorm", null, """{"summary":"A stormy look.","surface":"#0c0e20","primary":"#FFE230","secondary":"#7046E8","alert":"#BE7CFF","text":"#F4F4FF","description":"Thunderstorm theme.","tags":["Dark","blue","Sky!","blue"]}""");
        Assert.Equal("#0C0E20", first["surface"]!.GetValue<string>());
        Assert.Equal(["dark", "blue", "sky"], first["tags"]!.AsArray().Select(t => t!.GetValue<string>()));
        Assert.Contains("Never answer null", asked["system"]!.GetValue<string>());
        Assert.Equal("a night thunderstorm", asked["user"]!.GetValue<string>());
        Assert.Equal(asked["schema"]!["properties"]!.AsObject().Select(p => p.Key), asked["schema"]!["required"]!.AsArray().Select(n => n!.GetValue<string>()));

        var then = Ask("a bit darker", first, """{"summary":"Darker.","surface":"#060A10","primary":null,"secondary":null,"alert":null,"text":null,"description":null,"tags":[]}""");
        Assert.Equal(("#060A10", "#FFE230", "Thunderstorm theme."), (then["surface"]!.GetValue<string>(), then["primary"]!.GetValue<string>(), then["description"]!.GetValue<string>()));
        Assert.Equal(["a night thunderstorm", "a bit darker"], then["history"]!.AsArray().Select(h => h!["request"]!.GetValue<string>()));
        string system = asked["system"]!.GetValue<string>();
        Assert.Contains("THE THEME NOW", system);
        Assert.Contains("#FFE230", system);
        Assert.Contains("The user asked: \"a night thunderstorm\"", system);

        var odd = Ask("anything", null, """{"summary":"x","surface":"navy","primary":"#56CEF6","secondary":"","alert":null,"text":"#12","description":7,"tags":"dark"}""");
        Assert.NotEmpty(odd["notes"]!.AsArray());
        Assert.All(Seeds.Names, n => Assert.Matches("^#[0-9A-F]{6}$", odd[n]!.GetValue<string>()));
        foreach (string bad in new[] { "\"not colours\"", """{"summary":"none"}""" }) Assert.Throws<ThemeException>(() => Ask("anything", null, bad));
        Assert.Throws<ThemeException>(() => Ask("   ", null, "{}"));
    }

    [Fact]
    public void A_painted_picture_is_asked_for_in_the_themes_colours_and_made_large_enough()
    {
        string prompt = Ai.WallpaperPrompt("Thunderstorm theme in dark blues.", Colours(), "Storm");
        Assert.All(new[] { "Thunderstorm theme in dark blues.", "16:9", "No text", "lower third", "#56CEF6", "blue" }, w => Assert.Contains(w, prompt));
        Assert.Contains("“Storm”", Ai.WallpaperPrompt("", null, "Storm"));
        Assert.StartsWith("An atmospheric scene.", Ai.WallpaperPrompt("", null, ""));
        string to = Path.Combine(_folder, "a", "p.png");
        Assert.Equal((320, 180, true), Ai.KeepPainted(File.ReadAllBytes(_picture), to));
        Assert.Equal((2560, 1440), Picture.SizeOf(to));
        Assert.Throws<ThemeException>(() => Ai.KeepPainted("not a picture"u8.ToArray(), to));
    }

    // ------------------------------------------------------------------ a user's themes
    [Fact]
    public void Names_are_kept_safe_and_our_own_are_taken()
    {
        Assert.Equal("my-creator-test", UserThemes.SlugFor("Creator Test"));
        foreach (string bad in new[] { "", "x", "../etc", "Bad/Name", new string('a', 50), "Semi;colon", " ", "Dot.Name", "Name\n" + "x\0" }) Assert.Throws<ThemeException>(() => UserThemes.CleanName(bad));
        foreach (string own in new[] { "Aqua", "LAVA", "reactor" }) Assert.Throws<ThemeException>(() => Create(own));
        foreach (string slug in new[] { "aqua", "..", "", "no-such-theme" }) Assert.Throws<ThemeException>(() => _themes.Delete(slug));
        Assert.True(_library.IsOwnTheme("aqua"));
    }

    [Fact]
    public void A_theme_is_made_changed_and_deleted()
    {
        string slug = Create(more: ""","effects":["drift","snow:0.8"],"seconds":12""");
        Assert.Equal("my-zz-maker-test", slug);
        Assert.Equal(["source", "user_theme.json"], Directory.GetFileSystemEntries(_library.Folder(slug)).Select(Path.GetFileName).Order());
        var made = _themes.Load(slug);
        Assert.True(JsonNode.DeepEquals(Json("""{"kind":"picture","file":"source/picture.png","effects":["drift","snow:0.8"],"seconds":12,"strength":0.5}"""), made["backdrop"]));
        Assert.Equal(Good["primary"], _library.Palette(slug).Green.Hex());
        Assert.Throws<ThemeException>(() => Create());                         // the same name again
        _themes.Create(new(Mine, Colours(("primary", "#FFB030")), null), replace: true);               // new colours, the backdrop kept
        var changed = _themes.Load(slug);
        Assert.Equal(("#FFB030", "Tester"), (changed["seeds"]!["primary"]!.GetValue<string>(), changed["author"]!.GetValue<string>()));
        Assert.True(JsonNode.DeepEquals(made["backdrop"], changed["backdrop"]));
        _themes.Delete(slug);
        Assert.False(Directory.Exists(_library.Folder(slug)));

        File.WriteAllText(Path.Combine(_folder, "fake.png"), "not a picture");
        foreach (string backdrop in new[] { "{}", """{"picture":"missing.png"}""", $$"""{"video":{{JsonValue.Create(_picture).ToJsonString()}}}""", $$"""{"picture":{{JsonValue.Create(Path.Combine(_folder, "fake.png")).ToJsonString()}}}""" })
            Assert.Throws<ThemeException>(() => _themes.Create(new(Mine, Colours(), Json(backdrop))));
        Assert.Throws<ThemeException>(() => Create(more: ""","effects":["explode"]"""));
        Assert.Throws<ThemeException>(() => _themes.Create(new(Mine, Colours(), null)));
        Assert.False(_library.IsUserTheme(slug));
    }

    [Fact]
    public void A_theme_goes_to_a_file_and_comes_back()
    {
        string slug = Create(more: ""","effects":["fog"]"""), file = Path.Combine(_folder, "t" + UserThemes.ExportType);
        _themes.Export(slug, file);
        using (var zip = ZipFile.OpenRead(file)) Assert.Equal(["source/picture.png", "user_theme.json"], zip.Entries.Select(e => e.FullName).Order());
        Assert.Throws<ThemeException>(() => _themes.Import(file));             // still there
        _themes.Delete(slug);
        Assert.Equal(slug, _themes.Import(file));
        var theme = _themes.Load(slug);
        Assert.Equal((Mine, "Tester", "fog"), (theme["name"]!.GetValue<string>(), theme["author"]!.GetValue<string>(), theme["backdrop"]!["effects"]![0]!.GetValue<string>()));
    }

    private string Package(string? definition, params (string Name, byte[]? Data)[] entries)
    {
        string path = Path.Combine(_folder, "in.tmtheme");
        File.Delete(path);
        using var zip = ZipFile.Open(path, ZipArchiveMode.Create);
        void Add(string name, byte[] data) { using var to = zip.CreateEntry(name).Open(); to.Write(data); }
        if (definition != null) Add("user_theme.json", Encoding.UTF8.GetBytes(definition));
        foreach (var (name, data) in entries) Add(name, data ?? File.ReadAllBytes(_picture));
        return path;
    }

    private static string Definition(string name = Mine, string more = "", string? seeds = null) => $$"""{"name":"{{name}}","seeds":{{seeds ?? Colours().ToJsonString()}}{{more}}}""";

    [Fact]
    public void A_theme_file_that_is_not_safe_is_refused()
    {
        byte[] evil = "import os"u8.ToArray();
        foreach (var entries in new (string, byte[]?)[][]
        {
            [("source/picture.png", null), ("theme.py", evil)], [("source/picture.png", null), ("backdrop.py", evil)], [("source/picture.png", null), ("../outside.png", null)],
            [("source/../../outside.png", null)], [("/abs/picture.png", null)], [("C:/picture.png", null)], [("source\\picture.png", null)], [("source/picture.png", null), ("source/second.png", null)],
            [("source/picture.exe", null)], [("source/sub/picture.png", null)], [("source/picture.png", "MZ not a picture"u8.ToArray())], [],
        }) Assert.Throws<ThemeException>(() => _themes.Import(Package(Definition(), entries)));
        foreach (string? definition in new[]
        {
            null, "text", "\"text\"", $$"""{"name":"{{Mine}}"}""", Definition("../x"), Definition("Aqua"), Definition(seeds: Colours(("primary", "javascript:")).ToJsonString()), Definition(more: ""","format":99"""),
            Definition(more: ""","name":"Twice" """),
        }) Assert.Throws<ThemeException>(() => _themes.Import(Package(definition, ("source/picture.png", null))));
        File.WriteAllText(Path.Combine(_folder, "plain.tmtheme"), "hello");
        Assert.Throws<ThemeException>(() => _themes.Import(Path.Combine(_folder, "plain.tmtheme")));
        Assert.Equal(["aqua", "lava", "reactor"], _library.Folders());
        Assert.Empty(Directory.GetFiles(_folder, "outside*", SearchOption.AllDirectories));
    }

    [Fact]
    public void A_theme_file_is_never_trusted_for_names_or_numbers()
    {
        string slug = _themes.Import(Package(Definition(more: $$"""
            ,"slug":"aqua","sounds":"../../evil","author":"{{new string('x', 500)}}","tags":["<script>","ok"],"description":"line one\nline two",
            "backdrop":{"kind":"video","file":"../../theme.jsonc","effects":["snow"],"seconds":99999}
            """), ("source/anything at all.png", null)));
        Assert.Equal("my-zz-maker-test", slug);
        var theme = _themes.Load(slug);
        Assert.True(JsonNode.DeepEquals(Json("""{"kind":"picture","file":"source/picture.png","effects":["snow"],"seconds":120,"strength":0.5}"""), theme["backdrop"]));
        Assert.Equal(("reactor", "line one line two"), (theme["sounds"]!.GetValue<string>(), theme["description"]!.GetValue<string>()));
        Assert.Equal(60, theme["author"]!.GetValue<string>().Length);
        Assert.Equal(["script", "ok"], theme["tags"]!.AsArray().Select(t => t!.GetValue<string>()));
    }

    // ------------------------------------------------------------------ backdrops and previews
    [Fact]
    public void A_moving_backdrop_moves_and_closes_its_loop()
    {
        var motion = new Motion(_picture, Motion.Effects, seconds: 4, framesPerSecond: 15, width: 160, height: 90);
        byte[] first = motion.Frame(0).Jpeg(95);
        Assert.Equal(first, motion.Frame(motion.Frames).Jpeg(95));             // the frame after the last is the first
        Assert.NotEqual(first, motion.Frame(motion.Frames / 2).Jpeg(95));
    }

    [Fact]
    public void A_preview_has_what_is_built_and_names_what_is_not()
    {
        string slug = Create(), build = _library.Build(slug);
        new ThemeFacts(_library.Palette(slug)).Build(build, _ => { });
        Directory.CreateDirectory(Path.Combine(build, "backdrop"));
        File.Copy(_picture, Path.Combine(build, "backdrop", "still_0000.png"));
        var got = Calls().Answer("preview", Json($$"""{"slug":"{{slug}}","sizes":{"view":[832,468],"emblem":37,"task_icon":28,"desk_icon":46,"pointer":34},"out":{{JsonValue.Create(Path.Combine(_folder, "preview")).ToJsonString()}}}"""), (_, _) => { }, default)!;
        Assert.Equal((832, 468), Picture.SizeOf(got["files"]!["backdrop"]!.GetValue<string>()));
        Assert.NotEmpty(got["parts"]!["missing"]!.AsArray());
        Assert.Equal(3, got["palette"]!["GREEN"]!.AsArray().Count);
    }

    // ------------------------------------------------------------------ downloads, lights, painting, building
    private Calls Calls(Downloads? downloads = null, AskAi? ai = null, params LightMake[] makes) => new(_library, new("no-such-python"), _ => { }, downloads, ai, new(_ => { }, makes));

    [Fact]
    public void Ffmpeg_is_downloaded_only_when_it_is_not_here_and_only_into_its_own_folder()
    {
        string exe = Path.Combine(_library.Root, "ffmpeg", "ffmpeg.exe"), served = Path.Combine(_folder, "served");
        Environment.SetEnvironmentVariable("PATH", "");
        Assert.Contains("winget install ffmpeg", Assert.Throws<ThemeException>(() => Calls().Answer("get_ffmpeg", [], (_, _) => { }, default)).Message);
        void Offer(params JsonObject[] items) => File.WriteAllText(Path.Combine(_library.Root, "theme_files.json"), new JsonObject { ["tools"] = new JsonObject { ["ffmpeg"] = new JsonArray(items) } }.ToJsonString());
        object? Get(List<string>? seen = null) => Calls(new("x/y", new Uri(served + "/").AbsoluteUri)).Answer("get_ffmpeg", [], (_, data) => seen?.Add(data.ToJsonString()), default)?.GetValue<string>();
        byte[] empty = Downloading.Zip(("LICENSE", "GPL"));
        Offer(Downloading.Publish(served, empty, "z", "zip", "../out", 1000));
        Assert.Equal(empty.Length, Calls().Answer("ffmpeg", [], (_, _) => { }, default)!["download"]!.GetValue<long>());
        Assert.Contains("was not in the download", Assert.Throws<ThemeException>(() => Get()).Message);

        Offer(Downloading.Publish(served, new byte[300], "a", "file", @"..\..\Windows\other.dll", 1000), Downloading.Publish(served, new byte[100], "b", "file", @"..\..\Windows\ffmpeg.exe", 1000));
        var seen = new List<string>();
        Assert.Equal(exe, Get(seen));
        Assert.Equal(["""{"done":300,"total":400}""", """{"done":400,"total":400}"""], seen);
        Assert.True(File.Exists(Path.Combine(_library.Root, "ffmpeg", "other.dll")));
        Directory.Delete(served, recursive: true);
        Assert.Equal(exe, Get());                                             // now it is here
    }

    private sealed class NoLights(LightColours colours) : Keeper("none", colours, _ => { }, null)
    {
        protected override void Send(LightColours lit, CancellationToken stop) { }
        protected override bool Failed(Exception problem) => false;
        protected override void Release() { }
    }

    [Fact]
    public void The_lights_are_given_the_themes_colours()
    {
        LightColours? given = null;
        using var calls = Calls(makes: new LightMake("Fake", () => true, () => true, c => { given = c; return new NoLights(c); }));
        Assert.True(calls.Answer("lights_there", [], (_, _) => { }, default)!.GetValue<bool>());
        Assert.Equal("on", calls.Answer("lights_apply", Json("""{"slug":"aqua"}"""), (_, _) => { }, default)!["state"]!.GetValue<string>());
        var p = _library.Palette("aqua");
        Assert.Equal(new LightColours(p.Green, p.GradEnd, p.Colour("BG_2")), given);
        Assert.Equal("stopped", calls.Answer("lights_stop", [], (_, _) => { }, default)!["makes"]!["Fake"]!.GetValue<string>());
    }

    [Fact]
    public void A_painted_picture_is_kept_as_large_as_the_backdrop()
    {
        using var server = new FakeServer(_ => FakeServer.Json($$"""{"data":[{"b64_json":"{{Convert.ToBase64String(File.ReadAllBytes(_picture))}}"}]}"""));
        var setup = new AiSetup(new SettingsFile(Path.Combine(_folder, "settings.json"))) { Engine = "openai" };
        setup.SetKey("openai", "not-a-real-key");
        var painted = Calls(ai: new(setup) { StandIn = server.Url })
            .Answer("paint", Json($$"""{"prompt":"a sea","name":"Zz Sea","folder":{{JsonValue.Create(_folder).ToJsonString()}}}"""), (_, _) => { }, default)!;
        Assert.Equal("a sea", server.Body(0)["prompt"]!.GetValue<string>());
        Assert.StartsWith("my-zz-sea-", Path.GetFileName(painted["path"]!.GetValue<string>()));
        Assert.True(painted["enlarged"]!.GetValue<bool>());
        Assert.Equal((2560, 1440), Picture.SizeOf(painted["path"]!.GetValue<string>()));
    }

    [Fact]
    public void A_build_that_fails_says_where_and_the_log_says_why()
    {
        Environment.SetEnvironmentVariable("PATH", "");                       // no ffmpeg: it stops at the backdrop
        var log = new List<string>();
        var problem = Assert.Throws<ThemeException>(() => Calls().Answer("make_theme", Json($$"""
            {"name":"{{Mine}}","seeds":{},"backdrop":{{FromPicture(""","seconds":4""").ToJsonString()}},"description":"","tags":null,"replace":false}
            """), (name, data) => { if (name == "log") log.Add(data["line"]!.GetValue<string>()); }, default));
        Assert.Contains("The build stopped at “Making the backdrop”", problem.Message);
        Assert.Contains(log, l => l.Contains("ffmpeg"));
    }
}
