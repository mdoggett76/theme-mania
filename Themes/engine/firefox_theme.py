"""Firefox theme in the active theme's colours.

  python -I engine/firefox_theme.py  ->  build/<theme>/firefox/
      theme/manifest.json          a static theme (WebExtension "theme" manifest)
      theme-mania-<slug>.xpi       the same, packaged. NOT signed: release Firefox only loads it for one session
                                   (about:debugging > This Firefox > Load Temporary Add-on); Developer Edition,
                                   Nightly and ESR can install it with xpinstall.signatures.required = false
      chrome/theme-mania.css       the same colours as style rules for the profile's chrome\\userChrome.css
      chrome/theme-mania-content.css   New Tab / Home page colours for chrome\\userContent.css
      user.js                      the preferences that switch those style sheets on
      firefox.json                 facts for Setup-Theme.ps1

Release Firefox refuses unsigned add-ons, so the installed route is the style-sheet one: the Firefox part of
Setup-Theme.ps1 copies the two CSS files into the profile and adds one @import line to userChrome.css /
userContent.css and a marked block to user.js. The CSS sets the variables a static theme would set
(names from Firefox's browser/themes/ThemeVariableMap.sys.mjs and toolkit LightweightThemeConsumer.sys.mjs,
read 29 Dec 2026; the older names are set too), and a few direct rules as a net for when a name changes.
"""
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (TITLE_BG, TITLE_BG_INACTIVE, BG_0, BG_1, BG_2, BG_3, BG_4, GREEN_HI, LINE_DIM, TEXT, TEXT_2,  # noqa: E402
                     TITLE_TEXT, UI_TEXT, WARN, SKIN_SELECTION, contrast)
import theme  # noqa: E402
import app_colors as A  # noqa: E402

OUT = theme.build("firefox")
ADDON_ID = f"theme-mania-{theme.SLUG}@theme-mania.local"
START, END = "// >>> Theme Mania (written by Setup-Theme.ps1; replaced when you switch theme)", "// <<< Theme Mania"

COLORS = {
    "frame": TITLE_BG, "frame_inactive": TITLE_BG_INACTIVE,
    "tab_background_text": A.lift(TEXT_2, TITLE_BG, 4.5),
    "toolbar": BG_1, "toolbar_text": UI_TEXT, "bookmark_text": UI_TEXT,
    "tab_selected": BG_1, "tab_text": A.lift(TITLE_TEXT, BG_1, 4.5), "tab_line": A.ACCENT, "tab_loading": A.ACCENT,
    "tab_background_separator": LINE_DIM,
    "toolbar_field": BG_0, "toolbar_field_text": UI_TEXT, "toolbar_field_border": LINE_DIM,
    "toolbar_field_focus": BG_0, "toolbar_field_text_focus": TEXT, "toolbar_field_border_focus": A.ACCENT,
    "toolbar_field_highlight": SKIN_SELECTION, "toolbar_field_highlight_text": A.SEL_TEXT,
    "popup": BG_2, "popup_text": UI_TEXT, "popup_border": LINE_DIM,
    "popup_highlight": SKIN_SELECTION, "popup_highlight_text": A.SEL_TEXT,
    "sidebar": BG_1, "sidebar_text": UI_TEXT, "sidebar_border": LINE_DIM,
    "sidebar_highlight": SKIN_SELECTION, "sidebar_highlight_text": A.SEL_TEXT,
    "ntp_background": BG_0, "ntp_card_background": BG_2, "ntp_text": UI_TEXT,
    "icons": A.lift(GREEN_HI, BG_1, 4.5), "icons_attention": WARN,
    "button_background_hover": BG_3, "button_background_active": BG_4,
    "toolbar_top_separator": LINE_DIM, "toolbar_bottom_separator": LINE_DIM, "toolbar_vertical_separator": LINE_DIM,
}
PAIRS = [("tab_background_text", "frame"), ("toolbar_text", "toolbar"), ("tab_text", "tab_selected"),
         ("toolbar_field_text", "toolbar_field"), ("popup_text", "popup"), ("popup_highlight_text", "popup_highlight"),
         ("sidebar_text", "sidebar"), ("ntp_text", "ntp_background"), ("ntp_text", "ntp_card_background"),
         ("icons", "toolbar")]

