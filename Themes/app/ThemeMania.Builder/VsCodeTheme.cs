using System.Text.Json.Nodes;
using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Visual Studio Code colour theme in the theme's colours, in build\&lt;theme&gt;\vscode\:
///
///   theme-mania-&lt;slug&gt;\              the extension folder: package.json + themes\&lt;slug&gt;-color-theme.json
///   theme-mania-&lt;slug&gt;-1.0.0.vsix    the same as a package (Extensions &gt; ... &gt; Install from VSIX), for by-hand use
///   vscode.json                      facts for Setup-Theme.ps1 (extension id, folder name, the theme's label)
///
/// Workbench colours come from the skin's surfaces; code colours from <see cref="AppColours"/> (the theme's accents, every
/// one checked for contrast on the editor background). Works the same in VS Code Insiders and VSCodium.
/// </summary>
public sealed class VsCodeTheme(Palette p) : IStep
{
    private const string Publisher = "theme-mania", Version = "1.0.0";

    private readonly AppColours a = new(p);
    private string Extension => $"theme-mania-{p.Slug}";
    private string Label => $"Theme Mania {p.Name}";
    private IReadOnlyDictionary<string, Rgb> S => a.Syntax;

    private static string H(Rgb c, int? alpha = null) => c.Hex(alpha);

