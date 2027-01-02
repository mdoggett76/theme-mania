using System.Text.Json.Nodes;
using Mania.Common.Ai;
using Mania.Common.Ai.Pages;
using Mania.Common.Ai.Skills;
using Mania.Common.Suite;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Creator;

namespace ThemeMania;

/// <summary>
/// Settings > AI Skills: what the AI is told, and the user's own additions. The page is the one the Mania programs share; an
/// addition made here works in Retro Mania too, unless it is kept to Theme Mania.
/// </summary>
public static class AiSkills
{
    public static SkillsPage Page(IEngine engine, SharedFolder folder) =>
        new(new(AiSetup.Program, folder, new("head", "hint", "card", "primary", "", "link"),
            new Dictionary<string, string> { ["theme-mania"] = "Theme Mania", ["retro-mania"] = "Retro Mania", ["system-mania"] = "System Mania" })
        {
            TryHint = _ => "A look, such as \u201ca calm forest theme\u201d",
            Try = (skill, request, cancel) => Try(engine, skill, request, cancel),
        });

    private static async Task<string> Try(IEngine engine, AiSkill skill, string request, CancellationToken cancel)
    {
        JsonObject answer;
        try { answer = (await engine.Ask("try_skill", new { skill = skill.Id, request, additions = skill.Additions }, cancel: cancel))!.AsObject(); }
        catch (EngineException e) { throw new AiChatException(e.Words, e); }
        string Word(string name) => answer[name]?.GetValue<string>() ?? "";
        return string.Join("\n", new[] { Word("summary") }.Concat(Seeds.Names.Select(n => $"{char.ToUpperInvariant(n[0])}{n[1..]}: {Word(n)}")).Where(line => line != ""));
    }
}
