using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using static ThemeMania.Builder.Setup.InstallRun;

namespace ThemeMania.Builder.Setup;

/// <summary>
/// Puts a built theme into Chrome, Firefox, VS Code or Notepad++: the work behind those parts of Setup-Theme.ps1.
///
/// Nothing is ever closed. Notepad++ rewrites config.xml when it exits, so while it is open only the theme file is copied;
/// VS Code's extension list is left alone while VS Code is open.
///
/// Where each program keeps its files can be pointed somewhere else (tests use this; nothing else should):
///   THEME_CHROME_USERDATA   instead of %LOCALAPPDATA%\Google\Chrome\User Data
///   THEME_FIREFOX_ROOT      instead of %APPDATA%\Mozilla\Firefox (the folder holding profiles.ini)
///   THEME_VSCODE_HOME       instead of %USERPROFILE% (holds .vscode\extensions)
///   THEME_VSCODE_APPDATA    instead of %APPDATA% (holds Code\User\settings.json)
///   THEME_NPP_APPDATA       instead of %APPDATA%\Notepad++
///   THEME_APPS_PROGRAMS     instead of the Program Files folders, when looking for the programs themselves
///                           (a ';' list; an empty folder means "none of them is installed")
/// </summary>
public static class AppThemes
{
    /// <summary>The first of two environment variables that says something.</summary>
    private static string Either(string test, string real) => Env(test) is { Length: > 0 } named ? named : Env(real);

    private static string? FindProgram(string relative)
    {
        string local = Env("LOCALAPPDATA");
        IEnumerable<string> folders = Environment.GetEnvironmentVariable("THEME_APPS_PROGRAMS")?.Split(';')
            ?? [Environment.GetEnvironmentVariable("ProgramFiles") ?? @"C:\Program Files",
                Environment.GetEnvironmentVariable("ProgramFiles(x86)") ?? @"C:\Program Files (x86)", local, Path.Combine(local, "Programs")];
        return folders.Where(f => f != "").Select(f => Under(f, relative)).FirstOrDefault(File.Exists);
    }

    private static InstallResult NotBuilt(InstallRun r, string what, string step) =>
        new("skipped", $"no {what} theme built (Build-Theme.ps1 -Theme {r.Slug} -Only {step})");

    // ====================================================================== Chrome
    public static InstallResult Chrome(InstallRun r)
    {
        string? exe = FindProgram(@"Google\Chrome\Application\chrome.exe");
        string data = Env("THEME_CHROME_USERDATA") is { Length: > 0 } named ? named : Under(Env("LOCALAPPDATA"), @"Google\Chrome\User Data");
        if (exe == null && !Directory.Exists(data)) return new("skipped", "Chrome not installed");
        string folder = Path.Combine(r.Build, "chrome_theme"), fields = Path.Combine(r.Options.Library, "shared", "browser_fields");
        if (!File.Exists(Path.Combine(folder, "manifest.json"))) return NotBuilt(r, "Chrome", "chrome");

        bool haveTheme = Loaded(data, folder), haveFields = !File.Exists(Path.Combine(fields, "manifest.json")) || Loaded(data, fields);
        if (haveTheme && haveFields) return new("done", "theme and field colours add-on already loaded");
        // Google Chrome 137 and later ignores --load-extension, and has no other way to load an unpacked theme or add-on
        // without the Web Store or a managed-PC policy: it is done by hand, once.
        const string Steps = "open chrome://extensions, turn on Developer mode (top right), click Load unpacked and choose";
        if (!haveTheme)
            r.Manual.Add($"Chrome: {Steps} {folder}  (if another Theme Mania theme is listed there, remove it first; "
                         + "keep the folder where it is and leave Developer mode on - Chrome turns unpacked add-ons off without it).");
        if (!haveFields)
            r.Manual.Add($"Chrome: to keep text in web page fields readable, load {fields} the same way (once; it is the same for every theme).");
        r.Say("leave Chrome alone: it only takes an unpacked theme by hand");
        var version = exe == null ? null : Directory.GetDirectories(Path.GetDirectoryName(exe)!).Select(d => Path.GetFileName(d))
            .Where(d => Regex.IsMatch(d, @"^\d+\.\d+\.\d+\.\d+$")).Select(Version.Parse).Max();
        return new("by hand", (version == null ? "" : $"Chrome {version}: ") + (haveTheme ? "theme loaded" : "theme folder ready")
                              + (haveFields ? "" : "; field colours add-on ready") + " - load by hand (see below)");
    }

