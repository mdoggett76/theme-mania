using System.Text.Json.Nodes;
using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Notepad++ theme in the theme's colours, in build\&lt;theme&gt;\notepadpp\:
///
///   Theme Mania &lt;Name&gt;.xml    the theme: global styles + the main languages (goes in %APPDATA%\Notepad++\themes)
///   npp.json                  facts for Setup-Theme.ps1: the file name and Notepad++'s dark-mode window colours
///
/// Code colours come from <see cref="AppColours"/>.
/// </summary>
public sealed partial class NotepadTheme(Palette p) : IStep
{
    private const int Bold = 1, Italic = 2;

    private readonly AppColours a = new(p);
    private IReadOnlyDictionary<string, Rgb> S => a.Syntax;

    private Rgb ColourOf(string role) => role switch { "doc" => S["type"], "link" => a.Link, _ => S[role] };
    private static int StyleOf(string role) => role switch { "keyword" => Bold, "comment" => Italic, "doc" => Italic | Bold, _ => 0 };
    private static string H(Rgb c) => c.Hex()[1..];

    /// <summary>A dark tint of an accent, for marks behind text (text must still read on it).</summary>
    private Rgb Dark(Rgb c, double t = 0.62)
    {
        var dark = Mix(c, p.Bg0, t);
        while (Contrast(S["text"], dark) < 4.5 && t < 0.95)
        {
            t += 0.03;
            dark = Mix(c, p.Bg0, t);
        }
        return dark;
    }

    private sealed record Style(string Name, int Id, Rgb Colour, Rgb Background, int Font = 0, string Face = "", string Size = "");

    private IEnumerable<Style> GlobalStyles()
    {
        Rgb bg = p.Bg0, text = S["text"], dim = Lift(Mix(p.Text2, p.Bg1, 0.3), p.Bg1, 3.5), half = Mix(S["added"], S["changed"], 0.5);
        Rgb[] marks = [.. new[] { "cyan", "yellow", "red", "purple", "green" }.Select(k => a.Terminal.TryGetValue(k, out var c) ? c : p.Warn)];
        return
        [
            new("Default Style", 32, text, bg, 0, "Consolas", "10"),
            new("Indent guideline style", 37, p.LineDim, bg),
            new("Brace highlight style", 34, Lift(a.Accent, p.Bg3), p.Bg3, Bold),
            new("Bad brace colour", 35, S["invalid"], bg, Bold),
            new("Current line background colour", 0, text, a.LineBg),
            new("Selected text colour", 0, p.Text, a.Selection),
            new("Multi-selected text color", 0, p.Text, Mix(a.Selection, p.Bg4, 0.35)),
            new("Caret colour", 2069, a.Accent, bg),
            new("Multi-edit carets color", 0, a.Accent, bg),
            new("Edge colour", 0, p.LineDim, bg),
            new("Line number margin", 33, dim, p.Bg1),
            new("Bookmark margin", 0, dim, p.Bg1),
            new("Change History margin", 0, dim, p.Bg1),
            new("Change History modified", 0, S["changed"], S["changed"]),
            new("Change History revert modified", 0, half, half),
            new("Change History revert origin", 0, S["function"], S["function"]),
            new("Change History saved", 0, S["added"], S["added"]),
            new("Fold", 0, dim, p.Bg1),
            new("Fold active", 0, a.Accent, p.Bg1),
            new("Fold margin", 0, p.Bg1, p.Bg1),
            new("White space symbol", 0, p.Line, bg),
            new("Smart Highlighting", 29, text, p.Bg4),
            new("Find Mark Style", 31, text, Dark(p.Warn, 0.5)),
            new("Find status: Not found", 0, S["invalid"], bg),
            new("Find status: Message", 0, Lift(a.Accent, p.Bg1), bg),
            new("Find status: Search end reached", 0, S["added"], bg),
            .. marks.Select((c, i) => new Style($"Mark Style {i + 1}", 25 - i, text, Dark(c))),
            new("Find matches highlight all", 28, text, Dark(p.Warn, 0.6)),
            new("Tags match highlighting", 27, text, Dark(S["constant"], 0.6)),
            new("Tags attribute", 26, text, Dark(S["attribute"], 0.7)),
            new("Active tab focused indicator", 0, a.Accent, bg),
            new("Active tab unfocused indicator", 0, p.Line, bg),
            new("Active tab text", 0, p.Text, bg),
            new("Inactive tabs", 0, Lift(p.Text2, p.Bg1), p.Bg1),
            .. marks.Select((c, i) => new Style($"Tab color {i + 1}", 0, text, Dark(c, 0.45))),
            .. marks.Select((c, i) => new Style($"Tab color dark mode {i + 1}", 0, text, Dark(c, 0.55))),
            new("URL hovered", 0, a.Link, bg),
            new("Document map", 0, p.Bg4, bg),
            new("EOL custom color", 0, p.Line, bg),
            new("Non-printing characters custom color", 0, p.Line, bg),
            new("Global override", 0, text, bg),
        ];
    }

