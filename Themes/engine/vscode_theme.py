"""Visual Studio Code colour theme in the active theme's colours.

  python -I engine/vscode_theme.py  ->  build/<theme>/vscode/
      theme-mania-<slug>/              the extension folder: package.json + themes/<slug>-color-theme.json
      theme-mania-<slug>-1.0.0.vsix    the same as a package (Extensions > ... > Install from VSIX), for by-hand use
      vscode.json                      facts for Setup-Theme.ps1 (extension id, folder name, the theme's label)

Workbench colours come from the skin's surfaces; code colours from engine/app_colors.py (the theme's accents, every
one checked for contrast on the editor background). Works the same in VS Code Insiders and VSCodium.
"""
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (TITLE_BG, TITLE_BG_INACTIVE, BG_0, BG_1, BG_2, BG_3, BG_4, GREEN, LINE, LINE_DIM, TEXT,  # noqa: E402
                     TEXT_2, TEXT_DISABLED, TITLE_TEXT, TITLE_TEXT_INACTIVE, UI_TEXT, WARN, SKIN_SELECTION,
                     SCROLL_THUMB, contrast)
import theme  # noqa: E402
import app_colors as A  # noqa: E402

OUT = theme.build("vscode")
PUBLISHER = "theme-mania"
EXT = f"theme-mania-{theme.SLUG}"
VERSION = "1.0.0"
LABEL = f"Theme Mania {theme.NAME}"
S = A.SYNTAX
h = A.hx


