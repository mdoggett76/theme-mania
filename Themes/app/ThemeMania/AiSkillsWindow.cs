using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Mania.Common.Ai;
using Mania.Common.Ai.Pages;
using Mania.Common.Ai.Skills;
using Mania.Common.Suite;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Creator;

namespace ThemeMania;

/// <summary>
/// Settings > AI Engine > AI Skills: what the AI is told, and the user's own additions. The page is the one the Mania programs
/// share; an addition made here works in Retro Mania too, unless it is kept to Theme Mania.
/// </summary>
public sealed class AiSkillsWindow : ManiaWindow
{
    private readonly IEngine _engine;

    public AiSkillsWindow(IEngine engine, SharedFolder folder)
    {
        _engine = engine;
        (Title, Width, Height, MinWidth, MinHeight) = ("Settings: AI Skills", 800, 860, 620, 480);
        (WindowStartupLocation, ShowInTaskbar) = (WindowStartupLocation.CenterOwner, false);
        var page = new SkillsPage(new(AiSetup.Program, folder, new("head", "hint", "card", "primary", "", "link"),
            new Dictionary<string, string> { ["theme-mania"] = "Theme Mania", ["retro-mania"] = "Retro Mania", ["system-mania"] = "System Mania" })
        {
            TryHint = _ => "A look, such as \u201ca calm forest theme\u201d",
            Try = Try,
        }) { Margin = new Thickness(0, 0, 16, 14) };
        Content = new ScrollViewer { Margin = new Thickness(18, 14, 6, 0), Content = page };
    }

    private async Task<string> Try(AiSkill skill, string request, CancellationToken cancel)
    {
        JsonObject answer;
        try { answer = (await _engine.Ask("try_skill", new { skill = skill.Id, request, additions = skill.Additions }, cancel: cancel))!.AsObject(); }
        catch (EngineException e) { throw new AiChatException(e.Words, e); }
        string Word(string name) => answer[name]?.GetValue<string>() ?? "";
        return string.Join("\n", new[] { Word("summary") }.Concat(Seeds.Names.Select(n => $"{char.ToUpperInvariant(n[0])}{n[1..]}: {Word(n)}")).Where(line => line != ""));
    }
}
