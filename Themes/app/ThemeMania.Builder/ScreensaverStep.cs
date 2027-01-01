using System.Diagnostics;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder;

/// <summary>
/// The screensaver step: the shared ThemeMania.scr when it is out of date, and the theme's
/// build\&lt;theme&gt;\screensaver\screensaver.json, which says what the screensaver plays for the theme.
/// </summary>
public sealed class ScreensaverStep(Palette p) : IStep
{
    public void Build(string build, Action<string> say)
    {
        if (!ScreensaverProgram.Make(Output.Library(build), out string said)) said = "WARNING: no screensaver program: " + said;
        say(said);
        string pictures = Path.Combine(build, "lockscreen", "lockscreen.json"), video = "backdrop/" + p.BackdropVideo;
        string? picture = File.Exists(pictures) ? JsonNode.Parse(File.ReadAllText(pictures))?["files"]?.AsArray().FirstOrDefault()?["file"]?.ToString() : null;
        var info = new JsonObject
        {
            ["name"] = p.Name, ["slug"] = p.Slug,
            ["video"] = video,                                                          // inside the build folder; may not be here yet
            ["picture"] = picture is null ? "" : "lockscreen/" + picture,               // shown until the video starts, or alone
            ["background"] = p.Bg0.Hex()[1..],
        };
        Output.Json(Path.Combine(Directory.CreateDirectory(Path.Combine(build, "screensaver")).FullName, "screensaver.json"), info);
        bool have = File.Exists(Output.Backdrop(build, p.BackdropVideo));
        if (!have && picture is null)
            say($"WARNING: {p.Name} has no backdrop video and no lock screen picture yet: its screensaver would show a plain colour");
        say($"screensaver for {p.Name}: {(have ? "video" : "no video yet")}, {(picture is null ? "no picture" : "picture")}, background {p.Bg0.Hex()}");
    }
}

/// <summary>
/// shared\screensaver\ThemeMania.scr, one program for every theme, made from ThemeMania.cs beside it with csc.exe of
/// .NET Framework 4, which is part of Windows (nothing is downloaded).
/// </summary>
public static class ScreensaverProgram
{
    private static readonly string[] Uses = ["System.dll", "System.Core.dll", "System.Drawing.dll", "System.Windows.Forms.dll", "Microsoft.CSharp.dll"];

    private static string? Compiler() => new[] { "Framework64", "Framework" }
        .Select(kind => Path.Combine(Environment.GetEnvironmentVariable("WINDIR") is { Length: > 0 } windows ? windows : @"C:\Windows",
            "Microsoft.NET", kind, "v4.0.30319", "csc.exe")).FirstOrDefault(File.Exists);

    /// <summary>Makes the program when it is missing or older than its source. False when that could not be done; <paramref name="said"/> has why.</summary>
    public static bool Make(string library, out string said)
    {
        string folder = Path.Combine(library, "shared", "screensaver"), source = Path.Combine(folder, "ThemeMania.cs"), program = Path.Combine(folder, "ThemeMania.scr");
        if (File.Exists(program) && (!File.Exists(source) || File.GetLastWriteTimeUtc(source) <= File.GetLastWriteTimeUtc(program)))
        {
            said = $"{program} is up to date";
            return true;
        }
        said = !File.Exists(source) ? $"{source} is missing" : "the C# compiler of .NET Framework 4 (csc.exe) was not found in the Windows folder";
        if (!File.Exists(source) || Compiler() is not { } compiler) return false;
        string made = program + ".new";
        var start = new ProcessStartInfo(compiler) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true };
        foreach (string arg in new[] { "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+", "/warn:3", "/out:" + made }
            .Concat(Uses.Select(file => "/r:" + file)).Append(source)) start.ArgumentList.Add(arg);
        using var process = Process.Start(start)!;
        string printed = process.StandardOutput.ReadToEnd();                   // csc says what is wrong on standard output
        process.WaitForExit();
        if (process.ExitCode != 0 || !File.Exists(made))
        {
            File.Delete(made);
            said = "csc.exe could not compile it:\n" + printed.Trim();
            return false;
        }
        File.Move(made, program, overwrite: true);
        said = $"compiled {program}";
        return true;
    }
}