    private OrderedDictionary<string, string> Workbench()
    {
        Rgb dim = a.Dim, err = S["invalid"], warn = Lift(p.Warn, p.Bg0, 4.5), ok = S["added"], selection = p.SkinSelection;
        var colours = new OrderedDictionary<string, string>
        {
            ["focusBorder"] = H(a.Accent, 0xB0), ["foreground"] = H(p.UiText), ["disabledForeground"] = H(Lift(p.TextDisabled, p.Bg1, 3.0)),
            ["descriptionForeground"] = H(dim), ["errorForeground"] = H(err), ["icon.foreground"] = H(p.UiText),
            ["selection.background"] = H(selection), ["widget.shadow"] = "#00000080", ["sash.hoverBorder"] = H(a.Accent),
            ["textLink.foreground"] = H(a.Link), ["textLink.activeForeground"] = H(Lift(a.Link, p.Bg0, 7.0)),
            ["textPreformat.foreground"] = H(S["string"]), ["textBlockQuote.background"] = H(p.Bg2), ["textBlockQuote.border"] = H(p.Line),
            ["textCodeBlock.background"] = H(p.Bg2), ["textSeparator.foreground"] = H(p.LineDim),
            // window
            ["titleBar.activeBackground"] = H(p.TitleBg), ["titleBar.activeForeground"] = H(p.TitleText),
            ["titleBar.inactiveBackground"] = H(p.TitleBgInactive),
            ["titleBar.inactiveForeground"] = H(Lift(p.TitleTextInactive, p.TitleBgInactive, 4.5)),
            ["titleBar.border"] = H(p.LineDim), ["window.activeBorder"] = H(p.Line), ["window.inactiveBorder"] = H(p.LineDim),
            ["menubar.selectionBackground"] = H(p.Bg4), ["menubar.selectionForeground"] = H(p.Text),
            ["menu.background"] = H(p.Bg2), ["menu.foreground"] = H(p.UiText), ["menu.selectionBackground"] = H(selection),
            ["menu.selectionForeground"] = H(a.SelText), ["menu.separatorBackground"] = H(p.LineDim), ["menu.border"] = H(p.LineDim),
            ["commandCenter.background"] = H(p.Bg1), ["commandCenter.foreground"] = H(p.UiText), ["commandCenter.border"] = H(p.LineDim),
            ["commandCenter.activeBackground"] = H(p.Bg3),
            // activity bar, side bar
            ["activityBar.background"] = H(p.Bg0), ["activityBar.foreground"] = H(a.Accent), ["activityBar.inactiveForeground"] = H(dim),
            ["activityBar.border"] = H(p.LineDim), ["activityBar.activeBorder"] = H(a.Accent),
            ["activityBarBadge.background"] = H(p.Green), ["activityBarBadge.foreground"] = H(a.AccentText),
            ["activityBarTop.foreground"] = H(a.Accent), ["activityBarTop.inactiveForeground"] = H(dim),
            ["activityBarTop.activeBorder"] = H(a.Accent),
            ["sideBar.background"] = H(p.Bg1), ["sideBar.foreground"] = H(p.UiText), ["sideBar.border"] = H(p.LineDim),
            ["sideBarTitle.foreground"] = H(p.Text), ["sideBarSectionHeader.background"] = H(p.Bg2),
            ["sideBarSectionHeader.foreground"] = H(p.Text), ["sideBarSectionHeader.border"] = H(p.LineDim),
            // lists and trees
            ["list.activeSelectionBackground"] = H(selection), ["list.activeSelectionForeground"] = H(a.SelText),
            ["list.activeSelectionIconForeground"] = H(a.SelText),
            ["list.inactiveSelectionBackground"] = H(p.Bg3), ["list.inactiveSelectionForeground"] = H(p.Text),
            ["list.hoverBackground"] = H(p.Bg2), ["list.hoverForeground"] = H(p.Text), ["list.focusOutline"] = H(a.Accent, 0xB0),
            ["list.highlightForeground"] = H(Lift(a.Accent, p.Bg3, 4.5)), ["list.errorForeground"] = H(err),
            ["list.warningForeground"] = H(warn), ["list.dropBackground"] = H(selection, 0x80),
            ["tree.indentGuidesStroke"] = H(p.LineDim), ["tree.inactiveIndentGuidesStroke"] = H(p.LineDim, 0x80),
            // tabs and editor groups
            ["editorGroupHeader.tabsBackground"] = H(p.Bg1), ["editorGroupHeader.tabsBorder"] = H(p.LineDim),
            ["editorGroupHeader.noTabsBackground"] = H(p.Bg1), ["editorGroup.border"] = H(p.LineDim),
            ["editorGroup.dropBackground"] = H(selection, 0x60),
            ["tab.activeBackground"] = H(p.Bg0), ["tab.activeForeground"] = H(p.Text), ["tab.activeBorderTop"] = H(a.Accent),
            ["tab.inactiveBackground"] = H(p.Bg1), ["tab.inactiveForeground"] = H(dim), ["tab.border"] = H(p.LineDim),
            ["tab.hoverBackground"] = H(p.Bg2), ["tab.unfocusedActiveBorderTop"] = H(p.Line),
            ["tab.unfocusedActiveForeground"] = H(p.UiText), ["tab.unfocusedInactiveForeground"] = H(dim),
            ["tab.activeModifiedBorder"] = H(warn), ["tab.inactiveModifiedBorder"] = H(warn, 0x80),
            ["breadcrumb.background"] = H(p.Bg0), ["breadcrumb.foreground"] = H(dim), ["breadcrumb.focusForeground"] = H(p.Text),
            ["breadcrumb.activeSelectionForeground"] = H(p.Text), ["breadcrumbPicker.background"] = H(p.Bg2),
            // editor
            ["editor.background"] = H(p.Bg0), ["editor.foreground"] = H(S["text"]),
            ["editorLineNumber.foreground"] = H(Lift(Mix(p.Text2, p.Bg0, 0.45), p.Bg0, 3.0)),
            ["editorLineNumber.activeForeground"] = H(a.Accent),
            ["editorCursor.foreground"] = H(a.Accent), ["editorCursor.background"] = H(p.Bg0),
            ["editor.selectionBackground"] = H(a.Selection), ["editor.inactiveSelectionBackground"] = H(a.Selection, 0x90),
            ["editor.selectionHighlightBackground"] = H(a.Selection, 0x70),
            ["editor.wordHighlightBackground"] = H(p.Bg4, 0x90), ["editor.wordHighlightStrongBackground"] = H(p.Bg4, 0xD0),
            ["editor.findMatchBackground"] = H(p.Warn, 0x70), ["editor.findMatchHighlightBackground"] = H(p.Warn, 0x38),
            ["editor.findMatchBorder"] = H(p.Warn), ["editor.findRangeHighlightBackground"] = H(p.Bg3, 0x60),
            ["editor.hoverHighlightBackground"] = H(p.Bg4, 0x70), ["editor.lineHighlightBackground"] = H(a.LineBg),
            ["editor.lineHighlightBorder"] = "#00000000", ["editor.rangeHighlightBackground"] = H(p.Bg3, 0x50),
            ["editorLink.activeForeground"] = H(a.Link), ["editorWhitespace.foreground"] = H(p.LineDim),
            ["editorIndentGuide.background1"] = H(p.LineDim, 0x90), ["editorIndentGuide.activeBackground1"] = H(p.Line),
            ["editorRuler.foreground"] = H(p.LineDim), ["editorCodeLens.foreground"] = H(S["comment"]),
            ["editorBracketMatch.background"] = H(p.Bg4, 0x80), ["editorBracketMatch.border"] = H(a.Accent, 0xB0),
            ["editorBracketHighlight.foreground1"] = H(S["attribute"]), ["editorBracketHighlight.foreground2"] = H(S["constant"]),
            ["editorBracketHighlight.foreground3"] = H(S["function"]),
            ["editorBracketHighlight.unexpectedBracket.foreground"] = H(err),
            ["editorOverviewRuler.border"] = H(p.LineDim), ["editorOverviewRuler.findMatchForeground"] = H(p.Warn, 0xA0),
            ["editorOverviewRuler.errorForeground"] = H(err), ["editorOverviewRuler.warningForeground"] = H(warn),
            ["editorOverviewRuler.addedForeground"] = H(ok, 0xA0), ["editorOverviewRuler.modifiedForeground"] = H(S["changed"], 0xA0),
            ["editorOverviewRuler.deletedForeground"] = H(err, 0xA0),
            ["editorError.foreground"] = H(err), ["editorWarning.foreground"] = H(warn), ["editorInfo.foreground"] = H(S["function"]),
            ["editorHint.foreground"] = H(dim),
            ["editorGutter.background"] = H(p.Bg0), ["editorGutter.addedBackground"] = H(ok), ["editorGutter.modifiedBackground"] = H(S["changed"]),
            ["editorGutter.deletedBackground"] = H(err), ["editorGutter.foldingControlForeground"] = H(dim),
            ["editorWidget.background"] = H(p.Bg2), ["editorWidget.foreground"] = H(p.UiText), ["editorWidget.border"] = H(p.Line),
            ["editorSuggestWidget.background"] = H(p.Bg2), ["editorSuggestWidget.border"] = H(p.Line),
            ["editorSuggestWidget.foreground"] = H(p.UiText), ["editorSuggestWidget.selectedBackground"] = H(selection),
            ["editorSuggestWidget.selectedForeground"] = H(a.SelText),
            ["editorSuggestWidget.highlightForeground"] = H(Lift(a.Accent, p.Bg2, 4.5)),
            ["editorHoverWidget.background"] = H(p.Bg2), ["editorHoverWidget.border"] = H(p.Line),
            ["editorStickyScroll.background"] = H(p.Bg0), ["editorStickyScrollHover.background"] = H(p.Bg2),
            ["editorInlayHint.background"] = H(p.Bg2), ["editorInlayHint.foreground"] = H(dim),
            ["diffEditor.insertedTextBackground"] = H(ok, 0x30), ["diffEditor.removedTextBackground"] = H(err, 0x30),
            ["diffEditor.insertedLineBackground"] = H(ok, 0x18), ["diffEditor.removedLineBackground"] = H(err, 0x18),
            ["peekView.border"] = H(a.Accent), ["peekViewEditor.background"] = H(p.Bg1), ["peekViewResult.background"] = H(p.Bg2),
            ["peekViewTitle.background"] = H(p.Bg2), ["peekViewTitleLabel.foreground"] = H(p.Text),
            ["peekViewTitleDescription.foreground"] = H(dim), ["peekViewEditor.matchHighlightBackground"] = H(p.Warn, 0x50),
            ["peekViewResult.matchHighlightBackground"] = H(p.Warn, 0x50), ["peekViewResult.selectionBackground"] = H(selection),
            ["peekViewResult.selectionForeground"] = H(a.SelText),
            ["minimap.background"] = H(p.Bg0), ["minimapSlider.background"] = H(p.ScrollThumb, 0x40),
            ["minimapSlider.hoverBackground"] = H(p.ScrollThumb, 0x70), ["minimapSlider.activeBackground"] = H(p.ScrollThumb, 0x90),
            // panel, terminal
            ["panel.background"] = H(p.Bg0), ["panel.border"] = H(p.LineDim), ["panelTitle.activeForeground"] = H(p.Text),
            ["panelTitle.activeBorder"] = H(a.Accent), ["panelTitle.inactiveForeground"] = H(dim),
            ["panelSectionHeader.background"] = H(p.Bg2),
            ["terminal.background"] = H(p.Bg0), ["terminal.foreground"] = H(p.UiText), ["terminalCursor.foreground"] = H(a.Accent),
            ["terminal.selectionBackground"] = H(a.Selection),
        };
        // VS Code says magenta where Windows Terminal says purple
        foreach (var (name, colour) in a.Terminal)
            if (name is not ("selectionBackground" or "purple" or "brightPurple"))
                colours[$"terminal.ansi{char.ToUpperInvariant(name[0])}{name[1..]}"] = H(colour);
        colours["terminal.ansiBlack"] = H(p.Bg0);
        colours["terminal.ansiBrightWhite"] = H(p.Text);
        if (a.Terminal.TryGetValue("purple", out var purple) && a.Terminal.TryGetValue("brightPurple", out var brightPurple))
        {
            colours["terminal.ansiMagenta"] = H(purple);
            colours["terminal.ansiBrightMagenta"] = H(brightPurple);
        }
        foreach (var (name, colour) in new OrderedDictionary<string, string>
        {
            // status bar
            ["statusBar.background"] = H(p.Bg2), ["statusBar.foreground"] = H(p.UiText), ["statusBar.border"] = H(p.LineDim),
            ["statusBar.noFolderBackground"] = H(p.Bg2), ["statusBar.noFolderForeground"] = H(p.UiText),
            ["statusBar.debuggingBackground"] = H(p.Warn), ["statusBar.debuggingForeground"] = H(new Rgb(20, 16, 8)),
            ["statusBarItem.hoverBackground"] = H(p.Bg4), ["statusBarItem.activeBackground"] = H(p.Bg4),
            ["statusBarItem.remoteBackground"] = H(p.Green), ["statusBarItem.remoteForeground"] = H(a.AccentText),
            ["statusBarItem.prominentBackground"] = H(p.Bg4), ["statusBarItem.errorBackground"] = H(Mix(err, p.Bg0, 0.45)),
            ["statusBarItem.errorForeground"] = H(p.Text),
            // inputs, buttons, drop-downs
            ["input.background"] = H(p.Bg0), ["input.foreground"] = H(p.Text), ["input.border"] = H(p.LineDim),
            ["input.placeholderForeground"] = H(Lift(p.Text2, p.Bg0, 4.5), 0xC0), ["inputOption.activeBackground"] = H(selection),
            ["inputOption.activeBorder"] = H(a.Accent), ["inputOption.activeForeground"] = H(a.SelText),
            ["inputValidation.errorBackground"] = H(Mix(err, p.Bg0, 0.75)), ["inputValidation.errorBorder"] = H(err),
            ["inputValidation.warningBackground"] = H(Mix(p.Warn, p.Bg0, 0.75)), ["inputValidation.warningBorder"] = H(warn),
            ["inputValidation.infoBackground"] = H(p.Bg2), ["inputValidation.infoBorder"] = H(p.Line),
            ["dropdown.background"] = H(p.Bg2), ["dropdown.foreground"] = H(p.UiText), ["dropdown.border"] = H(p.LineDim),
            ["button.background"] = H(p.Green), ["button.foreground"] = H(a.AccentText),
            ["button.hoverBackground"] = H(Mix(p.Green, Rgb.White, 0.15)),
            ["button.secondaryBackground"] = H(p.Bg4), ["button.secondaryForeground"] = H(p.Text),
            ["button.secondaryHoverBackground"] = H(Mix(p.Bg4, p.Line, 0.4)),
            ["checkbox.background"] = H(p.Bg0), ["checkbox.border"] = H(p.Line), ["checkbox.foreground"] = H(p.Text),
            ["badge.background"] = H(p.Bg4), ["badge.foreground"] = H(p.Text), ["progressBar.background"] = H(a.Accent),
            ["scrollbar.shadow"] = "#00000060", ["scrollbarSlider.background"] = H(p.ScrollThumb, 0x60),
            ["scrollbarSlider.hoverBackground"] = H(p.ScrollThumb, 0xA0), ["scrollbarSlider.activeBackground"] = H(p.ScrollThumb, 0xD0),
            // quick pick, notifications, settings
            ["quickInput.background"] = H(p.Bg2), ["quickInput.foreground"] = H(p.UiText), ["quickInputTitle.background"] = H(p.Bg3),
            ["quickInputList.focusBackground"] = H(selection), ["quickInputList.focusForeground"] = H(a.SelText),
            ["quickInputList.focusIconForeground"] = H(a.SelText), ["pickerGroup.border"] = H(p.LineDim),
            ["pickerGroup.foreground"] = H(Lift(a.Accent, p.Bg2, 4.5)),
            ["notifications.background"] = H(p.Bg2), ["notifications.foreground"] = H(p.UiText), ["notifications.border"] = H(p.LineDim),
            ["notificationCenterHeader.background"] = H(p.Bg3), ["notificationToast.border"] = H(p.Line),
            ["notificationLink.foreground"] = H(Lift(a.Link, p.Bg2, 4.5)),
            ["notificationsErrorIcon.foreground"] = H(err), ["notificationsWarningIcon.foreground"] = H(warn),
            ["notificationsInfoIcon.foreground"] = H(S["function"]),
            ["settings.headerForeground"] = H(p.Text), ["settings.modifiedItemIndicator"] = H(a.Accent),
            ["settings.focusedRowBackground"] = H(p.Bg2, 0x80), ["keybindingLabel.foreground"] = H(p.UiText),
            ["keybindingLabel.background"] = H(p.Bg3, 0x80), ["keybindingLabel.border"] = H(p.LineDim),
            ["welcomePage.tileBackground"] = H(p.Bg2), ["welcomePage.tileHoverBackground"] = H(p.Bg3),
            ["walkThrough.embeddedEditorBackground"] = H(p.Bg1),
            // source control, debugging, charts
            ["gitDecoration.addedResourceForeground"] = H(ok), ["gitDecoration.modifiedResourceForeground"] = H(S["changed"]),
            ["gitDecoration.deletedResourceForeground"] = H(err), ["gitDecoration.untrackedResourceForeground"] = H(ok),
            ["gitDecoration.ignoredResourceForeground"] = H(Lift(p.TextDisabled, p.Bg1, 3.0)),
            ["gitDecoration.conflictingResourceForeground"] = H(S["constant"]),
            ["debugToolBar.background"] = H(p.Bg2), ["debugToolBar.border"] = H(p.Line),
            ["editor.stackFrameHighlightBackground"] = H(p.Warn, 0x30), ["editor.focusedStackFrameHighlightBackground"] = H(ok, 0x30),
            ["charts.foreground"] = H(p.UiText), ["charts.lines"] = H(p.Line), ["charts.red"] = H(err), ["charts.green"] = H(ok),
            ["charts.yellow"] = H(warn), ["charts.blue"] = H(S["function"]), ["charts.purple"] = H(S["constant"]),
            ["charts.orange"] = H(S["number"]),
        }) colours[name] = colour;
        return colours;
    }