# theme key -> the variables Firefox's own theme code sets on :root (current name first, then older names)
VARS = {
    "frame": ["--lwt-accent-color"], "frame_inactive": ["--lwt-accent-color-inactive"],
    "tab_background_text": ["--lwt-text-color"],
    "toolbar": ["--toolbar-background-color", "--toolbar-bgcolor"],
    "toolbar_text": ["--toolbar-text-color", "--toolbar-color"],
    "tab_selected": ["--tab-background-color-selected", "--tab-selected-bgcolor"],
    "tab_text": ["--tab-text-color-selected", "--tab-selected-textcolor"],
    "tab_line": ["--lwt-tab-line-color"], "tab_loading": ["--tab-icon-fill-loading", "--tab-loading-fill"],
    "tab_background_separator": ["--lwt-background-tab-separator-color"],
    "toolbar_field": ["--toolbar-field-background-color"],
    "toolbar_field_text": ["--toolbar-field-text-color", "--toolbar-field-color"],
    "toolbar_field_border": ["--toolbar-field-border-color"],
    "toolbar_field_focus": ["--toolbar-field-background-color-focus", "--toolbar-field-focus-background-color"],
    "toolbar_field_text_focus": ["--toolbar-field-text-color-focus", "--toolbar-field-focus-color"],
    "toolbar_field_border_focus": ["--toolbar-field-border-color-focus", "--toolbar-field-focus-border-color"],
    "toolbar_field_highlight": ["--lwt-toolbar-field-highlight"],
    "toolbar_field_highlight_text": ["--lwt-toolbar-field-highlight-text"],
    "popup": ["--panel-background-color", "--arrowpanel-background"],
    "popup_text": ["--panel-text-color", "--arrowpanel-color"],
    "popup_border": ["--panel-border-color", "--arrowpanel-border-color"],
    "popup_highlight": ["--urlbarview-background-color-selected", "--urlbarView-highlight-background"],
    "popup_highlight_text": ["--urlbarview-text-color-selected", "--urlbarView-highlight-color"],
    "sidebar": ["--sidebar-background-color"], "sidebar_text": ["--sidebar-text-color"],
    "sidebar_border": ["--sidebar-border-color"],
    "ntp_background": ["--newtab-background-color", "--tabpanel-background-color"],
    "ntp_card_background": ["--newtab-background-color-secondary"], "ntp_text": ["--newtab-text-primary-color"],
    "icons": ["--toolbarbutton-icon-fill"], "icons_attention": ["--toolbarbutton-icon-fill-attention"],
    "button_background_hover": ["--toolbarbutton-background-color-hover", "--toolbarbutton-hover-background"],
    "button_background_active": ["--toolbarbutton-background-color-active", "--toolbarbutton-active-background"],
    "toolbar_top_separator": ["--tabs-navbar-separator-color"],
    "toolbar_bottom_separator": ["--chrome-content-separator-color"],
    "toolbar_vertical_separator": ["--toolbarseparator-color"],
}


def css(c):
    return "#%02x%02x%02x" % tuple(c[:3])


def user_chrome():
    k = {name: css(c) for name, c in COLORS.items()}
    lines = [f"/* Theme Mania: {theme.NAME} colours for Firefox's own window (tabs, toolbars, address bar, menus, side bar).",
             "   Written by Setup-Theme.ps1 and replaced when you switch theme. userChrome.css beside this file loads it",
             "   with one @import line; delete that line to turn it off. */", "",
             ":root {"]
    for key, names in VARS.items():
        for n in names:
            lines.append(f"  {n}: {k[key]} !important;")
    lines += ["  color-scheme: dark !important;", "}", "",
              "/* A net for the main surfaces, should a variable name above change in a later Firefox. */",
              f"#navigator-toolbox {{ background-color: {k['frame']} !important; color: {k['tab_background_text']} !important; }}",
              f"#navigator-toolbox:-moz-window-inactive {{ background-color: {k['frame_inactive']} !important; }}",
              f"#nav-bar, #PersonalToolbar, findbar {{ background-color: {k['toolbar']} !important; color: {k['toolbar_text']} !important; }}",
              f".tab-background:is([selected], [multiselected]) {{ background-color: {k['tab_selected']} !important; "
              f"outline-color: {k['tab_line']} !important; }}",
              f".tabbrowser-tab:is([selected], [visuallyselected]) .tab-label {{ color: {k['tab_text']} !important; }}",
              f".urlbar-background, #urlbar-background, #searchbar {{ background-color: {k['toolbar_field']} !important; "
              f"border-color: {k['toolbar_field_border']} !important; }}",
              f"#urlbar:is([focused], [open]) > .urlbar-background, #urlbar[focused] > #urlbar-background "
              f"{{ border-color: {k['toolbar_field_border_focus']} !important; }}",
              f".urlbar-input, #urlbar-input, .searchbar-textbox {{ color: {k['toolbar_field_text']} !important; }}",
              f"#sidebar-box, #sidebar-main, #sidebar-header {{ background-color: {k['sidebar']} !important; "
              f"color: {k['sidebar_text']} !important; }}",
              f"menupopup, panel {{ --panel-background: {k['popup']} !important; --panel-color: {k['popup_text']} !important; "
              f"--panel-border-color: {k['popup_border']} !important; }}",
              f"::selection {{ background-color: {k['toolbar_field_highlight']}; color: {k['toolbar_field_highlight_text']}; }}",
              ""]
    return "\n".join(lines)