    /// <summary>Chrome records an unpacked add-on's folder in its Preferences.</summary>
    private static bool Loaded(string data, string folder)
    {
        string needle = folder.Replace(@"\", @"\\");
        if (!Directory.Exists(data)) return false;
        foreach (string profile in Directory.GetDirectories(data))
            foreach (string name in new[] { "Secure Preferences", "Preferences" })
                try
                {
                    if (SettingsText.Load(Path.Combine(profile, name)).Text.Contains(needle, StringComparison.OrdinalIgnoreCase)) return true;
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return false;
    }

    // ====================================================================== Firefox
    private static IEnumerable<string> FirefoxRoots()
    {
        if (Env("THEME_FIREFOX_ROOT") is { Length: > 0 } named) return [named];
        string packages = Path.Combine(Env("LOCALAPPDATA"), "Packages");
        return
        [
            Under(Env("APPDATA"), @"Mozilla\Firefox"),
            .. Directory.Exists(packages) ? Directory.GetDirectories(packages, "Mozilla.Firefox_*")
                .Select(p => Under(p, @"LocalCache\Roaming\Mozilla\Firefox")) : [],
        ];
    }

    /// <summary>
    /// The profile folders Firefox starts with: every install's default, plus the one marked Default=1. None of those: every
    /// profile listed.
    /// </summary>
    private static List<string> FirefoxProfiles(string root)
    {
        string ini = Path.Combine(root, "profiles.ini");
        if (!File.Exists(ini)) return [];
        var sections = ReadIni(SettingsText.Load(ini).Text);
        string Full(string path, bool relative) => Path.GetFullPath(relative ? Path.Combine(root, path.Replace('/', Path.DirectorySeparatorChar)) : path);

        var listed = new OrderedDictionary<string, string>();
        List<string> wanted = [];
        foreach (var (name, values) in sections)
            if (name.StartsWith("Profile", StringComparison.Ordinal) && values.TryGetValue("Path", out string? path))
            {
                listed[path] = Full(path, values.GetValueOrDefault("IsRelative", "1") == "1");
                if (values.GetValueOrDefault("Default", "0") == "1") wanted.Add(listed[path]);
            }
        foreach (var (name, values) in sections)
            if (name.StartsWith("Install", StringComparison.Ordinal) && values.TryGetValue("Default", out string? path))
                wanted.Add(listed.TryGetValue(path, out string? known) ? known : Full(path, !Path.IsPathFullyQualified(path)));
        return [.. (wanted.Count > 0 ? wanted : [.. listed.Values]).Where(Directory.Exists).Distinct()];
    }

    private static OrderedDictionary<string, Dictionary<string, string>> ReadIni(string text)
    {
        var sections = new OrderedDictionary<string, Dictionary<string, string>>();
        Dictionary<string, string>? section = null;
        foreach (string line in text.Split('\n').Select(l => l.Trim()))
            if (line is ['[', .. var name, ']'])
            {
                if (!sections.TryGetValue(name, out section)) sections[name] = section = [];
            }
            else if (section != null && line is not ([] or [';' or '#', ..]) && line.IndexOf('=') is > 0 and var at)
                section[line[..at].TrimEnd()] = line[(at + 1)..].TrimStart();
        return sections;
    }

    /// <summary>
    /// The style sheet with one line that loads ours. @import must come before every rule (only @charset may precede it), so
    /// the line goes at the top; an import of ours that is already there is left as it is.
    /// </summary>
    public static string CssImport(SettingsText sheet, string file)
    {
        string text = sheet.Text;
        if (Regex.IsMatch(text, @"@import\s+(url\()?[""']?" + Regex.Escape(file))) return text;
        var charset = Regex.Match(text, @"\A\s*@charset\s+""[^""]*""\s*;[^\S\r\n]*\r?\n?");
        return text[..charset.Length] + $"@import url(\"{file}\");  /* Theme Mania - delete this line to turn the theme colours off */"
            + sheet.NewLine + text[charset.Length..];
    }

    /// <summary>user.js with our marked block replaced (or added at the end); everything else is kept.</summary>
    public static string UserJs(SettingsText file, string block, string start, string end)
    {
        string text = file.Text;
        block = block.Trim().ReplaceLineEndings("\n").Replace("\n", file.NewLine) + file.NewLine;
        var ours = new Regex(Regex.Escape(start.Split(" (")[0]) + ".*?" + Regex.Escape(end) + @"[^\S\r\n]*\r?\n?", RegexOptions.Singleline);
        return ours.IsMatch(text) ? ours.Replace(text, _ => block, 1) : text + (text is "" or [.., '\n'] ? "" : file.NewLine) + block;
    }

    public static InstallResult Firefox(InstallRun r)
    {
        string[] roots = [.. FirefoxRoots().Where(Directory.Exists)];
        if (FindProgram(@"Mozilla Firefox\firefox.exe") == null && roots.Length == 0) return new("skipped", "Firefox not installed");
        string from = Path.Combine(r.Build, "firefox");
        if (!File.Exists(Path.Combine(from, "firefox.json"))) return NotBuilt(r, "Firefox", "firefox");
        var info = ReadJson(Path.Combine(from, "firefox.json"));
        string Info(string name) => info[name]!.GetValue<string>();
        string[] profiles = [.. roots.SelectMany(FirefoxProfiles)];
        if (profiles.Length == 0) return new("skipped", "open Firefox once first (it has no profile yet)");

        string block = SettingsText.Load(Path.Combine(from, "user.js")).Text;
        string chromeCss = Info("chromeCss"), contentCss = Info("contentCss");
        string preferences = string.Join(", ", info["prefs"]!.AsArray().Select(f => f![0]!.GetValue<string>()));
        bool changed = false;
        foreach (string profile in profiles)
        {
            string name = Path.GetFileName(profile), chrome = Path.Combine(profile, "chrome");
            changed |= r.Copy(Path.Combine(from, "chrome", chromeCss), Path.Combine(chrome, chromeCss),
                $@"put the {Info("name")} colours in {chrome}\{chromeCss}");
            changed |= r.Copy(Path.Combine(from, "chrome", contentCss), Path.Combine(chrome, contentCss),
                $@"put the New Tab colours in {chrome}\{contentCss}");
            foreach (var (sheet, ours) in new[] { ("userChrome.css", chromeCss), ("userContent.css", contentCss) })
            {
                var css = SettingsText.Load(Path.Combine(chrome, sheet));
                changed |= r.Write(Path.Combine(chrome, sheet), (css with { Text = CssImport(css, ours) }).Encode(),
                    $"add one line to {sheet} that loads {ours} (profile {name})");
            }
            var js = SettingsText.Load(Path.Combine(profile, "user.js"));
            changed |= r.Write(Path.Combine(profile, "user.js"), (js with { Text = UserJs(js, block, Info("blockStart"), Info("blockEnd")) }).Encode(),
                $"switch the style sheets on in user.js (profile {name}): {preferences}");
        }
        string count = $"{profiles.Length} profile{(profiles.Length != 1 ? "s" : "")}";
        if (!changed) return new("done", $"theme already in place ({count})");
        bool open = r.Options.Running.Contains("firefox");
        if (open) r.Manual.Add("Firefox: it is open - close and reopen it yourself when it suits you; the theme shows from then on.");
        r.Notes.Add(@"Firefox: the colours are style rules in your profile (chrome\theme-mania.css), because Firefox refuses "
                    + "unsigned themes. They sit on top of whichever Firefox theme is selected; it looks best over Firefox's "
                    + "own Dark theme (menu > Add-ons and themes > Themes > Dark > Enable). A Firefox update can rename the "
                    + "parts these rules colour; rebuild and apply the theme again if a part goes back to grey.");
        return new("done", $"{Info("name")} colours set in {count}{(open ? " - shows after Firefox restarts" : "")}");
    }

    // ====================================================================== VS Code
    /// <param name="Dot">Its folder under the home folder, which holds the extensions.</param>
    /// <param name="Settings">Its folder under AppData.</param>
    private sealed record Editor(string Label, string Program, string Dot, string Settings, string Process);

    private static readonly Editor[] Editors =
    [
        new("VS Code", @"Microsoft VS Code\Code.exe", ".vscode", "Code", "code"),
        new("VS Code Insiders", @"Microsoft VS Code Insiders\Code - Insiders.exe", ".vscode-insiders", "Code - Insiders", "code - insiders"),
        new("VSCodium", @"VSCodium\VSCodium.exe", ".vscode-oss", "VSCodium", "vscodium"),
    ];

    public static InstallResult VsCode(InstallRun r)
    {
        string home = Either("THEME_VSCODE_HOME", "USERPROFILE"), appData = Either("THEME_VSCODE_APPDATA", "APPDATA"), from = Path.Combine(r.Build, "vscode");
        Editor[] found = [.. Editors.Where(e => FindProgram(e.Program) != null || Directory.Exists(Path.Combine(home, e.Dot))
                                                || Directory.Exists(Path.Combine(appData, e.Settings)))];
        if (found.Length == 0) return new("skipped", "VS Code not installed");
        if (!File.Exists(Path.Combine(from, "vscode.json"))) return NotBuilt(r, "VS Code", "vscode");
        var info = ReadJson(Path.Combine(from, "vscode.json"));
        string label = info["label"]!.GetValue<string>();
        bool changed = false;
        foreach (var editor in found)
        {
            bool open = r.Options.Running.Contains(editor.Process);
            string extensions = Path.Combine(home, editor.Dot, "extensions");
            bool now = CopyExtension(r, Path.Combine(from, info["folder"]!.GetValue<string>()), Path.Combine(extensions, info["installFolder"]!.GetValue<string>()));
            // VS Code only loads the folders named in extensions.json (when that file exists). While VS Code is open it adds a
            // new folder there by itself, and would overwrite our edit, so the file is then left alone.
            if (!open) now |= ListExtension(r, editor, extensions, info, from);
            now |= SelectTheme(r, editor, Path.Combine(appData, editor.Settings, "User", "settings.json"), label);
            if (open && now)
                r.Notes.Add($"{editor.Label} is open: it picks the theme up by itself within a few seconds; if it does not, run "
                            + $"\"Developer: Reload Window\" from its command palette (Ctrl+Shift+P), or choose {label} with Ctrl+K Ctrl+T.");
            changed |= now;
        }
        string names = string.Join(", ", found.Select(e => e.Label));
        return new("done", changed ? $"{label} installed and selected in {names}" : $"theme already in place ({names})");
    }

    private static bool CopyExtension(InstallRun r, string from, string to)
    {
        bool same = Directory.EnumerateFiles(from, "*", SearchOption.AllDirectories).All(file =>
            Path.Combine(to, Path.GetRelativePath(from, file)) is var there && File.Exists(there) && Read(there).AsSpan().SequenceEqual(Read(file)));
        if (same) return false;
        r.Backup(to);
        r.Say($"copy the theme extension to {to}");
        if (!r.DryRun) CopyFolder(from, to);
        return true;
    }

    private static bool ListExtension(InstallRun r, Editor editor, string extensions, JsonObject info, string from)
    {
        string index = Path.Combine(extensions, "extensions.json"), id = info["id"]!.GetValue<string>(), version = info["version"]!.GetValue<string>();
        string folder = info["installFolder"]!.GetValue<string>(), there = Path.Combine(extensions, folder);
        if (!File.Exists(index)) return false;
        JsonArray entries;
        try
        {
            string text = SettingsText.Load(index).Text;
            entries = JsonNode.Parse(text == "" ? "[]" : text) as JsonArray ?? throw new JsonException("not a list");
        }
        catch (JsonException)
        {
            r.Notes.Add($"{editor.Label}: its extension list ({index}) could not be read, so the theme was not added to it. "
                        + $"Install {Path.Combine(from, info["vsix"]!.GetValue<string>())} from the Extensions view (... > Install from VSIX).");
            return false;
        }
        bool Ours(JsonNode? e) => string.Equals(((e as JsonObject)?["identifier"] as JsonObject)?["id"]?.ToString(), id, StringComparison.OrdinalIgnoreCase);
        if (entries.Any(e => Ours(e) && e!["version"]?.ToString() == version)) return false;
        entries.RemoveAll(Ours);
        entries.Add(new JsonObject
        {
            ["identifier"] = new JsonObject { ["id"] = id }, ["version"] = version,
            ["location"] = new JsonObject { ["$mid"] = 1, ["path"] = "/" + (char.ToLowerInvariant(there[0]) + there[1..]).Replace('\\', '/'), ["scheme"] = "file" },
            ["relativeLocation"] = folder,
            ["metadata"] = new JsonObject { ["installedTimestamp"] = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(), ["source"] = "vsix", ["pinned"] = true },
        });
        return r.Write(index, Output.Utf8(entries.ToJsonString()), $"add the theme to {editor.Label}'s extension list ({index})");
    }

    /// <summary>settings.json: workbench.colorTheme (and the dark-mode choice, if VS Code follows Windows' mode).</summary>
    private static bool SelectTheme(InstallRun r, Editor editor, string settings, string label)
    {
        var file = SettingsText.Load(settings);
        try
        {
            string text = JsonComments.Set(file.Text, "workbench.colorTheme", label);
            if (JsonComments.Get(file.Text, "window.autoDetectColorScheme")?.GetValueKind() == JsonValueKind.True)
            {
                text = JsonComments.Set(text, "workbench.preferredDarkColorTheme", label);
                r.Notes.Add($"{editor.Label} follows Windows' light/dark mode, so the theme was also set as its dark-mode theme. "
                            + "If Windows is in light mode VS Code shows its light theme instead.");
            }
            return r.Write(settings, (file with { Text = text }).Encode(), $"set \"workbench.colorTheme\": \"{label}\" in {settings} (everything else is kept)");
        }
        catch (FormatException)
        {
            r.Manual.Add($"{editor.Label}: its settings file ({settings}) is not readable as settings, so it was left alone. "
                         + $"Pick the theme yourself: Ctrl+K Ctrl+T > {label}.");
            return false;
        }
    }

    // ====================================================================== Notepad++
    /// <summary>An XML start tag with one attribute set (added before the closing bracket if it is not there).</summary>
    private static string Attribute(string tag, string name, string value)
    {
        value = value.Replace("&", "&amp;").Replace("\"", "&quot;").Replace("<", "&lt;");
        var there = new Regex(@"(\s" + Regex.Escape(name) + @"\s*=\s*)""[^""]*""");
        if (there.IsMatch(tag)) return there.Replace(tag, m => $"{m.Groups[1].Value}\"{value}\"", 1);
        return tag.Insert(Regex.Match(tag, @"\s*/?>$").Index, $" {name}=\"{value}\"");
    }

    /// <summary>
    /// config.xml with the theme chosen, and what was done. Only two elements are touched: GUIConfig stylerTheme (the theme's
    /// path) and GUIConfig DarkMode (dark mode on, our window colours as the customised tone, our theme as the dark-mode
    /// theme). A Notepad++ too old to have DarkMode gets the first only.
    /// </summary>
    private static (string Text, string Did) NotepadConfig(SettingsText file, string themePath, string themeFile, JsonObject dark)
    {
        string text = file.Text;
        var styler = Regex.Match(text, @"<GUIConfig\s+name=""stylerTheme""[^>]*>");
        if (styler.Success) text = text[..styler.Index] + Attribute(styler.Value, "path", themePath) + text[(styler.Index + styler.Length)..];
        else
        {
            var end = Regex.Match(text, @"([ \t]*)</GUIConfigs>");
            if (!end.Success) throw new FormatException("config.xml has no GUIConfigs section");
            text = text.Insert(end.Index, end.Groups[1].Value + "    " + Attribute("<GUIConfig name=\"stylerTheme\" />", "path", themePath) + file.NewLine);
        }
        var mode = Regex.Match(text, @"<GUIConfig\s+name=""DarkMode""[^>]*>");
        if (!mode.Success) return (text, "theme selected; this Notepad++ has no dark mode setting: its menus and bars keep their own colours");
        string tag = mode.Value;
        bool followsWindows = Regex.IsMatch(tag, @"\senableWindowsMode\s*=\s*""yes""");
        if (!followsWindows) tag = Attribute(tag, "enable", "yes");
        foreach (var (name, value) in dark) tag = Attribute(tag, name, value!.ToString());
        tag = Attribute(tag, "darkThemeName", themeFile);
        if (followsWindows) tag = Attribute(tag, "lightThemeName", themeFile);          // Windows' light/dark mode: our theme for both
        return (text[..mode.Index] + tag + text[(mode.Index + mode.Length)..],
            "theme selected; " + (followsWindows ? "set for both of Windows' modes" : "dark mode on with the theme's window colours"));
    }

    public static InstallResult Notepad(InstallRun r)
    {
        string? exe = FindProgram(@"Notepad++\notepad++.exe");
        string settings = Env("THEME_NPP_APPDATA") is { Length: > 0 } named ? named : Path.Combine(Env("APPDATA"), "Notepad++");
        if (exe == null && !Directory.Exists(settings)) return new("skipped", "Notepad++ not installed");
        string from = Path.Combine(r.Build, "notepadpp");
        if (!File.Exists(Path.Combine(from, "npp.json"))) return NotBuilt(r, "Notepad++", "notepadpp");
        var info = ReadJson(Path.Combine(from, "npp.json"));
        string file = info["file"]!.GetValue<string>();
        string steps = $"Settings > Style Configurator > Select theme > {Path.GetFileNameWithoutExtension(file)} > Save & Close "
                       + "(and Settings > Preferences > Dark Mode to turn dark mode on).";
        if (exe != null && Path.GetDirectoryName(exe)! is var program && File.Exists(Path.Combine(program, "doLocalConf.xml")))
        {
            r.Manual.Add("Notepad++ keeps its settings in its own program folder (portable set-up), which this script does not write to. "
                         + $"Copy {Path.Combine(from, file)} into {Path.Combine(program, "themes")} yourself, then: {steps}");
            return new("by hand", "portable set-up: theme file ready, see below");
        }
        string there = Path.Combine(settings, "themes", file), config = Path.Combine(settings, "config.xml"), cloud = Path.Combine(settings, "cloud", "choice");
        bool copied = r.Copy(Path.Combine(from, file), there, $"copy the theme to {there}");
        if (!File.Exists(config))
        {
            r.Manual.Add("Notepad++: open it once so it creates its settings, close it, then apply the theme again. Or pick it yourself - " + steps);
            return new("by hand", "theme file copied; Notepad++ has no settings file yet");
        }
        if (File.Exists(cloud) && SettingsText.Load(cloud).Text.Trim() != "")
        {
            r.Manual.Add("Notepad++ keeps its settings in a cloud folder you chose, which this script leaves alone. Notepad++: " + steps);
            return new("by hand", "theme file copied; settings are in a cloud folder");
        }
        var old = SettingsText.Load(config);
        string text, did;
        try { (text, did) = NotepadConfig(old, there, file, info["darkMode"]!.AsObject()); }
        catch (FormatException e)
        {
            r.Manual.Add("Notepad++: " + steps);
            return new("failed", $"theme file copied; {e.Message}");
        }
        if (text == old.Text) return new("done", copied ? "theme file updated (already selected)" : "theme already selected");
        if (r.Options.Running.Contains("notepad++"))
        {
            // Notepad++ writes config.xml again when it closes, which would undo an edit made now. It is never closed here.
            r.Say("leave config.xml alone: Notepad++ is open (your open documents are not touched)");
            r.Manual.Add("Notepad++ is open, so its settings were left alone (nothing of yours was closed or changed). Either close it "
                         + $"yourself and run  Setup-Theme.ps1 -Theme {r.Slug} -Only NotepadPP  again, or pick the theme by hand - {steps}");
            return new("by hand", "theme file copied; Notepad++ is open, so the theme is not selected yet");
        }
        r.Write(config, (old with { Text = text }).Encode(), $"select the theme in {config} ({did})");
        r.Notes.Add("Notepad++: only its colours change. Your open and unsaved documents (its session and backup files) are not touched.");
        return new("done", $"{info["name"]!.GetValue<string>()} theme copied and selected ({did})");
    }
}