    private static JsonObject Rule(string name, string[] scopes, Rgb colour, string? style = null)
    {
        var settings = new JsonObject { ["foreground"] = H(colour) };
        if (style != null) settings["fontStyle"] = style;
        return new JsonObject { ["name"] = name, ["scope"] = new JsonArray([.. scopes]), ["settings"] = settings };
    }

    private JsonArray Tokens() =>
    [
        Rule("Comments", ["comment", "punctuation.definition.comment", "string.comment"], S["comment"], "italic"),
        Rule("Keywords", ["keyword", "storage", "storage.type", "storage.modifier", "keyword.control",
                          "keyword.operator.new", "keyword.operator.expression", "keyword.operator.logical.python",
                          "keyword.other"], S["keyword"], ""),
        Rule("Operators and punctuation", ["keyword.operator", "punctuation", "meta.brace", "punctuation.separator",
                                           "punctuation.terminator"], S["punctuation"]),
        Rule("Strings", ["string", "punctuation.definition.string", "string.quoted", "markup.inline.raw",
                         "markup.fenced_code.block"], S["string"]),
        Rule("Escapes and regular expressions", ["constant.character.escape", "string.regexp", "constant.other.placeholder",
                                                 "punctuation.definition.template-expression"], S["escape"]),
        Rule("Numbers", ["constant.numeric", "keyword.other.unit"], S["number"]),
        Rule("Constants", ["constant.language", "constant.other", "support.constant", "variable.other.constant",
                           "variable.language", "constant.character"], S["constant"]),
        Rule("Functions", ["entity.name.function", "support.function", "meta.function-call", "entity.name.command",
                           "variable.function"], S["function"]),
        Rule("Types and classes", ["entity.name.type", "entity.name.class", "support.type", "support.class",
                                   "entity.other.inherited-class", "entity.name.namespace", "storage.type.primitive",
                                   "storage.type.built-in"], S["type"]),
        Rule("Variables", ["variable", "variable.other", "meta.definition.variable", "variable.other.readwrite"], S["text"]),
        Rule("Parameters", ["variable.parameter"], S["text"], "italic"),
        Rule("Properties", ["variable.other.property", "variable.other.object.property", "meta.object-literal.key",
                            "support.type.property-name", "entity.name.tag.yaml", "support.type.property-name.json"],
             S["attribute"]),
        Rule("Tags", ["entity.name.tag", "punctuation.definition.tag", "meta.tag.sgml"], S["tag"]),
        Rule("Attributes", ["entity.other.attribute-name"], S["attribute"]),
        Rule("Decorators and annotations", ["meta.decorator", "entity.name.function.decorator", "punctuation.decorator",
                                            "storage.type.annotation", "meta.preprocessor", "keyword.control.directive"],
             S["constant"]),
        Rule("CSS selectors", ["entity.other.attribute-name.class.css", "entity.other.attribute-name.id.css",
                               "entity.other.attribute-name.pseudo-class.css", "entity.other.attribute-name.pseudo-element.css"],
             S["type"]),
        Rule("CSS values", ["support.constant.property-value", "support.constant.color", "constant.other.color"], S["number"]),
        Rule("Headings", ["markup.heading", "entity.name.section", "markup.heading punctuation.definition.heading"],
             S["keyword"], "bold"),
        Rule("Bold", ["markup.bold"], S["attribute"], "bold"),
        Rule("Italic", ["markup.italic"], S["constant"], "italic"),
        Rule("Links", ["markup.underline.link", "string.other.link", "meta.link"], a.Link),
        Rule("Lists and quotes", ["markup.list punctuation.definition.list", "markup.quote"], S["type"]),
        Rule("Added", ["markup.inserted", "meta.diff.header.to-file", "punctuation.definition.inserted"], S["added"]),
        Rule("Removed", ["markup.deleted", "meta.diff.header.from-file", "punctuation.definition.deleted"], S["removed"]),
        Rule("Changed", ["markup.changed", "meta.diff.range", "meta.diff.header"], S["changed"]),
        Rule("Invalid", ["invalid", "invalid.illegal"], S["invalid"]),
        Rule("Deprecated", ["invalid.deprecated"], S["invalid"], "strikethrough"),
    ];