def user_content():
    k = {name: css(c) for name, c in COLORS.items()}
    return "\n".join([
        f"/* Theme Mania: {theme.NAME} colours for Firefox's New Tab and Home pages. Web sites are not touched.",
        "   Written by Setup-Theme.ps1; userContent.css beside this file loads it with one @import line. */", "",
        '@-moz-document url("about:newtab"), url("about:home"), url("about:privatebrowsing") {',
        "  :root, body {",
        f"    --newtab-background-color: {k['ntp_background']} !important;",
        f"    --newtab-background-color-secondary: {k['ntp_card_background']} !important;",
        f"    --newtab-text-primary-color: {k['ntp_text']} !important;",
        f"    --newtab-primary-action-background: {css(A.ACCENT)} !important;",
        f"    --newtab-primary-element-text-color: {css(A.ACCENT_TEXT)} !important;",
        "  }",
        "}",
        ""])


PREFS = [
    # Firefox only reads userChrome.css / userContent.css when this is on (off by default)
    ("toolkit.legacyUserProfileCustomizations.stylesheets", True),
    # Firefox's own window uses its dark colours (0 = dark). Without it, a light Firefox theme borrows Windows'
    # standard colours for its own text boxes, and the skin has made those light text on dark.
    ("browser.theme.toolbar-theme", 0),
    # Web pages get Firefox's fixed stand-in colours for every Windows system colour (fields and buttons already
    # do; this adds selection and link colours), so the skin's dark Windows colours never reach a light page.
    ("ui.use_standins_for_native_colors", True),
]


def user_js():
    def v(x):
        return "true" if x is True else "false" if x is False else json.dumps(x)
    return "\n".join([START] + [f'user_pref("{n}", {v(x)});' for n, x in PREFS] + [END, ""])


def xpi(src, dst):
    """A plain zip of the theme folder (manifest.json at the top). Fixed dates, so the same theme gives the same file."""
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(src):
            for f in sorted(files):
                p = os.path.join(root, f)
                info = zipfile.ZipInfo(os.path.relpath(p, src).replace("\\", "/"), (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, open(p, "rb").read())


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "theme"))
    os.makedirs(os.path.join(OUT, "chrome"))
    manifest = {
        "manifest_version": 2,
        "name": f"{theme.NAME} (Theme Mania)",
        "version": "1.0",
        "description": theme.T.DESCRIPTION.replace("WindowBlinds skin", "desktop theme"),
        "author": theme.AUTHOR,
        "browser_specific_settings": {"gecko": {"id": ADDON_ID}},
        "theme": {"colors": {k: css(c) for k, c in COLORS.items()},
                  "properties": {"color_scheme": "dark", "content_color_scheme": "auto"}},
    }
    json.dump(manifest, open(os.path.join(OUT, "theme", "manifest.json"), "w", encoding="utf-8"), indent=2)
    xpi_name = f"theme-mania-{theme.SLUG}.xpi"
    xpi(os.path.join(OUT, "theme"), os.path.join(OUT, xpi_name))
    open(os.path.join(OUT, "chrome", "theme-mania.css"), "w", encoding="utf-8", newline="\n").write(user_chrome())
    open(os.path.join(OUT, "chrome", "theme-mania-content.css"), "w", encoding="utf-8", newline="\n").write(user_content())
    open(os.path.join(OUT, "user.js"), "w", encoding="utf-8", newline="\n").write(user_js())
    json.dump({"name": theme.NAME, "slug": theme.SLUG, "addonId": ADDON_ID, "xpi": xpi_name,
               "chromeCss": "theme-mania.css", "contentCss": "theme-mania-content.css",
               "prefs": [[n, x] for n, x in PREFS], "blockStart": START, "blockEnd": END},
              open(os.path.join(OUT, "firefox.json"), "w", encoding="utf-8"), indent=2)
    for fg, bg in PAIRS:
        r = contrast(COLORS[fg], COLORS[bg])
        if r < 4.5:
            print(f"WARNING: Firefox {fg} on {bg} is only {r:.1f}:1")
    print("Firefox theme at", OUT)


if __name__ == "__main__":
    main()
