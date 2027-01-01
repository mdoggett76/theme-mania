using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using static ThemeMania.Builder.Setup.InstallRun;

namespace ThemeMania.Builder.Setup;

/// <summary>When the screensaver starts.</summary>
/// <param name="Ours">The Theme Mania screensaver is the one Windows has.</param>
/// <param name="Minutes">The wait, in whole minutes; null when none is set.</param>
/// <param name="Never">It is switched off.</param>
/// <param name="Fixed">A policy on this PC decides it.</param>
public sealed record ScreensaverDelay(bool Ours, int? Minutes, bool Never, bool Fixed);

/// <summary>
/// The LockScreen and Screensaver parts of Setup-Theme.ps1: everything about them that can be decided and done without
/// Windows' lock screen call (which only PowerShell can make: engine\set_lockscreen.ps1).
///
/// Lock screen: picks the picture that fits the main screen (build\&lt;theme&gt;\lockscreen\) and reads the report that
/// set_lockscreen.ps1 -Report gave: a policy that fixes the picture means "by hand"; Windows Spotlight and the sign-in
/// screen switch are explained in the notes. It changes nothing itself.
///
/// Screensaver: copies shared\screensaver\ThemeMania.scr to %LOCALAPPDATA%\ThemeMania\Screensaver, writes screensaver.ini
/// beside it (the theme's video, picture, background colour, which monitors), and points Windows at it: HKCU\Control
/// Panel\Desktop SCRNSAVE.EXE, ScreenSaveActive = 1 (0 for "never"), and ScreenSaveTimeOut: the delay asked for, else the wait
/// Windows has, else 600. The delay can also be changed by itself (<see cref="SetDelay"/>), which the app does. The values that
/// were there are written to previous.json beside the program and to the backup folder first.
///
/// Tests point these somewhere else; nothing else should:
///   THEME_WIN_STATE     a JSON file that stands for Windows (<see cref="FileDesktop"/>)
///   THEME_WIN_BUILD     instead of build\&lt;theme&gt;
///   THEME_SCR_HOME      instead of %LOCALAPPDATA%\ThemeMania\Screensaver
///   THEME_SCR_PROGRAM   instead of shared\screensaver\ThemeMania.scr
/// </summary>
public static class DesktopParts
{
    private const string Saver = "SCRNSAVE.EXE", Active = "ScreenSaveActive", Wait = "ScreenSaveTimeOut";
    private const string Ours = "ThemeMania.scr";
    private const int DefaultWait = 600;                    // seconds, used only when Windows has no wait set

    private static string BuildOf(InstallRun r) => Env("THEME_WIN_BUILD") is { Length: > 0 } named ? named : r.Build;

    // ====================================================================== lock screen
    public sealed record Picture(string File, int Width, int Height);

    /// <summary>The smallest picture that covers the screen, else the largest there is.</summary>
    public static Picture? Pick(IEnumerable<Picture> pictures, (int Width, int Height) screen)
    {
        Picture[] bySize = [.. pictures.OrderBy(f => f.Width * f.Height)];
        return bySize.FirstOrDefault(f => f.Width >= screen.Width && f.Height >= screen.Height) ?? bySize.LastOrDefault();
    }

