using ThemeMania.Builder.Setup;

namespace ThemeMania.Builder;

/// <summary>
/// The parts of the theme engine that are C#. Build-Theme.ps1 and Setup-Theme.ps1 run it; the other parts are still Python,
/// in engine\, and PLAN.md says what moves next.
///
/// Build steps: palette.json in the theme's build folder (written by the info step) is read, and the step's own folder is
/// written beside it.
///   ThemeManiaBuilder artwork|skin|cursor|icons|edge|opus|chrome|firefox|vscode|notepadpp|lockscreen|screensaver &lt;build folder&gt;
/// The skin uses the artwork and a still of the backdrop, so those steps go first.
///
/// The icons of this PC's own programs alone, which Setup-Theme.ps1 collects on a PC the theme was not built on:
///   ThemeManiaBuilder app-icons &lt;build folder&gt;
///
/// Steam: the theme is made from the installed Steam's own stylesheets, and then chosen in Millennium's settings.
///   ThemeManiaBuilder steam &lt;build folder&gt; &lt;Steam folder&gt;
///   ThemeManiaBuilder steam-select &lt;build folder&gt; &lt;Millennium's config.json&gt;
///
/// Windows Terminal: its settings with the theme added, written to another file.
///   ThemeManiaBuilder terminal &lt;build folder&gt; &lt;settings.json in&gt; &lt;settings.json out&gt;
///
/// Putting a built part in place. It says what it does, then one last line: RESULT {"status", "note", "manual", "notes"}.
///   ThemeManiaBuilder install chrome|firefox|vscode|notepadpp|lockscreen|screensaver --library &lt;folder&gt; --theme &lt;slug&gt;
///                     --backup &lt;folder&gt; [--dry-run] [--running "name,name"] [--report &lt;file&gt;] [--monitors all|primary]
///   ThemeManiaBuilder restore screensaver [--dry-run]            puts back the screensaver that was set before
/// </summary>
public static class Program
{
    public static IReadOnlyDictionary<string, Func<Palette, IStep>> Steps { get; } = new Dictionary<string, Func<Palette, IStep>>
    {
        ["artwork"] = p => new Art.Artwork(p),
        ["skin"] = p => new Skin.WindowSkin(p),
        ["cursor"] = p => new Art.CursorTheme(p),
        ["icons"] = p => new Art.SystemIcons(p),
        ["edge"] = p => new EdgeTheme(p),
        ["opus"] = p => new OpusTheme(p),
        ["chrome"] = p => new ChromeTheme(p),
        ["firefox"] = p => new FirefoxTheme(p),
        ["vscode"] = p => new VsCodeTheme(p),
        ["notepadpp"] = p => new NotepadTheme(p),
        ["lockscreen"] = p => new LockScreenPicture(p),
        ["screensaver"] = p => new ScreensaverStep(p),
    };

    private static IReadOnlyDictionary<string, Func<InstallRun, InstallResult>> Parts { get; } = new Dictionary<string, Func<InstallRun, InstallResult>>
    {
        ["chrome"] = AppThemes.Chrome,
        ["firefox"] = AppThemes.Firefox,
        ["vscode"] = AppThemes.VsCode,
        ["notepadpp"] = AppThemes.Notepad,
        ["lockscreen"] = r => DesktopParts.LockScreen(r, Desktop()),
        ["screensaver"] = r => DesktopParts.Screensaver(r, Desktop()),
    };

    private static IDesktop Desktop() =>
        InstallRun.Env("THEME_WIN_STATE") is { Length: > 0 } file ? new FileDesktop(file)
        : OperatingSystem.IsWindows() ? new WindowsDesktop() : throw new PlatformNotSupportedException("this part needs Windows");

    public static int Main(string[] args) => Run(args, Console.WriteLine);

    public static int Run(string[] args, Action<string> print)
    {
        try
        {
            switch (args)
            {
                case [var step, var build] when Steps.TryGetValue(step, out var make):
                    build = Path.GetFullPath(build);
                    make(Palette.Load(Path.Combine(build, "palette.json"))).Build(build, print);
                    return 0;
                case ["app-icons", var build]:
                    build = Path.GetFullPath(build);
                    new Art.AppIcons(Palette.Load(Path.Combine(build, "palette.json"))).Build(build, print);
                    return 0;
                case ["terminal", var build, var from, var to]:
                    TerminalTheme.Add(Palette.Load(Path.Combine(build, "palette.json")), from, to);
                    print($"written {to}");
                    return 0;
                case ["steam", var build, var steam]:
                    build = Path.GetFullPath(build);
                    new SteamTheme(Palette.Load(Path.Combine(build, "palette.json"))).Build(build, steam, print);
                    return 0;
                case ["steam-select", var build, var config]:
                    new SteamTheme(Palette.Load(Path.Combine(build, "palette.json"))).Select(config);
                    return 0;
                case ["install", var part, .. var more] when Parts.TryGetValue(part, out var install) && Options(more) is { Library: not "", Theme: not "", Backup: not "" } options:
                    return Install(options, install, print);
                case ["restore", "screensaver", .. var more] when Options(more) is { } options:
                    return Install(options, r => DesktopParts.Restore(r, Desktop()), print);
            }
            Console.Error.WriteLine("ThemeManiaBuilder is run by Build-Theme.ps1 and Setup-Theme.ps1. It was not given something it can do: " + string.Join(' ', args));
            return 2;
        }
        catch (Exception e)
        {
            print($"{args[0]}: {e.Message}");                       // standard output: the last lines of it are what a build shows
            Console.Error.WriteLine(e);
            return 1;
        }
    }

    private static int Install(InstallOptions options, Func<InstallRun, InstallResult> part, Action<string> print)
    {
        var run = new InstallRun(options, print);
        InstallResult result;
        try { result = part(run); }
        catch (Exception e) { result = new("failed", $"{e.GetType().Name}: {e.Message}"); }        // the setup needs its last line whatever went wrong
        run.Finish(result);
        return 0;
    }

    /// <summary>The options after the part's name; null when one of them is not known or has no value.</summary>
    private static InstallOptions? Options(string[] args)
    {
        var options = new InstallOptions("", "", "", false, new HashSet<string>());
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--dry-run")
            {
                options = options with { DryRun = true };
                continue;
            }
            if (i + 1 == args.Length) return null;
            string value = args[++i];
            switch (args[i - 1])
            {
                case "--library": options = options with { Library = Path.GetFullPath(value) }; break;
                case "--theme": options = options with { Theme = value.ToLowerInvariant() }; break;
                case "--backup": options = options with { Backup = value }; break;
                case "--report": options = options with { Report = value }; break;
                case "--monitors" when value is "all" or "primary": options = options with { PrimaryMonitor = value == "primary" }; break;
                case "--running":
                    options = options with { Running = value.Split(',', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries)
                        .ToHashSet(StringComparer.OrdinalIgnoreCase) };
                    break;
                default: return null;
            }
        }
        return options;
    }
}