    private static string Row(string element, Style s, string more = "") =>
        $"<{element} name=\"{s.Name}\" styleID=\"{s.Id}\" fgColor=\"{H(s.Colour)}\" bgColor=\"{H(s.Background)}\" "
        + $"fontName=\"{s.Face}\" fontStyle=\"{s.Font}\" fontSize=\"{s.Size}\"{more} />";

    private string Xml()
    {
        List<string> lines =
        [
            "<?xml version=\"1.0\" encoding=\"UTF-8\" ?>",
            $"<!-- Theme Mania: {p.Name}. Made by Theme Mania; change the theme's palette, not this file. -->",
            "<NotepadPlus>", "    <LexerStyles>",
        ];
        foreach (var language in Languages)
        {
            lines.Add($"        <LexerType name=\"{language.Name}\" desc=\"{language.Description}\" ext=\"\">");
            foreach (string[] style in language.Styles.Split(';').Select(s => s.Split(':')))
            {
                string role = RoleOf(language.Name, style[0]), keywords = style.Length > 2 && style[2] != "" ? $" keywordClass=\"{style[2]}\"" : "";
                lines.Add("            " + Row("WordsStyle", new(style[0], int.Parse(style[1]), ColourOf(role), p.Bg0, StyleOf(role)), keywords));
            }
            lines.Add("        </LexerType>");
        }
        lines.Add("        <LexerType name=\"searchResult\" desc=\"Search result\" ext=\"\">");
        foreach (var style in new Style[]
        {
            new("Search Header", 1, Lift(a.Accent, p.Bg3), p.Bg3, Bold), new("File Header", 2, S["function"], p.Bg1, Bold),
            new("Line Number", 3, S["comment"], p.Bg0), new("Hit Word", 4, S["number"], p.Bg0, Bold),
            new("Current line background colour", 6, S["text"], a.LineBg),
        })
            lines.Add("            " + Row("WordsStyle", style));
        lines.AddRange(["        </LexerType>", "    </LexerStyles>", "    <GlobalStyles>"]);
        lines.AddRange(GlobalStyles().Select(s => "        " + Row("WidgetStyle", s)));
        lines.AddRange(["    </GlobalStyles>", "</NotepadPlus>", ""]);
        return string.Join("\r\n", lines);
    }

    /// <summary>Notepad++'s own window in dark mode with a customised tone (config.xml, GUIConfig DarkMode, colorTone 32).</summary>
    private (string Name, Rgb Colour)[] DarkMode() =>
    [
        ("customColorTop", p.Bg2),                  // dialogs and bars
        ("customColorMenuHotTrack", p.Bg4),         // the item under the mouse
        ("customColorActive", p.Bg3),               // controls
        ("customColorMain", p.Bg1),                 // the window background
        ("customColorError", Mix(S["invalid"], p.Bg0, 0.45)),
        ("customColorText", p.UiText),
        ("customColorDarkText", Lift(p.Text2, p.Bg2)),
        ("customColorDisabledText", Lift(p.TextDisabled, p.Bg2, 2.5)),
        ("customColorLinkText", Lift(a.Link, p.Bg2)),
        ("customColorEdge", p.LineDim), ("customColorHotEdge", p.Line), ("customColorDisabledEdge", Mix(p.LineDim, p.Bg1, 0.5)),
    ];

    public void Build(string build, Action<string> say)
    {
        string folder = Output.Emptied(build, "notepadpp"), file = $"Theme Mania {p.Name}.xml";
        Output.Text(Path.Combine(folder, file), Xml(), newLine: "\r\n");
        var window = DarkMode();
        Output.Json(Path.Combine(folder, "npp.json"), new JsonObject
        {
            ["name"] = p.Name, ["file"] = file,
            ["darkMode"] = new JsonObject([KeyValuePair.Create("colorTone", (JsonNode?)32),
                .. window.Select(c => KeyValuePair.Create(c.Name, (JsonNode?)(c.Colour.R + 256 * c.Colour.G + 65536 * c.Colour.B)))]),
            ["darkModeColours"] = new JsonObject(window.Select(c => KeyValuePair.Create(c.Name, (JsonNode?)c.Colour.Hex()))),
        });
        say($"Notepad++ theme at {folder} ({Languages.Length + 1} languages, {Languages.Sum(l => l.Styles.Count(c => c == ';') + 1)} styles)");
    }
}
