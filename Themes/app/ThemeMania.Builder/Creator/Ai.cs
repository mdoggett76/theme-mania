using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using Mania.Common.Ai.Skills;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Creator;

/// <summary>
/// What the theme creator says to the AI (the common Theme Designer skill), and what it makes of the answer. Asking it is AskAi's part.
/// </summary>
public static class Ai
{
    private static readonly AiSkill Skill = SkillLibrary.Get(AiSetup.Program, SkillLibrary.ThemeDesigner);

    /// <summary>The form of the AI's answer: colours are "#RRGGBB", or null for "leave it as it is".</summary>
    private static JsonObject Schema()
    {
        JsonObject Colour(string what) => new() { ["type"] = new JsonArray("string", "null"), ["description"] = $"{what}, as \"#RRGGBB\"; null to leave it unchanged" };
        var parts = new JsonObject
        {
            ["summary"] = new JsonObject { ["type"] = "string", ["description"] = "what was chosen or changed, one or two short sentences" },
            ["surface"] = Colour("the dark window colour"), ["primary"] = Colour("the main accent"), ["secondary"] = Colour("the other end of the gradient"),
            ["alert"] = Colour("the close-button colour"), ["text"] = Colour("the main text colour"),
            ["description"] = new JsonObject { ["type"] = new JsonArray("string", "null"), ["description"] = "one sentence for the theme list" },
            ["tags"] = new JsonObject { ["type"] = "array", ["items"] = new JsonObject { ["type"] = "string" }, ["description"] = "three to six lower-case words" },
        };
        return new() { ["type"] = "object", ["additionalProperties"] = false, ["required"] = new JsonArray([.. parts.Select(p => (JsonNode)p.Key)]), ["properties"] = parts };
    }

    private static string Line(JsonNode? node, int most = 200) => UserThemes.OneLine(UserThemes.Words(node), most);

    /// <summary>
    /// The five colours, a one-line description and tags for the look the user described.
    /// </summary>
    /// <param name="request">what the user typed: the look they want, or a change such as "a bit darker"</param>
    /// <param name="before">the answer before this one: the AI is told to change only what was asked, and what it leaves alone is kept</param>
    /// <param name="ask">asks the AI {"system", "user", "schema", "temperature"}</param>
    /// <param name="skill">the Theme Designer skill, with what the user added to it; null for the skill as it ships</param>
    /// <returns>the colours, "description", "tags", "summary" (what the AI says it did), "notes" (what was put right here) and "history"</returns>
    public static JsonObject Seeds(string request, JsonObject? before, Func<JsonObject, JsonNode?> ask, AiSkill? skill = null)
    {
        request = UserThemes.OneLine(request, 2000);
        if (request == "") throw new ThemeException("Describe the look you want.");
        var now = before is { Count: > 0 } ? Creator.Seeds.Clean(before) : null;
        string description = Line(before?["description"]), state = "";
        var tags = UserThemes.CleanTags(before?["tags"]);
        List<JsonObject> history = [.. (before?["history"] as JsonArray ?? []).OfType<JsonObject>()];
        if (now != null)
        {
            state = "\nTHE THEME NOW:\n" + string.Join(", ", Creator.Seeds.Names.Select(n => $"{n} {now[n].Hex()}"))
                + $"\ndescription: {(description == "" ? "(none yet)" : description)}\ntags: {(tags.Count == 0 ? "(none yet)" : string.Join(", ", tags))}";
            if (history.Count > 0)
                state += "\n\nEARLIER IN THIS SESSION (already applied; the theme above is the result):\n"
                    + string.Join("\n", history.TakeLast(6).Select(t => $"- The user asked: \"{Line(t["request"], 300)}\". You answered: {Line(t["summary"], 300)}"));
        }
        string system = (skill ?? Skill).Prompt(new Dictionary<string, string> { ["now"] = state }, [now == null ? "new" : "adjusting"]);
        if (ask(new() { ["system"] = system, ["user"] = request, ["schema"] = Schema(), ["temperature"] = 0.4 }) is not JsonObject answer)
            throw new ThemeException("The AI's answer wasn't understood. Try again, or word it another way.");

        var notes = new List<string>();
        var got = now?.Json() ?? [];
        foreach (string name in Creator.Seeds.Names)
        {
            if (answer[name] is not { } value || value.ToString() is "" or "keep" or "null") continue;
            if (Tone.Read(value) is { } colour) got[name] = colour.Hex();
            else notes.Add($"The AI's {name} colour ({UserThemes.OneLine(value.ToString(), 30)}) wasn't a colour, so {(now != null ? "the earlier one was kept." : "one was chosen to fit the others.")}");
        }
        if (got.Count == 0) throw new ThemeException("The AI gave no colours. Try again, or word it another way.");
        var result = Creator.Seeds.Clean(got, notes).Json();
        var newTags = UserThemes.CleanTags(answer["tags"]);
        tags = newTags.Count > 0 ? newTags : tags.Count > 0 ? tags : ["dark", "custom"];
        if (!tags.Contains("dark")) tags.Insert(0, "dark");
        result["description"] = Line(answer["description"]) is { Length: > 0 } words ? words : description;
        result["tags"] = new JsonArray([.. tags.Select(t => (JsonNode)t)]);
        result["summary"] = Line(answer["summary"], 400);
        result["notes"] = new JsonArray([.. notes.Select(n => (JsonNode)n)]);
        history.Add(new() { ["request"] = request, ["summary"] = Line(answer["summary"], 400) });
        result["history"] = new JsonArray([.. history.TakeLast(12).Select(t => t.DeepClone())]);
        return result;
    }