    private JsonObject SemanticTokens() => new()
    {
        ["namespace"] = H(S["type"]), ["class"] = H(S["type"]), ["enum"] = H(S["type"]), ["interface"] = H(S["type"]),
        ["struct"] = H(S["type"]), ["typeParameter"] = H(S["type"]), ["type"] = H(S["type"]),
        ["function"] = H(S["function"]), ["method"] = H(S["function"]), ["macro"] = H(S["constant"]),
        ["decorator"] = H(S["constant"]), ["enumMember"] = H(S["constant"]), ["variable.readonly"] = H(S["constant"]),
        ["variable.defaultLibrary"] = H(S["constant"]), ["property"] = H(S["attribute"]), ["parameter"] = H(S["text"]),
        ["variable"] = H(S["text"]), ["keyword"] = H(S["keyword"]), ["number"] = H(S["number"]), ["string"] = H(S["string"]),
        ["comment"] = H(S["comment"]), ["regexp"] = H(S["escape"]), ["operator"] = H(S["punctuation"])
    };

    private static string XmlSafe(string s) => s.Replace("&", "and").Replace("<", "").Replace(">", "");

    private byte[] Manifest(string description) => Output.Utf8($"""
        <?xml version="1.0" encoding="utf-8"?>
        <PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
          <Metadata>
            <Identity Language="en-US" Id="{Extension}" Version="{Version}" Publisher="{Publisher}"/>
            <DisplayName>{Label}</DisplayName>
            <Description xml:space="preserve">{description}</Description>
            <Categories>Themes</Categories>
            <Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.60.0"/></Properties>
          </Metadata>
          <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
          <Dependencies/>
          <Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
        </PackageManifest>

        """.ReplaceLineEndings("\n"));

