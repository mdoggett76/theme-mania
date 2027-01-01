using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Setup;

/// <summary>
/// The theme in Windows Terminal's settings: its colour scheme and window theme are added (or replaced), and made the
/// default for all profiles. Everything else is kept.
/// </summary>
public static class TerminalTheme
{
    public static void Add(Palette p, string from, string to)
    {
        var settings = JsonNode.Parse(SettingsText.Load(from).Text)!.AsObject();
        Replace(settings, "schemes", Scheme(p));
        Replace(settings, "themes", Window(p));
        settings["theme"] = p.Name;
        var defaults = Child(Child(settings, "profiles"), "defaults");
        foreach (var (name, value) in Defaults(p)) defaults[name] = value?.DeepClone();
        Output.Json(to, settings, indent: 4);
    }

    private static JsonObject Child(JsonObject parent, string name)
    {
        if (!parent.ContainsKey(name)) parent[name] = new JsonObject();
        return parent[name]!.AsObject();
    }

    private static void Replace(JsonObject settings, string list, JsonObject ours)
    {
        string name = ours["name"]!.GetValue<string>();
        var others = settings[list]?.AsArray().Where(x => (x!["name"] as JsonValue)?.ToString() != name).Select(x => x!.DeepClone()) ?? [];
        settings[list] = new JsonArray([.. others, ours]);
    }

    private static JsonObject Scheme(Palette p) => new()
    {
        ["name"] = p.Name,
        ["background"] = p.Bg0.Hex(), ["foreground"] = p.UiText.Hex(),
        ["cursorColor"] = p.GreenHi.Hex(), ["selectionBackground"] = p.TerminalText("selectionBackground"),
        ["black"] = p.Bg0.Hex(), ["brightBlack"] = p.TerminalText("brightBlack"),
        // a theme can have its own red and green, so that differences and errors still read
        ["red"] = p.TerminalText("red", p.Red), ["brightRed"] = p.TerminalText("brightRed", p.RedHi),
        ["green"] = p.TerminalText("green", p.Green), ["brightGreen"] = p.TerminalText("brightGreen", p.GreenHi),
        ["yellow"] = p.TerminalText("yellow"), ["brightYellow"] = p.TerminalText("brightYellow"),
        ["blue"] = p.TerminalText("blue"), ["brightBlue"] = p.TerminalText("brightBlue"),
        ["purple"] = p.TerminalText("purple"), ["brightPurple"] = p.TerminalText("brightPurple"),
        ["cyan"] = p.TerminalText("cyan"), ["brightCyan"] = p.TerminalText("brightCyan"),
        ["white"] = p.TerminalText("white"), ["brightWhite"] = p.Text.Hex(),
    };

    private static JsonObject Window(Palette p) => new()
    {
        ["name"] = p.Name,
        ["window"] = new JsonObject { ["applicationTheme"] = "dark", ["useMica"] = false },
        ["tabRow"] = new JsonObject { ["background"] = p.Bg0.Hex(255), ["unfocusedBackground"] = p.Bg0.Hex(255) },
        ["tab"] = new JsonObject
        {
            ["background"] = p.Bg2.Hex(255), ["unfocusedBackground"] = p.Bg1.Hex(255), ["showCloseButton"] = "hover",
        },
    };

    private static JsonObject Defaults(Palette p) => new()
    {
        ["colorScheme"] = p.Name, ["cursorShape"] = "filledBox",
        ["font"] = new JsonObject { ["face"] = "Cascadia Mono", ["size"] = 11 },
        ["padding"] = "10", ["opacity"] = 96, ["useAcrylic"] = false,
    };
}