def workbench():
    dim = A.DIM
    err, warn, ok = S["invalid"], A.lift(WARN, BG_0, 4.5), S["added"]
    sel_bg = SKIN_SELECTION
    return {
        "focusBorder": h(A.ACCENT, 0xB0), "foreground": h(UI_TEXT), "disabledForeground": h(A.lift(TEXT_DISABLED, BG_1, 3.0)),
        "descriptionForeground": h(dim), "errorForeground": h(err), "icon.foreground": h(UI_TEXT),
        "selection.background": h(sel_bg), "widget.shadow": "#00000080", "sash.hoverBorder": h(A.ACCENT),
        "textLink.foreground": h(A.LINK), "textLink.activeForeground": h(A.lift(A.LINK, BG_0, 7.0)),
        "textPreformat.foreground": h(S["string"]), "textBlockQuote.background": h(BG_2), "textBlockQuote.border": h(LINE),
        "textCodeBlock.background": h(BG_2), "textSeparator.foreground": h(LINE_DIM),
        # window
        "titleBar.activeBackground": h(TITLE_BG), "titleBar.activeForeground": h(TITLE_TEXT),
        "titleBar.inactiveBackground": h(TITLE_BG_INACTIVE),
        "titleBar.inactiveForeground": h(A.lift(TITLE_TEXT_INACTIVE, TITLE_BG_INACTIVE, 4.5)),
        "titleBar.border": h(LINE_DIM), "window.activeBorder": h(LINE), "window.inactiveBorder": h(LINE_DIM),
        "menubar.selectionBackground": h(BG_4), "menubar.selectionForeground": h(TEXT),
        "menu.background": h(BG_2), "menu.foreground": h(UI_TEXT), "menu.selectionBackground": h(sel_bg),
        "menu.selectionForeground": h(A.SEL_TEXT), "menu.separatorBackground": h(LINE_DIM), "menu.border": h(LINE_DIM),
        "commandCenter.background": h(BG_1), "commandCenter.foreground": h(UI_TEXT), "commandCenter.border": h(LINE_DIM),
        "commandCenter.activeBackground": h(BG_3),
        # activity bar, side bar
        "activityBar.background": h(BG_0), "activityBar.foreground": h(A.ACCENT), "activityBar.inactiveForeground": h(dim),
        "activityBar.border": h(LINE_DIM), "activityBar.activeBorder": h(A.ACCENT),
        "activityBarBadge.background": h(GREEN), "activityBarBadge.foreground": h(A.ACCENT_TEXT),
        "activityBarTop.foreground": h(A.ACCENT), "activityBarTop.inactiveForeground": h(dim),
        "activityBarTop.activeBorder": h(A.ACCENT),
        "sideBar.background": h(BG_1), "sideBar.foreground": h(UI_TEXT), "sideBar.border": h(LINE_DIM),
        "sideBarTitle.foreground": h(TEXT), "sideBarSectionHeader.background": h(BG_2),
        "sideBarSectionHeader.foreground": h(TEXT), "sideBarSectionHeader.border": h(LINE_DIM),
        # lists and trees
        "list.activeSelectionBackground": h(sel_bg), "list.activeSelectionForeground": h(A.SEL_TEXT),
        "list.activeSelectionIconForeground": h(A.SEL_TEXT),
        "list.inactiveSelectionBackground": h(BG_3), "list.inactiveSelectionForeground": h(TEXT),
        "list.hoverBackground": h(BG_2), "list.hoverForeground": h(TEXT), "list.focusOutline": h(A.ACCENT, 0xB0),
        "list.highlightForeground": h(A.lift(A.ACCENT, BG_3, 4.5)), "list.errorForeground": h(err),
        "list.warningForeground": h(warn), "list.dropBackground": h(sel_bg, 0x80),
        "tree.indentGuidesStroke": h(LINE_DIM), "tree.inactiveIndentGuidesStroke": h(LINE_DIM, 0x80),
        # tabs and editor groups
        "editorGroupHeader.tabsBackground": h(BG_1), "editorGroupHeader.tabsBorder": h(LINE_DIM),
        "editorGroupHeader.noTabsBackground": h(BG_1), "editorGroup.border": h(LINE_DIM),
        "editorGroup.dropBackground": h(sel_bg, 0x60),
        "tab.activeBackground": h(BG_0), "tab.activeForeground": h(TEXT), "tab.activeBorderTop": h(A.ACCENT),
        "tab.inactiveBackground": h(BG_1), "tab.inactiveForeground": h(dim), "tab.border": h(LINE_DIM),
        "tab.hoverBackground": h(BG_2), "tab.unfocusedActiveBorderTop": h(LINE),
        "tab.unfocusedActiveForeground": h(UI_TEXT), "tab.unfocusedInactiveForeground": h(dim),
        "tab.activeModifiedBorder": h(warn), "tab.inactiveModifiedBorder": h(warn, 0x80),
        "breadcrumb.background": h(BG_0), "breadcrumb.foreground": h(dim), "breadcrumb.focusForeground": h(TEXT),
        "breadcrumb.activeSelectionForeground": h(TEXT), "breadcrumbPicker.background": h(BG_2),
        # editor
        "editor.background": h(BG_0), "editor.foreground": h(S["text"]),
        "editorLineNumber.foreground": h(A.lift(A.mix(TEXT_2, BG_0, 0.45), BG_0, 3.0)),
        "editorLineNumber.activeForeground": h(A.ACCENT),
        "editorCursor.foreground": h(A.ACCENT), "editorCursor.background": h(BG_0),
        "editor.selectionBackground": h(A.SELECTION), "editor.inactiveSelectionBackground": h(A.SELECTION, 0x90),
        "editor.selectionHighlightBackground": h(A.SELECTION, 0x70),
        "editor.wordHighlightBackground": h(BG_4, 0x90), "editor.wordHighlightStrongBackground": h(BG_4, 0xD0),
        "editor.findMatchBackground": h(WARN, 0x70), "editor.findMatchHighlightBackground": h(WARN, 0x38),
        "editor.findMatchBorder": h(WARN), "editor.findRangeHighlightBackground": h(BG_3, 0x60),
        "editor.hoverHighlightBackground": h(BG_4, 0x70), "editor.lineHighlightBackground": h(A.LINE_BG),
        "editor.lineHighlightBorder": "#00000000", "editor.rangeHighlightBackground": h(BG_3, 0x50),
        "editorLink.activeForeground": h(A.LINK), "editorWhitespace.foreground": h(LINE_DIM),
        "editorIndentGuide.background1": h(LINE_DIM, 0x90), "editorIndentGuide.activeBackground1": h(LINE),
        "editorRuler.foreground": h(LINE_DIM), "editorCodeLens.foreground": h(S["comment"]),
        "editorBracketMatch.background": h(BG_4, 0x80), "editorBracketMatch.border": h(A.ACCENT, 0xB0),
        "editorBracketHighlight.foreground1": h(S["attribute"]), "editorBracketHighlight.foreground2": h(S["constant"]),
        "editorBracketHighlight.foreground3": h(S["function"]),
        "editorBracketHighlight.unexpectedBracket.foreground": h(err),
        "editorOverviewRuler.border": h(LINE_DIM), "editorOverviewRuler.findMatchForeground": h(WARN, 0xA0),
        "editorOverviewRuler.errorForeground": h(err), "editorOverviewRuler.warningForeground": h(warn),
        "editorOverviewRuler.addedForeground": h(ok, 0xA0), "editorOverviewRuler.modifiedForeground": h(S["changed"], 0xA0),
        "editorOverviewRuler.deletedForeground": h(err, 0xA0),
        "editorError.foreground": h(err), "editorWarning.foreground": h(warn), "editorInfo.foreground": h(S["function"]),
        "editorHint.foreground": h(dim),
        "editorGutter.background": h(BG_0), "editorGutter.addedBackground": h(ok), "editorGutter.modifiedBackground": h(S["changed"]),
        "editorGutter.deletedBackground": h(err), "editorGutter.foldingControlForeground": h(dim),
        "editorWidget.background": h(BG_2), "editorWidget.foreground": h(UI_TEXT), "editorWidget.border": h(LINE),
        "editorSuggestWidget.background": h(BG_2), "editorSuggestWidget.border": h(LINE),
        "editorSuggestWidget.foreground": h(UI_TEXT), "editorSuggestWidget.selectedBackground": h(sel_bg),
        "editorSuggestWidget.selectedForeground": h(A.SEL_TEXT),
        "editorSuggestWidget.highlightForeground": h(A.lift(A.ACCENT, BG_2, 4.5)),
        "editorHoverWidget.background": h(BG_2), "editorHoverWidget.border": h(LINE),
        "editorStickyScroll.background": h(BG_0), "editorStickyScrollHover.background": h(BG_2),
        "editorInlayHint.background": h(BG_2), "editorInlayHint.foreground": h(dim),
        "diffEditor.insertedTextBackground": h(ok, 0x30), "diffEditor.removedTextBackground": h(err, 0x30),
        "diffEditor.insertedLineBackground": h(ok, 0x18), "diffEditor.removedLineBackground": h(err, 0x18),
        "peekView.border": h(A.ACCENT), "peekViewEditor.background": h(BG_1), "peekViewResult.background": h(BG_2),
        "peekViewTitle.background": h(BG_2), "peekViewTitleLabel.foreground": h(TEXT),
        "peekViewTitleDescription.foreground": h(dim), "peekViewEditor.matchHighlightBackground": h(WARN, 0x50),
        "peekViewResult.matchHighlightBackground": h(WARN, 0x50), "peekViewResult.selectionBackground": h(sel_bg),
        "peekViewResult.selectionForeground": h(A.SEL_TEXT),
        "minimap.background": h(BG_0), "minimapSlider.background": h(SCROLL_THUMB, 0x40),
        "minimapSlider.hoverBackground": h(SCROLL_THUMB, 0x70), "minimapSlider.activeBackground": h(SCROLL_THUMB, 0x90),
        # panel, terminal
        "panel.background": h(BG_0), "panel.border": h(LINE_DIM), "panelTitle.activeForeground": h(TEXT),
        "panelTitle.activeBorder": h(A.ACCENT), "panelTitle.inactiveForeground": h(dim),
        "panelSectionHeader.background": h(BG_2),
        "terminal.background": h(BG_0), "terminal.foreground": h(UI_TEXT), "terminalCursor.foreground": h(A.ACCENT),
        "terminal.selectionBackground": h(A.SELECTION),
        **{f"terminal.ansi{k[0].upper()}{k[1:]}": h(A.X[k]) for k in A.X
           if k not in ("selectionBackground", "purple", "brightPurple")},
        "terminal.ansiBlack": h(BG_0), "terminal.ansiBrightWhite": h(TEXT),
        **({"terminal.ansiMagenta": h(A.X["purple"]), "terminal.ansiBrightMagenta": h(A.X["brightPurple"])}
           if "purple" in A.X and "brightPurple" in A.X else {}),
        # status bar
        "statusBar.background": h(BG_2), "statusBar.foreground": h(UI_TEXT), "statusBar.border": h(LINE_DIM),
        "statusBar.noFolderBackground": h(BG_2), "statusBar.noFolderForeground": h(UI_TEXT),
        "statusBar.debuggingBackground": h(WARN), "statusBar.debuggingForeground": h((20, 16, 8)),
        "statusBarItem.hoverBackground": h(BG_4), "statusBarItem.activeBackground": h(BG_4),
        "statusBarItem.remoteBackground": h(GREEN), "statusBarItem.remoteForeground": h(A.ACCENT_TEXT),
        "statusBarItem.prominentBackground": h(BG_4), "statusBarItem.errorBackground": h(A.mix(err, BG_0, 0.45)),
        "statusBarItem.errorForeground": h(TEXT),
        # inputs, buttons, drop-downs
        "input.background": h(BG_0), "input.foreground": h(TEXT), "input.border": h(LINE_DIM),
        "input.placeholderForeground": h(A.lift(TEXT_2, BG_0, 4.5), 0xC0), "inputOption.activeBackground": h(sel_bg),
        "inputOption.activeBorder": h(A.ACCENT), "inputOption.activeForeground": h(A.SEL_TEXT),
        "inputValidation.errorBackground": h(A.mix(err, BG_0, 0.75)), "inputValidation.errorBorder": h(err),
        "inputValidation.warningBackground": h(A.mix(WARN, BG_0, 0.75)), "inputValidation.warningBorder": h(warn),
        "inputValidation.infoBackground": h(BG_2), "inputValidation.infoBorder": h(LINE),
        "dropdown.background": h(BG_2), "dropdown.foreground": h(UI_TEXT), "dropdown.border": h(LINE_DIM),
        "button.background": h(GREEN), "button.foreground": h(A.ACCENT_TEXT),
        "button.hoverBackground": h(A.mix(GREEN, (255, 255, 255), 0.15)),
        "button.secondaryBackground": h(BG_4), "button.secondaryForeground": h(TEXT),
        "button.secondaryHoverBackground": h(A.mix(BG_4, LINE, 0.4)),
        "checkbox.background": h(BG_0), "checkbox.border": h(LINE), "checkbox.foreground": h(TEXT),
        "badge.background": h(BG_4), "badge.foreground": h(TEXT), "progressBar.background": h(A.ACCENT),
        "scrollbar.shadow": "#00000060", "scrollbarSlider.background": h(SCROLL_THUMB, 0x60),
        "scrollbarSlider.hoverBackground": h(SCROLL_THUMB, 0xA0), "scrollbarSlider.activeBackground": h(SCROLL_THUMB, 0xD0),
        # quick pick, notifications, settings
        "quickInput.background": h(BG_2), "quickInput.foreground": h(UI_TEXT), "quickInputTitle.background": h(BG_3),
        "quickInputList.focusBackground": h(sel_bg), "quickInputList.focusForeground": h(A.SEL_TEXT),
        "quickInputList.focusIconForeground": h(A.SEL_TEXT), "pickerGroup.border": h(LINE_DIM),
        "pickerGroup.foreground": h(A.lift(A.ACCENT, BG_2, 4.5)),
        "notifications.background": h(BG_2), "notifications.foreground": h(UI_TEXT), "notifications.border": h(LINE_DIM),
        "notificationCenterHeader.background": h(BG_3), "notificationToast.border": h(LINE),
        "notificationLink.foreground": h(A.lift(A.LINK, BG_2, 4.5)),
        "notificationsErrorIcon.foreground": h(err), "notificationsWarningIcon.foreground": h(warn),
        "notificationsInfoIcon.foreground": h(S["function"]),
        "settings.headerForeground": h(TEXT), "settings.modifiedItemIndicator": h(A.ACCENT),
        "settings.focusedRowBackground": h(BG_2, 0x80), "keybindingLabel.foreground": h(UI_TEXT),
        "keybindingLabel.background": h(BG_3, 0x80), "keybindingLabel.border": h(LINE_DIM),
        "welcomePage.tileBackground": h(BG_2), "welcomePage.tileHoverBackground": h(BG_3),
        "walkThrough.embeddedEditorBackground": h(BG_1),
        # source control, debugging, charts
        "gitDecoration.addedResourceForeground": h(ok), "gitDecoration.modifiedResourceForeground": h(S["changed"]),
        "gitDecoration.deletedResourceForeground": h(err), "gitDecoration.untrackedResourceForeground": h(ok),
        "gitDecoration.ignoredResourceForeground": h(A.lift(TEXT_DISABLED, BG_1, 3.0)),
        "gitDecoration.conflictingResourceForeground": h(S["constant"]),
        "debugToolBar.background": h(BG_2), "debugToolBar.border": h(LINE),
        "editor.stackFrameHighlightBackground": h(WARN, 0x30), "editor.focusedStackFrameHighlightBackground": h(ok, 0x30),
        "charts.foreground": h(UI_TEXT), "charts.lines": h(LINE), "charts.red": h(err), "charts.green": h(ok),
        "charts.yellow": h(warn), "charts.blue": h(S["function"]), "charts.purple": h(S["constant"]),
        "charts.orange": h(S["number"]),
    }


