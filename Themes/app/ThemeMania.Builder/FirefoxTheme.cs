using System.Text.Json.Nodes;
using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Firefox theme in the theme's colours, in build\&lt;theme&gt;\firefox\:
///
///   theme\manifest.json              a static theme (WebExtension "theme" manifest)
///   theme-mania-&lt;slug&gt;.xpi          the same, packaged. NOT signed: release Firefox only loads it for one session
///                                    (about:debugging &gt; This Firefox &gt; Load Temporary Add-on); Developer Edition,
///                                    Nightly and ESR can install it with xpinstall.signatures.required = false
///   chrome\theme-mania.css           the same colours as style rules for the profile's chrome\userChrome.css
///   chrome\theme-mania-content.css   New Tab / Home page colours for chrome\userContent.css
///   user.js                          the preferences that switch those style sheets on
///   firefox.json                     facts for Setup-Theme.ps1
///
/// Release Firefox refuses unsigned add-ons, so the installed route is the style-sheet one: the Firefox part of
/// Setup-Theme.ps1 copies the two CSS files into the profile and adds one @import line to userChrome.css / userContent.css
/// and a marked block to user.js. The CSS sets the variables a static theme would set (names from Firefox's
/// browser/themes/ThemeVariableMap.sys.mjs and toolkit LightweightThemeConsumer.sys.mjs, read 29 Dec 2026; the older
/// names are set too), and a few direct rules as a net for when a name changes.
/// </summary>
public sealed class FirefoxTheme(Palette p) : IStep
{
    private const string Start = "// >>> Theme Mania (written by Setup-Theme.ps1; replaced when you switch theme)", End = "// <<< Theme Mania";

    private readonly AppColours a = new(p);

    private OrderedDictionary<string, Rgb> Colours() => new()
    {
        ["frame"] = p.TitleBg, ["frame_inactive"] = p.TitleBgInactive,
        ["tab_background_text"] = Lift(p.Text2, p.TitleBg, 4.5),
        ["toolbar"] = p.Bg1, ["toolbar_text"] = p.UiText, ["bookmark_text"] = p.UiText,
        ["tab_selected"] = p.Bg1, ["tab_text"] = Lift(p.TitleText, p.Bg1, 4.5), ["tab_line"] = a.Accent, ["tab_loading"] = a.Accent,
        ["tab_background_separator"] = p.LineDim,
        ["toolbar_field"] = p.Bg0, ["toolbar_field_text"] = p.UiText, ["toolbar_field_border"] = p.LineDim,
        ["toolbar_field_focus"] = p.Bg0, ["toolbar_field_text_focus"] = p.Text, ["toolbar_field_border_focus"] = a.Accent,
        ["toolbar_field_highlight"] = p.SkinSelection, ["toolbar_field_highlight_text"] = a.SelText,
        ["popup"] = p.Bg2, ["popup_text"] = p.UiText, ["popup_border"] = p.LineDim,
        ["popup_highlight"] = p.SkinSelection, ["popup_highlight_text"] = a.SelText,
        ["sidebar"] = p.Bg1, ["sidebar_text"] = p.UiText, ["sidebar_border"] = p.LineDim,
        ["sidebar_highlight"] = p.SkinSelection, ["sidebar_highlight_text"] = a.SelText,
        ["ntp_background"] = p.Bg0, ["ntp_card_background"] = p.Bg2, ["ntp_text"] = p.UiText,
        ["icons"] = Lift(p.GreenHi, p.Bg1, 4.5), ["icons_attention"] = p.Warn,
        ["button_background_hover"] = p.Bg3, ["button_background_active"] = p.Bg4,
        ["toolbar_top_separator"] = p.LineDim, ["toolbar_bottom_separator"] = p.LineDim, ["toolbar_vertical_separator"] = p.LineDim,
        
    };

    private static readonly (string Text, string Background)[] Pairs =
    [
        ("tab_background_text", "frame"), ("toolbar_text", "toolbar"), ("tab_text", "tab_selected"),
        ("toolbar_field_text", "toolbar_field"), ("popup_text", "popup"), ("popup_highlight_text", "popup_highlight"),
        ("sidebar_text", "sidebar"), ("ntp_text", "ntp_background"), ("ntp_text", "ntp_card_background"), ("icons", "toolbar"),
    ];

