using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder;

/// <summary>
/// The lock screen picture, build\&lt;theme&gt;\lockscreen\lockscreen_2560x1440.jpg (and lockscreen_3840x2160.jpg when the
/// source is large enough), and lockscreen.json for the LockScreen part of Setup-Theme.ps1.
///
/// Where the picture comes from, first one found:
///   1. the theme's backdrop still (the one LOCKSCREEN_STILL in theme.jsonc names, else the frame the app themes use)
///   2. the same frame taken from the backdrop video with ffmpeg (THEME_FFMPEG, ffmpeg\ffmpeg.exe in the library, or PATH).
///      This is also used when the still is smaller than 2560x1440 (made as a quick preview) and the video is not.
///   3. any other still_*.png in the backdrop folder
/// A theme made from a picture of 3840x2160 or more (the theme creator's) also gets the larger size, cut from that
/// picture. Nothing is ever enlarged: Windows scales the lock screen picture to the screen itself. A source smaller than
/// 2560x1440 gives one picture at its own size (cut to 16:9), named after that size.
///
/// A theme with no backdrop yet gets no picture: the step prints a WARNING and ends normally, and the LockScreen part is
/// then skipped for that theme.
/// </summary>
public sealed class LockScreenPicture(Palette p) : IStep
{
    private const int FramesPerSecond = 30, Quality = 92;
    private static readonly (int Width, int Height) Usual = (2560, 1440), Large = (3840, 2160);

    private static bool Covers((int Width, int Height) picture, (int Width, int Height) size) => picture.Width >= size.Width && picture.Height >= size.Height;

    /// <summary>The number of the frame that a still's name holds.</summary>
    public static int FrameOf(string still) => Regex.Match(Path.GetFileName(still), "[0-9]+") is { Success: true } m ? int.Parse(m.Value, CultureInfo.InvariantCulture) : 0;

    private static string? Ffmpeg(string library) =>
        new[] { Environment.GetEnvironmentVariable("THEME_FFMPEG") ?? "", Path.Combine(library, "ffmpeg", "ffmpeg.exe") }
            .Concat((Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries)
                .Select(folder => Path.Combine(folder.Trim('"'), OperatingSystem.IsWindows() ? "ffmpeg.exe" : "ffmpeg")))
            .FirstOrDefault(File.Exists);

    /// <summary>One frame of the video, or its first when it is shorter than that; null when it could not be made.</summary>
    private static Picture? VideoFrame(string video, int frame, string library, string folder)
    {
        if (Ffmpeg(library) is not { } ffmpeg) return null;
        string made = Path.Combine(folder, "_frame.png");
        try
        {
            foreach (double at in new[] { (double)frame / FramesPerSecond, 0 })
            {
                var start = new ProcessStartInfo(ffmpeg) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true };
                foreach (string arg in new[] { "-hide_banner", "-loglevel", "quiet", "-nostdin", "-y", "-threads", "1", "-ss", at.ToString("F3", CultureInfo.InvariantCulture),
                                               "-i", video, "-frames:v", "1", made }) start.ArgumentList.Add(arg);
                using (var process = Process.Start(start)!) process.WaitForExit();
                if (File.Exists(made) && new FileInfo(made).Length > 0) return Picture.Load(made);
            }
            return null;
        }
        finally { File.Delete(made); }
    }

    private (Picture Picture, string From)? Source(string build, string folder)
    {
        string still = Output.Backdrop(build, p.LockScreenStill), video = Output.Backdrop(build, p.BackdropVideo);
        (Picture, string)? small = null;                          // a quick small still: the video may be better
        if (File.Exists(still))
        {
            small = (Picture.Load(still), "backdrop still " + Path.GetFileName(still));
            if (Covers((small.Value.Item1.Width, small.Value.Item1.Height), Usual)) return small;
        }
        if (File.Exists(video) && VideoFrame(video, FrameOf(still), Output.Library(build), folder) is { } frame && (small is null || frame.Width > small.Value.Item1.Width))
            return (frame, $"frame {FrameOf(still)} of {p.BackdropVideo}");
        if (small is not null) return small;
        string[] others = Directory.Exists(Path.Combine(build, "backdrop"))
            ? [.. Directory.GetFiles(Path.Combine(build, "backdrop"), "still_*.png").Order(StringComparer.Ordinal)] : [];
        return others.Length > 0 ? (Picture.Load(others[others.Length / 2]), "backdrop still " + Path.GetFileName(others[others.Length / 2])) : null;
    }

    /// <summary>A user theme's own picture when it is big enough for the large size.</summary>
    private Picture? LargeSource(string build)
    {
        string theme = Path.Combine(Output.Library(build), "themes", p.Slug), facts = Path.Combine(theme, "user_theme.json");
        if (!File.Exists(facts)) return null;
        try
        {
            var backdrop = JsonNode.Parse(File.ReadAllText(facts))?["backdrop"];
            if (backdrop?["kind"]?.ToString() != "picture" || backdrop["file"]?.ToString() is not { Length: > 0 } file) return null;
            string path = Path.Combine([theme, .. file.Split('/')]);
            return Picture.SizeOf(path) is { } size && Covers(size, Large) ? Picture.Load(path) : null;
        }
        catch (Exception e) when (e is IOException or JsonException or InvalidDataException or InvalidOperationException) { return null; }
    }

    public void Build(string build, Action<string> say)
    {
        string folder = Output.Emptied(build, "lockscreen");                // nothing stale from an earlier backdrop
        if (Source(build, folder) is not var (picture, from))
        {
            say($"WARNING: {p.Name}: no backdrop still or video yet, so no lock screen picture was made (build the backdrop, then run this step again)");
            return;
        }
        var own = (picture.Width, picture.Height);
        int width = Math.Min(picture.Width, picture.Height * 16 / 9) / 2 * 2;
        var files = new JsonArray();
        foreach (var size in Covers(own, Usual) ? [Usual, Large] : new[] { (Width: width, Height: width * 9 / 16) })
        {
            if ((Covers(own, size) ? picture : LargeSource(build)) is not { } source) continue;
            string name = $"lockscreen_{size.Width}x{size.Height}.jpg";
            source.Cover(size.Width, size.Height).SaveJpeg(Path.Combine(folder, name), Quality, fullColour: true);
            files.Add(new JsonObject { ["file"] = name, ["width"] = size.Width, ["height"] = size.Height });
        }
        Output.Json(Path.Combine(folder, "lockscreen.json"), new JsonObject { ["name"] = p.Name, ["slug"] = p.Slug, ["source"] = from, ["files"] = files });
        say($"lock screen picture for {p.Name} from {from}: {string.Join(", ", files.Select(f => f!["file"]))}");
    }
}