    /// <summary>What the picture model is asked to paint: the theme's description as a calm 16:9 wallpaper in its colours.</summary>
    public static string WallpaperPrompt(string description, JsonObject? given, string name, AiSkill? skill = null)
    {
        string subject = UserThemes.OneLine(description, 4000).TrimEnd('.');
        if (subject == "") subject = name.Trim() is { Length: > 0 } called ? $"A scene to suit a desktop theme called “{called}”" : "An atmospheric scene";
        var seeds = given is { Count: > 0 } ? Creator.Seeds.Clean(given) : Creator.Seeds.Default;
        static string Word(Rgb c) => c.Word() switch { "black" => "near-black", "grey" => "charcoal", "white" => "pale", var word => word };
        var (surface, primary, secondary) = (seeds.Surface, seeds.Primary, seeds.Secondary);
        string accents = Word(primary) == Word(secondary) ? $"{Word(primary)} ({primary.Hex()} and {secondary.Hex()})" : $"{Word(primary)} ({primary.Hex()}) and {Word(secondary)} ({secondary.Hex()})";
        return (skill ?? Skill).Prompt(new Dictionary<string, string> { ["subject"] = subject, ["base"] = Word(surface), ["base-code"] = surface.Hex(), ["accents"] = accents }, task: "wallpaper");
    }

    /// <summary>Where painted pictures are kept.</summary>
    public static string PaintedFolder => Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") is { Length: > 0 } local ? local
        : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ThemeMania", "painted");

    /// <summary>Saves a picture the AI painted as a PNG. One that is smaller than the backdrop is enlarged to fill it.</summary>
    public static (int Width, int Height, bool Enlarged) KeepPainted(byte[] painted, string to)
    {
        Picture picture;
        string file = Path.Combine(Path.GetTempPath(), $"tm_painted_{Guid.NewGuid():N}");
        try
        {
            File.WriteAllBytes(file, painted);
            picture = Picture.LoadUpright(file);
        }
        catch (Exception e) when (e is IOException or InvalidDataException) { throw new ThemeException("The picture that came back could not be opened. Press Paint again."); }
        finally { File.Delete(file); }
        bool small = picture.Width < UserBackdrop.Width || picture.Height < UserBackdrop.Height;
        Directory.CreateDirectory(Path.GetDirectoryName(to)!);
        (small ? picture.Fill(UserBackdrop.Width, UserBackdrop.Height) : picture).SavePng(to);
        return (picture.Width, picture.Height, small);
    }
}