    /// <summary>Theme key, and the variables Firefox's own theme code sets on :root (current name first, then older names).</summary>
    private static readonly (string Key, string[] Names)[] Variables =
    [
        ("frame", ["--lwt-accent-color"]), ("frame_inactive", ["--lwt-accent-color-inactive"]),
        ("tab_background_text", ["--lwt-text-color"]),
        ("toolbar", ["--toolbar-background-color", "--toolbar-bgcolor"]),
        ("toolbar_text", ["--toolbar-text-color", "--toolbar-color"]),
        ("tab_selected", ["--tab-background-color-selected", "--tab-selected-bgcolor"]),
        ("tab_text", ["--tab-text-color-selected", "--tab-selected-textcolor"]),
        ("tab_line", ["--lwt-tab-line-color"]), ("tab_loading", ["--tab-icon-fill-loading", "--tab-loading-fill"]),
        ("tab_background_separator", ["--lwt-background-tab-separator-color"]),
        ("toolbar_field", ["--toolbar-field-background-color"]),
        ("toolbar_field_text", ["--toolbar-field-text-color", "--toolbar-field-color"]),
        ("toolbar_field_border", ["--toolbar-field-border-color"]),
        ("toolbar_field_focus", ["--toolbar-field-background-color-focus", "--toolbar-field-focus-background-color"]),
        ("toolbar_field_text_focus", ["--toolbar-field-text-color-focus", "--toolbar-field-focus-color"]),
        ("toolbar_field_border_focus", ["--toolbar-field-border-color-focus", "--toolbar-field-focus-border-color"]),
        ("toolbar_field_highlight", ["--lwt-toolbar-field-highlight"]),
        ("toolbar_field_highlight_text", ["--lwt-toolbar-field-highlight-text"]),
        ("popup", ["--panel-background-color", "--arrowpanel-background"]),
        ("popup_text", ["--panel-text-color", "--arrowpanel-color"]),
        ("popup_border", ["--panel-border-color", "--arrowpanel-border-color"]),
        ("popup_highlight", ["--urlbarview-background-color-selected", "--urlbarView-highlight-background"]),
        ("popup_highlight_text", ["--urlbarview-text-color-selected", "--urlbarView-highlight-color"]),
        ("sidebar", ["--sidebar-background-color"]), ("sidebar_text", ["--sidebar-text-color"]),
        ("sidebar_border", ["--sidebar-border-color"]),
        ("ntp_background", ["--newtab-background-color", "--tabpanel-background-color"]),
        ("ntp_card_background", ["--newtab-background-color-secondary"]), ("ntp_text", ["--newtab-text-primary-color"]),
        ("icons", ["--toolbarbutton-icon-fill"]), ("icons_attention", ["--toolbarbutton-icon-fill-attention"]),
        ("button_background_hover", ["--toolbarbutton-background-color-hover", "--toolbarbutton-hover-background"]),
        ("button_background_active", ["--toolbarbutton-background-color-active", "--toolbarbutton-active-background"]),
        ("toolbar_top_separator", ["--tabs-navbar-separator-color"]),
        ("toolbar_bottom_separator", ["--chrome-content-separator-color"]),
        ("toolbar_vertical_separator", ["--toolbarseparator-color"]),
        
    ];

    private static readonly (string Name, JsonNode Value)[] Preferences =
    [
        // Firefox only reads userChrome.css / userContent.css when this is on (off by default)
        ("toolkit.legacyUserProfileCustomizations.stylesheets", true),
        // Firefox's own window uses its dark colours (0 = dark). Without it, a light Firefox theme borrows Windows'
        // standard colours for its own text boxes, and the skin has made those light text on dark.
        ("browser.theme.toolbar-theme", 0),
        // Web pages get Firefox's fixed stand-in colours for every Windows system colour (fields and buttons already
        // do; this adds selection and link colours), so the skin's dark Windows colours never reach a light page.
        ("ui.use_standins_for_native_colors", true),
    ];

    private static string Css(Rgb c) => c.Hex().ToLowerInvariant();

    private static string Lines(IEnumerable<string> lines) => string.Join("\n", lines);