    private static JsonObject ReadReport(string path)
    {
        try { return path == "" ? [] : ReadJson(path); }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return []; }
    }

    private static string FileNameOf(string path) => path[(path.LastIndexOfAny(['\\', '/']) + 1)..];

    public static InstallResult LockScreen(InstallRun r, IDesktop desktop)
    {
        string from = Path.Combine(BuildOf(r), "lockscreen"), facts = Path.Combine(from, "lockscreen.json");
        if (!File.Exists(facts))
            return new("skipped", $"no lock screen picture built (Build-Theme.ps1 -Theme {r.Slug} -Only lockscreen; it needs the backdrop)");
        var info = ReadJson(facts);
        var built = (info["files"] as JsonArray ?? []).Select(f => new Picture(f!["file"]!.GetValue<string>(), f["width"]!.GetValue<int>(), f["height"]!.GetValue<int>()));
        if (Pick(built.Where(f => File.Exists(Path.Combine(from, f.File))), desktop.Screen) is not { } pick)
            return new("skipped", "no lock screen picture built yet (the theme's backdrop has not been made)");
        string image = Path.Combine(from, pick.File);
        string byHand = "Lock screen: Settings > Personalisation > Lock screen > Personalise your lock screen > Picture > "
                        + $"Browse photos, and choose {image}";

        var report = ReadReport(r.Options.Report);
        bool? Says(string name) => report[name] is JsonValue v && v.TryGetValue(out bool yes) ? yes : null;
        bool Is(string name) => Says(name) == true;
        string policyImage = report["policyImage"]?.ToString() ?? "";
        if (Is("noLockScreen")) return new("skipped", "the lock screen is switched off on this PC by a policy");
        if (policyImage != "" || Is("policyNoChange"))
        {
            r.Manual.Add($"Lock screen: a policy on this PC fixes the lock screen picture{(policyImage != "" ? $" ({policyImage})" : "")}"
                         + $", so it was left alone. The theme's picture is {image}.");
            return new("by hand", "the lock screen picture is fixed by a policy on this PC");
        }
        if (Says("available") == false)
        {
            r.Manual.Add(byHand + ".");
            return new("by hand", "Windows' lock screen call is not available here: picture ready, see below");
        }
        if (Is("spotlight"))
            r.Notes.Add("Lock screen: Windows Spotlight was showing its own changing pictures there. Setting a picture switches "
                        + "the lock screen to Picture; to have Spotlight back, choose \"Windows spotlight\" in Settings > "
                        + "Personalisation > Lock screen > Personalise your lock screen.");
        const string Switch = "\"Show the lock screen background picture on the sign-in screen\"";
        if (Is("signinPolicyOff"))
            r.Notes.Add("Sign-in screen: a policy on this PC keeps the lock screen picture off the sign-in screen. Left as it is.");
        else if (Is("signinHidden"))
            r.Notes.Add($"Sign-in screen: it does not show the lock screen picture, because {Switch} is off (Settings > "
                        + "Personalisation > Lock screen). Left as it is: turn it on there if you want the theme's picture behind "
                        + "the sign-in box too.");
        else if (Says("signinHidden") == false)
            r.Notes.Add($"Sign-in screen: it shows the same picture as the lock screen ({Switch} is on).");
        else if (report.Count > 0)
            r.Notes.Add($"Sign-in screen: it shows the same picture as the lock screen, unless {Switch} has been turned off "
                        + "(Settings > Personalisation > Lock screen). That switch is left as it is.");
        r.Say($"use {image} ({pick.Width}x{pick.Height}) as the lock screen picture");
        return new("apply", $"{info["name"]?.ToString() ?? r.Slug} picture, {pick.Width}x{pick.Height}", image, byHand);
    }

    // ====================================================================== screensaver
    private static string Home => Env("THEME_SCR_HOME") is { Length: > 0 } named ? named : Path.Combine(Env("LOCALAPPDATA"), "ThemeMania", "Screensaver");

    /// <summary>Is this SCRNSAVE.EXE value our screensaver, in its long or its short form.</summary>
    public static bool IsOurs(string? value) => FileNameOf((value ?? "").Trim('"')).ToLowerInvariant() is "thememania.scr" or "themem~1.scr";

    public static string Minutes(int seconds) =>
        seconds / 60.0 is var m ? $"{m.ToString("G6", CultureInfo.InvariantCulture)} minute{(m != 1 ? "s" : "")}" : "";

    private static int? Seconds(string? value) => int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int seconds) ? seconds : null;

    /// <summary>The longest wait Windows' own screensaver settings take, in minutes.</summary>
    public const int LongestDelay = 9999;

    /// <summary>When the screensaver starts, as Windows has it now.</summary>
    public static ScreensaverDelay Delay(IDesktop desktop) => new(
        IsOurs(desktop.Get(Saver)),
        Seconds(desktop.Get(Wait)) is > 0 and var s ? (int)Math.Ceiling(s / 60.0) : null,
        desktop.Get(Active) == "0",
        new[] { Saver, Active, Wait }.Any(name => desktop.Policy(name) is { Length: > 0 }));

    /// <summary>Changes when the screensaver starts, at once. Zero is never; the wait is then kept, for when it is switched on again.</summary>
    public static void SetDelay(IDesktop desktop, int minutes)
    {
        desktop.Set(Active, minutes > 0 ? "1" : "0");
        if (minutes > 0) desktop.Set(Wait, $"{minutes * 60}");
        desktop.Notify(minutes > 0, minutes > 0 ? minutes * 60 : null);
    }

    public static InstallResult Restore(InstallRun r, IDesktop desktop)
    {
        string kept = Path.Combine(Home, "previous.json");
        bool noted = File.Exists(kept);
        if (!noted && !IsOurs(desktop.Get(Saver))) return new("done", "the Theme Mania screensaver is not the one set: nothing to put back");
        var previous = noted ? ReadJson(kept) : [];
        string? Was(string name) => previous[name]?.ToString();
        foreach (string name in new[] { Saver, Active, Wait })
            if (Was(name) is { } old)
            {
                r.Say($"set {name} back to {old}");
                if (!r.DryRun) desktop.Set(name, old);
            }
            else if (name == Saver)                         // there was none: back to "(None)"
            {
                r.Say($"remove {Saver} (no screensaver was set before)");
                if (!r.DryRun) desktop.Delete(name);
            }
            else if (name == Active && desktop.Get(Active) == "0")      // "never" was for ours only
            {
                r.Say($"set {Active} back to 1");
                if (!r.DryRun) desktop.Set(name, "1");
            }                                               // otherwise these two had no value: leave what is there
        string? saver = Was(Saver);
        if (!r.DryRun)
        {
            desktop.Notify(!string.IsNullOrEmpty(saver) && Was(Active) != "0", Seconds(Was(Wait)));
            File.Delete(kept);                              // used: a later undo must not bring this one back again
        }
        return new("done", "previous screensaver put back: " + (string.IsNullOrEmpty(saver) ? "none" : FileNameOf(saver)));
    }

    public static InstallResult Screensaver(InstallRun r, IDesktop desktop)
    {
        string build = BuildOf(r), facts = Path.Combine(build, "screensaver", "screensaver.json");
        if (!File.Exists(facts)) return new("skipped", $"no screensaver built for this theme (Build-Theme.ps1 -Theme {r.Slug} -Only screensaver)");
        var info = ReadJson(facts);
        string Here(string name) => info[name]?.ToString() is { Length: > 0 } file && Path.Combine([build, .. file.Split('/')]) is var full && File.Exists(full) ? full : "";
        string video = Here("video"), picture = Here("picture");
        if (video == "" && picture == "")
            return new("skipped", "the backdrop video isn't on this PC yet (Theme Mania downloads it when you apply the screensaver)");
        if (desktop.Policy(Saver) is { Length: > 0 } forced)
        {
            r.Manual.Add($"Screensaver: a policy on this PC sets the screensaver ({forced}), so it was left alone.");
            return new("by hand", "the screensaver is fixed by a policy on this PC");
        }
        string program = Env("THEME_SCR_PROGRAM") is { Length: > 0 } named ? named : Path.Combine(r.Options.Library, "shared", "screensaver", Ours);
        bool have = File.Exists(program);
        if (!have && r.DryRun) r.Say(@"compile ThemeMania.scr from shared\screensaver\ThemeMania.cs with Windows' own C# compiler");
        else if (!have)
        {
            have = ScreensaverProgram.Make(r.Options.Library, out string said) && File.Exists(program);
            r.Say(said);
            if (!have) return new("skipped", "the screensaver program is missing and could not be made here");
        }

        string target = Path.Combine(Home, Ours);
        bool everywhere = !r.Options.PrimaryMonitor;
        try
        {
            if (have) r.Copy(program, target, $"copy the screensaver program to {target}");
            string ini = string.Join("\r\n",
                "; Written by Theme Mania (the Screensaver part of Setup-Theme.ps1). Replaced when you switch theme.",
                $"Theme={info["name"]}", $"Video={video}", $"Picture={picture}", $"Background={info["background"]?.ToString() ?? "000000"}",
                $"Monitors={(everywhere ? "all" : "primary")}", "");
            r.Write(Path.Combine(Home, "screensaver.ini"), Output.Utf8(ini),
                $"tell it to play {(video != "" ? Path.GetFileName(video) : "the picture " + Path.GetFileName(picture))} "
                + $"on {(everywhere ? "every screen" : "the main screen")} (screensaver.ini)");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            return new("failed", $"could not write to {Home} (is the screensaver running?)");
        }

        string value = target.Contains(' ') ? desktop.ShortPath(target) : target;       // old parts of Windows start it without quotes
        string? saver = desktop.Get(Saver), active = desktop.Get(Active), wait = desktop.Get(Wait);
        bool mine = IsOurs(saver), changed = false;
        if (!mine)                                          // what to go back to: only ever someone else's
        {
            r.Say($"note the screensaver that is set now ({(string.IsNullOrEmpty(saver) ? "none" : FileNameOf(saver))}) in previous.json, for undo");
            if (!r.DryRun)
            {
                var now = new JsonObject { [Saver] = saver, [Active] = active, [Wait] = wait };
                Directory.CreateDirectory(Home);
                Output.Json(Path.Combine(Home, "previous.json"), now, indent: 1);
                Directory.CreateDirectory(r.Options.Backup);
                Output.Json(Path.Combine(r.Options.Backup, "screensaver_previous.json"), now, indent: 1);
            }
        }
        void Change(string name, string to, string what)
        {
            r.Say(what);
            if (!r.DryRun) desktop.Set(name, to);
            changed = true;
        }
        if (!string.Equals(saver, value, StringComparison.OrdinalIgnoreCase))
            Change(Saver, value, $@"make it the Windows screensaver (Control Panel\Desktop {Saver} = {value})");
        // Switched off while it was ours: "never" was chosen, and a change of theme leaves that as it is.
        bool never = r.Options.Delay is { } asked ? asked == 0 : mine && active == "0";
        if (active != (never ? "0" : "1"))
            Change(Active, never ? "0" : "1", never ? $"keep the screensaver from starting by itself ({Active} = 0)" : $"switch the screensaver on ({Active} = 1)");
        int? had = Seconds(wait) is > 0 and var s ? s : null;
        int seconds = r.Options.Delay is > 0 and var minutes ? minutes * 60 : had ?? DefaultWait;
        if (seconds != had)
            Change(Wait, $"{seconds}", $"set the wait to {Minutes(seconds)}" + (r.Options.Delay is > 0 ? "" : " (none was set)"));
        if (changed && !r.DryRun) desktop.Notify(!never, seconds != had ? seconds : null);

        string starts = never ? "never starts by itself" : $"after {Minutes(seconds)}";
        string what = video != "" ? "plays the backdrop video" : "shows the theme's picture (the backdrop video is not on this PC yet)";
        string where = everywhere ? "on every screen" : "on the main screen, the others plain";
        if (never) r.Notes.Add("Screensaver: it never starts by itself, as chosen. Theme Mania's main window has the setting.");
        else r.Notes.Add($"Screensaver: it starts {starts} without mouse or keyboard. If Windows turns the screen off "
                    + "sooner than that (Settings > System > Power > Screen, sleep & hibernate time-outs), you will not see it: "
                    + "make that time longer, or the wait shorter (in Theme Mania's main window).");
        if (video == "")
            r.Notes.Add("Screensaver: apply the theme's animated backdrop (which brings the video), then the screensaver again, to have the video.");
        return new("done", !changed && mine ? $"already set; {what} {where}" : $"Theme Mania screensaver set: {what} {where}, {starts}");
    }
}