    private const string ContentTypes = """<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension=".json" ContentType="application/json"/><Default Extension=".vsixmanifest" ContentType="text/xml"/></Types>""";

    public void Build(string build, Action<string> say)
    {
        string folder = Output.Emptied(build, "vscode"), extension = Path.Combine(folder, Extension);
        Directory.CreateDirectory(Path.Combine(extension, "themes"));
        string themeFile = $"themes/{p.Slug}-color-theme.json", description = XmlSafe(p.AppDescription);
        Output.Json(Path.Combine(extension, "package.json"), new JsonObject
        {
            ["name"] = Extension, ["displayName"] = Label, ["version"] = Version, ["publisher"] = Publisher,
            ["description"] = description,
            ["author"] = new JsonObject { ["name"] = p.Author }, ["license"] = "UNLICENSED",
            ["engines"] = new JsonObject { ["vscode"] = "^1.60.0" }, ["categories"] = new JsonArray("Themes"),
            ["keywords"] = new JsonArray("theme", "dark", "Theme Mania"),
            ["contributes"] = new JsonObject
            {
                ["themes"] = new JsonArray(new JsonObject { ["label"] = Label, ["uiTheme"] = "vs-dark", ["path"] = "./" + themeFile }),
            },
        });
        var colours = Workbench();
        Output.Json(Path.Combine(extension, themeFile), new JsonObject
        {
            ["$schema"] = "vscode://schemas/color-theme", ["name"] = Label, ["type"] = "dark", ["semanticHighlighting"] = true,
            ["colors"] = new JsonObject(colours.Select(c => KeyValuePair.Create(c.Key, (JsonNode?)c.Value))),
            ["tokenColors"] = Tokens(), ["semanticTokenColors"] = SemanticTokens(),
        });
        Output.Text(Path.Combine(extension, "README.md"),
            $"# {Label}\n\nColour theme for Visual Studio Code that matches the {p.Name} desktop theme (Theme Mania).\n"
            + $"Select it with **Preferences: Color Theme** > **{Label}**.\n");

        string vsix = $"{Extension}-{Version}.vsix";
        Output.Zip(Path.Combine(folder, vsix),
        [
            ("extension.vsixmanifest", Manifest(description)), ("[Content_Types].xml", Output.Utf8(ContentTypes)),
            .. Output.Files(extension, "extension/"),
        ]);
        Output.Json(Path.Combine(folder, "vscode.json"), new JsonObject
        {
            ["id"] = $"{Publisher}.{Extension}", ["version"] = Version, ["folder"] = Extension,
            ["installFolder"] = $"{Publisher}.{Extension}-{Version}", ["label"] = Label, ["vsix"] = vsix,
        });
        Check(colours, say);
        say($"VS Code theme at {folder}");
    }

    private void Check(OrderedDictionary<string, string> colours, Action<string> say)
    {
        foreach (var (fg, bg) in new[]
        {
            ("editor.foreground", "editor.background"), ("sideBar.foreground", "sideBar.background"),
            ("tab.inactiveForeground", "tab.inactiveBackground"), ("statusBar.foreground", "statusBar.background"),
            ("list.activeSelectionForeground", "list.activeSelectionBackground"), ("button.foreground", "button.background"),
            ("titleBar.activeForeground", "titleBar.activeBackground"), ("menu.foreground", "menu.background"),
            ("input.foreground", "input.background"), ("activityBarBadge.foreground", "activityBarBadge.background"),
        })
            if (Contrast(Parse(colours[fg]), Parse(colours[bg])) is < 4.5 and var r)
                say(FormattableString.Invariant($"WARNING: VS Code {fg} on {bg} is only {r:F1}:1"));
        foreach (var (role, colour) in S)
            if (Contrast(colour, p.Bg0) is var r && r < (role == "comment" ? 4.0 : 4.5))
                say(FormattableString.Invariant($"WARNING: VS Code code colour '{role}' is only {r:F1}:1"));
    }
}