    private string UserChrome(IReadOnlyDictionary<string, string> k) => Lines(
        [
            $"/* Theme Mania: {p.Name} colours for Firefox's own window (tabs, toolbars, address bar, menus, side bar).",
            "   Written by Setup-Theme.ps1 and replaced when you switch theme. userChrome.css beside this file loads it",
            "   with one @import line; delete that line to turn it off. */",
            "",
            ":root {",
            .. Variables.SelectMany(v => v.Names, (v, name) => $"  {name}: {k[v.Key]} !important;"),
            "  color-scheme: dark !important;",
            "}",
            "",
            "/* A net for the main surfaces, should a variable name above change in a later Firefox. */",
            $"#navigator-toolbox {{ background-color: {k["frame"]} !important; color: {k["tab_background_text"]} !important; }}",
            $"#navigator-toolbox:-moz-window-inactive {{ background-color: {k["frame_inactive"]} !important; }}",
            $"#nav-bar, #PersonalToolbar, findbar {{ background-color: {k["toolbar"]} !important; color: {k["toolbar_text"]} !important; }}",
            $".tab-background:is([selected], [multiselected]) {{ background-color: {k["tab_selected"]} !important; outline-color: {k["tab_line"]} !important; }}",
            $".tabbrowser-tab:is([selected], [visuallyselected]) .tab-label {{ color: {k["tab_text"]} !important; }}",
            $".urlbar-background, #urlbar-background, #searchbar {{ background-color: {k["toolbar_field"]} !important; border-color: {k["toolbar_field_border"]} !important; }}",
            $"#urlbar:is([focused], [open]) > .urlbar-background, #urlbar[focused] > #urlbar-background {{ border-color: {k["toolbar_field_border_focus"]} !important; }}",
            $".urlbar-input, #urlbar-input, .searchbar-textbox {{ color: {k["toolbar_field_text"]} !important; }}",
            $"#sidebar-box, #sidebar-main, #sidebar-header {{ background-color: {k["sidebar"]} !important; color: {k["sidebar_text"]} !important; }}",
            $"menupopup, panel {{ --panel-background: {k["popup"]} !important; --panel-color: {k["popup_text"]} !important; --panel-border-color: {k["popup_border"]} !important; }}",
            $"::selection {{ background-color: {k["toolbar_field_highlight"]}; color: {k["toolbar_field_highlight_text"]}; }}",
            "",
        ]);

    private string UserContent(IReadOnlyDictionary<string, string> k) => Lines(
        [
            $"/* Theme Mania: {p.Name} colours for Firefox's New Tab and Home pages. Web sites are not touched.",
            "   Written by Setup-Theme.ps1; userContent.css beside this file loads it with one @import line. */",
            "",
            "@-moz-document url(\"about:newtab\"), url(\"about:home\"), url(\"about:privatebrowsing\") {",
            "  :root, body {",
            $"    --newtab-background-color: {k["ntp_background"]} !important;",
            $"    --newtab-background-color-secondary: {k["ntp_card_background"]} !important;",
            $"    --newtab-text-primary-color: {k["ntp_text"]} !important;",
            $"    --newtab-primary-action-background: {Css(a.Accent)} !important;",
            $"    --newtab-primary-element-text-color: {Css(a.AccentText)} !important;",
            "  }",
            "}",
            "",
        ]);

    private static string UserJs() => Lines([Start, .. Preferences.Select(f => $"user_pref(\"{f.Name}\", {f.Value.ToJsonString()});"), End, ""]);

    public void Build(string build, Action<string> say)
    {
        string folder = Output.Emptied(build, "firefox"), theme = Path.Combine(folder, "theme"), chrome = Path.Combine(folder, "chrome");
        Directory.CreateDirectory(theme);
        Directory.CreateDirectory(chrome);
        var colours = Colours();
        var css = colours.ToDictionary(c => c.Key, c => Css(c.Value));
        string addOn = $"theme-mania-{p.Slug}@theme-mania.local", xpi = $"theme-mania-{p.Slug}.xpi";
        Output.Json(Path.Combine(theme, "manifest.json"), new JsonObject
        {
            ["manifest_version"] = 2,
            ["name"] = $"{p.Name} (Theme Mania)",
            ["version"] = "1.0",
            ["description"] = p.AppDescription,
            ["author"] = p.Author,
            ["browser_specific_settings"] = new JsonObject { ["gecko"] = new JsonObject { ["id"] = addOn } },
            ["theme"] = new JsonObject
            {
                ["colors"] = new JsonObject(colours.Select(c => KeyValuePair.Create(c.Key, (JsonNode?)Css(c.Value)))),
                ["properties"] = new JsonObject { ["color_scheme"] = "dark", ["content_color_scheme"] = "auto" },
            },
        });
        Output.Zip(Path.Combine(folder, xpi), Output.Files(theme));
        Output.Text(Path.Combine(chrome, "theme-mania.css"), UserChrome(css), newLine: "\n");
        Output.Text(Path.Combine(chrome, "theme-mania-content.css"), UserContent(css), newLine: "\n");
        Output.Text(Path.Combine(folder, "user.js"), UserJs(), newLine: "\n");
        Output.Json(Path.Combine(folder, "firefox.json"), new JsonObject
        {
            ["name"] = p.Name, ["slug"] = p.Slug, ["addonId"] = addOn, ["xpi"] = xpi,
            ["chromeCss"] = "theme-mania.css", ["contentCss"] = "theme-mania-content.css",
            ["prefs"] = new JsonArray([.. Preferences.Select(f => new JsonArray(f.Name, f.Value.DeepClone()))]),
            ["blockStart"] = Start, ["blockEnd"] = End,
        });
        foreach (var (text, background) in Pairs)
            if (Contrast(colours[text], colours[background]) is < 4.5 and var r)
                say(FormattableString.Invariant($"WARNING: Firefox {text} on {background} is only {r:F1}:1"));
        say($"Firefox theme at {folder}");
    }
}
