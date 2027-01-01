using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;
using ThemeMania.Builder.Library;
using ThemeMania.Builder.Moving;

namespace ThemeMania.Builder.Creator;

/// <summary>The backdrop step for a theme the user made: from their picture or video to a still and a video of 2560x1440.</summary>
public sealed class UserBackdrop(ThemeLibrary library, string slug)
{
    public const int Width = 2560, Height = 1440, FramesPerSecond = 30;

    private static readonly string Fit = $"scale={Width}:{Height}:force_original_aspect_ratio=increase:flags=lanczos,crop={Width}:{Height},setsar=1";

    private readonly JsonObject _theme = new UserThemes(library).Load(slug);

    /// <param name="render">make the video again even if there is one</param>
    public void Build(Action<string> say, bool render = false, CancellationToken cancel = default)
    {
        string source = new UserThemes(library).Source(_theme), folder = Path.Combine(library.Build(slug), "backdrop");
        var backdrop = _theme["backdrop"]!.AsObject();
        bool isPicture = UserThemes.Words(backdrop["kind"]) == "picture";
        if (!File.Exists(source)) throw new ThemeException($"The theme's source {(isPicture ? "picture" : "video")} is missing: {source}");
        string video = Path.Combine(folder, $"{UserThemes.Words(_theme["name"])} Backdrop.mp4"), still = Path.Combine(folder, UserTheme.Still), sign = Path.Combine(folder, "source.json");

        // a different backdrop: nothing made from the old one stays
        Directory.CreateDirectory(folder);
        var made = Signature(source, backdrop);
        if (!IsSame(sign, made)) foreach (string file in Directory.GetFiles(folder)) File.Delete(file);
        if (!File.Exists(still))
        {
            if (isPicture) Picture(source, still, say);
            else
            {
                var ffmpeg = Ffmpeg.Needed(library.Root);
                ffmpeg.Make("take a still from the video", ["-ss", FormattableString.Invariant($"{ffmpeg.Facts(source).Seconds * 0.25:F2}"), "-i", source, "-frames:v", "1", "-vf", Fit, still], cancel);
            }
        }
        File.WriteAllText(sign, made.ToJsonString());
        say($"still {still}");
        if (File.Exists(video) && !render)
        {
            say($"   keeping {video}");
            return;
        }
        string making = Path.Combine(folder, "making.mp4");
        try
        {
            Video(Ffmpeg.Needed(library.Root), source, isPicture ? still : null, backdrop, making, say, cancel);
            File.Move(making, video, overwrite: true);
        }
        finally { File.Delete(making); }
        say(FormattableString.Invariant($"backdrop {video} ({new FileInfo(video).Length / 1e6:F1} MB)"));
    }

    private JsonObject Signature(string source, JsonObject backdrop)
    {
        using var file = File.OpenRead(source);
        var head = new byte[Math.Min(file.Length, 1 << 20)];
        file.ReadExactly(head);
        return new()
        {
            ["size"] = file.Length, ["head"] = Convert.ToHexStringLower(SHA256.HashData(head)), ["name"] = UserThemes.Words(_theme["name"]), ["backdrop"] = backdrop.DeepClone(),
        };
    }

    private static bool IsSame(string file, JsonObject signature)
    {
        try { return JsonNode.DeepEquals(JsonNode.Parse(File.ReadAllText(file)), JsonNode.Parse(signature.ToJsonString())); }
        catch (Exception e) when (e is IOException or JsonException) { return false; }
    }

    /// <summary>The picture filling the screen: cut evenly at the sides or above and below.</summary>
    private static void Picture(string source, string still, Action<string> say)
    {
        var picture = Builder.Picture.LoadUpright(source);
        if (picture.Width < Width / 2 || picture.Height < Height / 2)
            say($"WARNING: the picture is small ({picture.Width}x{picture.Height}); it is enlarged to {Width}x{Height} and will look soft");
        picture.Fill(Width, Height).SavePng(still);
    }

    private static void Video(Ffmpeg ffmpeg, string source, string? still, JsonObject backdrop, string file, Action<string> say, CancellationToken cancel)
    {
        string[] h264 = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-threads", $"{Ffmpeg.Threads}", "-movflags", "+faststart", "-an", "-preset", "medium", "-crf", "18"];
        if (still == null)
        {
            var facts = ffmpeg.Facts(source);
            say(FormattableString.Invariant($"video {facts.Width}x{facts.Height} {facts.Codec} {facts.FramesPerSecond:0.######} fps {facts.Seconds:F1}s"));
            if (facts is { Codec: "h264", Pixels: "yuv420p", Width: Width, Height: Height } && Path.GetExtension(source).ToLowerInvariant() == ".mp4" && Math.Abs(facts.FramesPerSecond - FramesPerSecond) < 0.01)
            {
                File.Copy(source, file, overwrite: true);
                say("the video already fits: copied");
            }
            else ffmpeg.Make("fit the video", ["-i", source, "-vf", $"{Fit},fps={FramesPerSecond}", .. h264, "-maxrate", "24M", "-bufsize", "48M", file], cancel);
            return;
        }
        string[] effects = [.. (backdrop["effects"] as JsonArray ?? []).Select(e => e!.GetValue<string>())];
        say($"picture {Path.GetFileName(source)} effects: {(effects.Length > 0 ? string.Join(", ", effects) : "none")}");
        if (effects.Length == 0)
        {
            ffmpeg.Make("make the still video", ["-loop", "1", "-framerate", $"{FramesPerSecond}", "-i", still, "-t", "10", .. h264, "-tune", "stillimage", "-g", $"{FramesPerSecond * 10}", file], cancel);
            return;
        }
        int last = -1;
        Film.Write(new Motion(source, effects, backdrop["seconds"]?.GetValue<double>() ?? 20, FramesPerSecond, Width, Height, backdrop["strength"]?.GetValue<double>() ?? 0.5), file, ffmpeg, part =>
        {
            if ((int)(part * 10) is var tenth && tenth != last) say($"   motion {(last = tenth) * 10}%");
        }, cancel);
    }
}
