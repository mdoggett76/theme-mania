using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.VisualTree;
using Mania.Common.Ai.Skills;
using Mania.Common.Suite;
using static ThemeMania.Tests.Screens;

namespace ThemeMania.Tests;

/// <summary>The AI Skills page the Mania programs share, as Theme Mania's Settings has it.</summary>
[Collection("Screens")]
public sealed class Skills(Screens screens) : IDisposable
{
    private readonly FakeEngine _engine = new();
    private readonly SharedFolder _folder = new(Path.Combine(Path.GetTempPath(), "tm-skills-" + Guid.NewGuid().ToString("N")));

    public void Dispose()
    {
        if (Directory.Exists(_folder.Path)) Directory.Delete(_folder.Path, true);
    }

    private AiSkill Skill => SkillLibrary.Get("theme-mania", SkillLibrary.ThemeDesigner, _folder);

    private string Told(IReadOnlyCollection<string>? now = null) => Skill.Prompt(new Dictionary<string, string> { ["now"] = "" }, now);

    private static IEnumerable<T> All<T>(Window window) where T : Control => window.GetVisualDescendants().OfType<T>();

    /// <summary>A button by what it says, or by the longer name a screen reader gives it.</summary>
    private static async Task Click(Window window, string name)
    {
        await Draw(window, "");
        All<Button>(window).First(b => b.Content as string == name || AutomationProperties.GetName(b) == name).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        await Draw(window, "");
    }

    private static TextBox Box(Window window, string name) => All<TextBox>(window).Single(b => AutomationProperties.GetName(b) == name);

    private static bool Shows(Window window, string words) => All<TextBlock>(window).Any(t => t.IsEffectivelyVisible && t.Text?.Contains(words) == true);

    [Fact]
    public Task An_addition_is_written_tried_saved_switched_off_and_deleted() => screens.Run(async () =>
    {
        var window = new ManiaWindow { Width = 820, Height = 860, Content = new ScrollViewer { Content = AiSkills.Page(_engine, _folder) } };
        window.Show();
        await Draw(window, "ai-skills");
        Assert.DoesNotContain(All<Button>(window), b => b.Content as string is "Edit…" or "Delete");       // nothing that ships can be changed
        await Click(window, "Add an instruction…");
        await Click(window, "Save instruction");
        Assert.True(Shows(window, "Write what to tell the AI first."));
        Box(window, "Name").Text = "High contrast";
        Box(window, "What the AI is told").Text = "I like high contrast, so make it stronger than usual.";
        Box(window, "What to ask").Text = "a calm forest theme";
        _engine.On("try_skill", args => new Dictionary<string, string>(FakeEngine.Seeds) { ["summary"] = args["additions"]!.AsArray().Count == 0 ? "Soft greens." : "Strong greens." });
        await Click(window, "Try it");
        await Until(() => Shows(window, "Strong greens."));
        Assert.True(Shows(window, "Soft greens."));
        Assert.Empty(Skill.Additions);                                                                 // trying saves nothing
        await Draw(window, "ai-skills-edit");
        await Click(window, "Save instruction");
        Assert.Contains("make it stronger than usual", Told());
        await Draw(window, "ai-skills-yours");

        await Click(window, "Switch off High contrast");
        Assert.DoesNotContain("make it stronger than usual", Told());
        await Click(window, "Delete High contrast");
        Assert.Single(Skill.Additions);                                                                // the first press only asks
        await Click(window, "Delete High contrast");
        Assert.Empty(Skill.Additions);
        window.Close();
    });

    [Fact]
    public Task A_correction_waits_for_the_user_after_an_update_changes_its_part() => screens.Run(async () =>
    {
        var part = Skill.Parts.First(p => p.CanBeCorrected);
        new SkillAdditions(_folder).Save(new(SkillLibrary.ThemeDesigner, part.Kind, "Mine", "Do it my way.") { Corrects = part.Id, Seen = ["older"] });
        new SkillAdditions(_folder).Save(new(SkillLibrary.ThemeDesigner, part.Kind, "Left over", "Old words.") { Corrects = "no-such-part", Seen = ["older"] });
        var window = new ManiaWindow { Width = 820, Height = 860, Content = new ScrollViewer { Content = AiSkills.Page(_engine, _folder) } };
        window.Show();
        await Draw(window, "ai-skills-check");
        Assert.DoesNotContain("Do it my way.", Told());
        await Click(window, "Use again Mine");
        Assert.Contains("Do it my way.", Told(part.When));
        await Click(window, "Edit Left over");
        await Click(window, "Keep it as an addition of its own");
        Assert.Contains("Old words.", Told());
        window.Close();
    });

    [Fact]
    public Task An_addition_there_is_no_room_for_is_not_saved() => screens.Run(async () =>
    {
        var store = new SkillAdditions(_folder);
        for (int i = 0; i < 2; i++) store.Save(new(SkillLibrary.ThemeDesigner, SkillPartKind.Topic, "Long", new('x', 1500)));
        var window = new ManiaWindow { Width = 820, Height = 860, Content = new ScrollViewer { Content = AiSkills.Page(_engine, _folder) } };
        window.Show();
        await Click(window, "Add a topic…");
        Box(window, "What the AI is told").Text = new('y', 1400);
        await Click(window, "Save topic");
        Assert.True(Shows(window, "There isn't room for that"));
        Assert.Equal(2, Skill.Additions.Count);
        window.Close();
    });
}
