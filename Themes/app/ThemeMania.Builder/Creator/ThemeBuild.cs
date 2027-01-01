using System.ComponentModel;
using System.Diagnostics;
using System.Text;
using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Creator;

/// <summary>The engine's Python: the program, and what goes before the name of a script.</summary>
public sealed record Python(string Program, params string[] Before);

/// <summary>Which of the files that installing needs were not made, and whether all text on the bars can be read.</summary>
public sealed record BuildResult(IReadOnlyList<string> Missing, bool Readable);

/// <summary>Builds a theme the user made, completely: every step of Build-Theme.ps1, one at a time. Theme Mania's own have backdrops that take hours to render.</summary>
public sealed class ThemeBuild(ThemeLibrary library, Python python)
{
    private static readonly (string Id, string Text)[] Steps =
    [
        ("info", "Reading the theme"), ("backdrop", "Making the backdrop"), ("artwork", "Drawing the window artwork"), ("skin", "Building the window skin"),
        ("cursor", "Making the cursor"), ("icons", "Making the icons"), ("sounds", "Making the sounds"), ("edge", "Making the Edge theme"),
        ("opus", "Making the Directory Opus theme"), ("chrome", "Making the Chrome theme"), ("firefox", "Making the Firefox theme"), ("vscode", "Making the VS Code theme"),
        ("notepadpp", "Making the Notepad++ theme"), ("lockscreen", "Making the lock screen picture"), ("screensaver", "Making the screensaver"),
    ];

    /// <param name="progress">told before each step, and once at the end: how many are done, of how many, and what comes now</param>
    /// <param name="say">told each line the steps print</param>
    public BuildResult Build(string slug, Action<int, int, string> progress, Action<string> say, CancellationToken cancel = default)
    {
        string name = UserThemes.Words(new UserThemes(library).Load(slug)["name"]), build = library.Build(slug);
        for (int i = 0; i < Steps.Length; i++)
        {
            cancel.ThrowIfCancellationRequested();
            var (id, text) = Steps[i];
            progress(i, Steps.Length, text);
            say($"== {text}");
            try
            {
                if (id == "backdrop") new UserBackdrop(library, slug).Build(say, cancel: cancel);
                else if (id == "sounds") Sounds(slug, say, cancel);
                else Program.Steps[id](library.Palette(slug)).Build(build, say);
            }
            catch (Exception e) when (e is not OperationCanceledException)
            {
                say(e is ThemeException ? e.Message : e.ToString());
                say("");
                say($"The '{id}' step failed.");
                throw new ThemeException($"The build stopped at “{text}”. The details are in the log below. Press Back to change something, or Build again.");
            }
        }
        progress(Steps.Length, Steps.Length, "Finished");
        string[] needed =
        [
            "theme.json", $"{name}.wba", $"{name}.CursorFX", $"backdrop/{UserTheme.Still}", $"backdrop/{name} Backdrop.mp4", "icons/out/system", "sounds/scheme.json",
            "edge_theme/manifest.json", "opus/opus.json", "chrome_theme/manifest.json", "firefox/firefox.json", "vscode/vscode.json", "notepadpp/npp.json",
            "lockscreen/lockscreen.json", "screensaver/screensaver.json",
        ];
        return new([.. needed.Select(f => f.Replace('/', Path.DirectorySeparatorChar)).Where(f => !Path.Exists(Path.Combine(build, f)))], BarContrast.Check(library.Palette(slug), build, say));
    }

    /// <summary>The sound design of one of Theme Mania's own themes, built under this theme's name. The sound scripts are Python.</summary>
    public static string SoundScript(ThemeLibrary library, string slug)
    {
        string wanted = UserThemes.Words(new UserThemes(library).Load(slug)["sounds"]);
        return library.Slugs().Where(library.IsOwnTheme).OrderBy(s => s == wanted ? 0 : s == UserTheme.DefaultSounds ? 1 : 2).Select(s => Path.Combine(library.Folder(s), "sounds.py"))
            .FirstOrDefault(File.Exists) ?? throw new ThemeException("No sound design was found in the library's own themes.");
    }

    private void Sounds(string slug, Action<string> say, CancellationToken cancel)
    {
        string script = SoundScript(library, slug);
        say($"sound design: {Path.GetFileName(Path.GetDirectoryName(script))}");
        var start = new ProcessStartInfo(python.Program, [.. python.Before, script])
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = library.Root, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        (start.Environment["THEME"], start.Environment["PYTHONIOENCODING"]) = (slug, "utf-8");
        using var process = new Process { StartInfo = start };
        void Line(object _, DataReceivedEventArgs line) { if (line.Data is { } text && text.Trim() != "") lock (start) say(text.TrimEnd()); }
        process.OutputDataReceived += Line;
        process.ErrorDataReceived += Line;
        try { process.Start(); }
        catch (Win32Exception e) { throw new ThemeException($"The engine's Python could not be started ({e.Message})."); }
        process.StandardInput.Close();
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        using (cancel.Register(() => Moving.Ffmpeg.Kill(process))) process.WaitForExit();
        cancel.ThrowIfCancellationRequested();
        if (process.ExitCode != 0) throw new ThemeException($"The sounds could not be made (exit {process.ExitCode}).");
    }
}