def tokens():
    def rule(name, scopes, colour, style=None):
        s = {"foreground": h(colour)}
        if style is not None:
            s["fontStyle"] = style
        return {"name": name, "scope": scopes, "settings": s}
    return [
        rule("Comments", ["comment", "punctuation.definition.comment", "string.comment"], S["comment"], "italic"),
        rule("Keywords", ["keyword", "storage", "storage.type", "storage.modifier", "keyword.control",
                          "keyword.operator.new", "keyword.operator.expression", "keyword.operator.logical.python",
                          "keyword.other"], S["keyword"], ""),
        rule("Operators and punctuation", ["keyword.operator", "punctuation", "meta.brace", "punctuation.separator",
                                           "punctuation.terminator"], S["punctuation"]),
        rule("Strings", ["string", "punctuation.definition.string", "string.quoted", "markup.inline.raw",
                         "markup.fenced_code.block"], S["string"]),
        rule("Escapes and regular expressions", ["constant.character.escape", "string.regexp", "constant.other.placeholder",
                                                 "punctuation.definition.template-expression"], S["escape"]),
        rule("Numbers", ["constant.numeric", "keyword.other.unit"], S["number"]),
        rule("Constants", ["constant.language", "constant.other", "support.constant", "variable.other.constant",
                           "variable.language", "constant.character"], S["constant"]),
        rule("Functions", ["entity.name.function", "support.function", "meta.function-call", "entity.name.command",
                           "variable.function"], S["function"]),
        rule("Types and classes", ["entity.name.type", "entity.name.class", "support.type", "support.class",
                                   "entity.other.inherited-class", "entity.name.namespace", "storage.type.primitive",
                                   "storage.type.built-in"], S["type"]),
        rule("Variables", ["variable", "variable.other", "meta.definition.variable", "variable.other.readwrite"], S["text"]),
        rule("Parameters", ["variable.parameter"], S["text"], "italic"),
        rule("Properties", ["variable.other.property", "variable.other.object.property", "meta.object-literal.key",
                            "support.type.property-name", "entity.name.tag.yaml", "support.type.property-name.json"],
             S["attribute"]),
        rule("Tags", ["entity.name.tag", "punctuation.definition.tag", "meta.tag.sgml"], S["tag"]),
        rule("Attributes", ["entity.other.attribute-name"], S["attribute"]),
        rule("Decorators and annotations", ["meta.decorator", "entity.name.function.decorator", "punctuation.decorator",
                                            "storage.type.annotation", "meta.preprocessor", "keyword.control.directive"],
             S["constant"]),
        rule("CSS selectors", ["entity.other.attribute-name.class.css", "entity.other.attribute-name.id.css",
                               "entity.other.attribute-name.pseudo-class.css", "entity.other.attribute-name.pseudo-element.css"],
             S["type"]),
        rule("CSS values", ["support.constant.property-value", "support.constant.color", "constant.other.color"], S["number"]),
        rule("Headings", ["markup.heading", "entity.name.section", "markup.heading punctuation.definition.heading"],
             S["keyword"], "bold"),
        rule("Bold", ["markup.bold"], S["attribute"], "bold"),
        rule("Italic", ["markup.italic"], S["constant"], "italic"),
        rule("Links", ["markup.underline.link", "string.other.link", "meta.link"], A.LINK),
        rule("Lists and quotes", ["markup.list punctuation.definition.list", "markup.quote"], S["type"]),
        rule("Added", ["markup.inserted", "meta.diff.header.to-file", "punctuation.definition.inserted"], S["added"]),
        rule("Removed", ["markup.deleted", "meta.diff.header.from-file", "punctuation.definition.deleted"], S["removed"]),
        rule("Changed", ["markup.changed", "meta.diff.range", "meta.diff.header"], S["changed"]),
        rule("Invalid", ["invalid", "invalid.illegal"], S["invalid"]),
        rule("Deprecated", ["invalid.deprecated"], S["invalid"], "strikethrough"),
    ]


def vsix(folder, dst, package):
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
  <Metadata>
    <Identity Language="en-US" Id="{package['name']}" Version="{package['version']}" Publisher="{package['publisher']}"/>
    <DisplayName>{package['displayName']}</DisplayName>
    <Description xml:space="preserve">{package['description']}</Description>
    <Categories>Themes</Categories>
    <Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="{package['engines']['vscode']}"/></Properties>
  </Metadata>
  <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
  <Dependencies/>
  <Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
</PackageManifest>
"""
    types = ('<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension=".json" ContentType="application/json"/>'
             '<Default Extension=".vsixmanifest" ContentType="text/xml"/></Types>')
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        def add(name, data):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        add("extension.vsixmanifest", manifest)
        add("[Content_Types].xml", types)
        for root, _dirs, files in os.walk(folder):
            for f in sorted(files):
                p = os.path.join(root, f)
                add("extension/" + os.path.relpath(p, folder).replace("\\", "/"), open(p, "rb").read())


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    folder = os.path.join(OUT, EXT)
    os.makedirs(os.path.join(folder, "themes"))
    theme_file = f"themes/{theme.SLUG}-color-theme.json"
    xml_safe = lambda s: s.replace("&", "and").replace("<", "").replace(">", "")  # noqa: E731
    package = {
        "name": EXT, "displayName": LABEL, "version": VERSION, "publisher": PUBLISHER,
        "description": xml_safe(theme.T.DESCRIPTION.replace("WindowBlinds skin", "desktop theme")),
        "author": {"name": theme.AUTHOR}, "license": "UNLICENSED",
        "engines": {"vscode": "^1.60.0"}, "categories": ["Themes"], "keywords": ["theme", "dark", "Theme Mania"],
        "contributes": {"themes": [{"label": LABEL, "uiTheme": "vs-dark", "path": "./" + theme_file}]},
    }
    json.dump(package, open(os.path.join(folder, "package.json"), "w", encoding="utf-8"), indent=2)
    colours = workbench()
    doc = {"$schema": "vscode://schemas/color-theme", "name": LABEL, "type": "dark", "semanticHighlighting": True,
           "colors": colours, "tokenColors": tokens(),
           "semanticTokenColors": {
               "namespace": h(S["type"]), "class": h(S["type"]), "enum": h(S["type"]), "interface": h(S["type"]),
               "struct": h(S["type"]), "typeParameter": h(S["type"]), "type": h(S["type"]),
               "function": h(S["function"]), "method": h(S["function"]), "macro": h(S["constant"]),
               "decorator": h(S["constant"]), "enumMember": h(S["constant"]), "variable.readonly": h(S["constant"]),
               "variable.defaultLibrary": h(S["constant"]), "property": h(S["attribute"]), "parameter": h(S["text"]),
               "variable": h(S["text"]), "keyword": h(S["keyword"]), "number": h(S["number"]), "string": h(S["string"]),
               "comment": h(S["comment"]), "regexp": h(S["escape"]), "operator": h(S["punctuation"])}}
    json.dump(doc, open(os.path.join(folder, theme_file), "w", encoding="utf-8"), indent=2)
    open(os.path.join(folder, "README.md"), "w", encoding="utf-8").write(
        f"# {LABEL}\n\nColour theme for Visual Studio Code that matches the {theme.NAME} desktop theme (Theme Mania).\n"
        f"Select it with **Preferences: Color Theme** > **{LABEL}**.\n")
    vsix_name = f"{EXT}-{VERSION}.vsix"
    vsix(folder, os.path.join(OUT, vsix_name), package)
    json.dump({"id": f"{PUBLISHER}.{EXT}", "version": VERSION, "folder": EXT,
               "installFolder": f"{PUBLISHER}.{EXT}-{VERSION}", "label": LABEL, "vsix": vsix_name},
              open(os.path.join(OUT, "vscode.json"), "w", encoding="utf-8"), indent=2)

    def bg_of(key):
        return A.rgb(colours[key][:7])
    for fg, bg in (("editor.foreground", "editor.background"), ("sideBar.foreground", "sideBar.background"),
                   ("tab.inactiveForeground", "tab.inactiveBackground"), ("statusBar.foreground", "statusBar.background"),
                   ("list.activeSelectionForeground", "list.activeSelectionBackground"),
                   ("button.foreground", "button.background"), ("titleBar.activeForeground", "titleBar.activeBackground"),
                   ("menu.foreground", "menu.background"), ("input.foreground", "input.background"),
                   ("activityBarBadge.foreground", "activityBarBadge.background")):
        r = contrast(bg_of(fg), bg_of(bg))
        if r < 4.5:
            print(f"WARNING: VS Code {fg} on {bg} is only {r:.1f}:1")
    for k, c in S.items():
        if contrast(c, BG_0) < (4.0 if k == "comment" else 4.5):
            print(f"WARNING: VS Code code colour '{k}' is only {contrast(c, BG_0):.1f}:1")
    print("VS Code theme at", OUT)


if __name__ == "__main__":
    main()
