using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Moving;

/// <summary>What a video is like.</summary>
public sealed record VideoFacts(string Codec, string Pixels, int Width, int Height, double FramesPerSecond, double Seconds);

/// <summary>ffmpeg, the free program that reads and makes videos.</summary>
public sealed partial class Ffmpeg(string path)
{
    public string Path { get; } = path;

    /// <summary>The one THEME_FFMPEG names, the one kept beside the library (ffmpeg\ffmpeg.exe), or else the one on PATH.</summary>
    public static Ffmpeg? Find(string library)
    {
        string name = OperatingSystem.IsWindows() ? "ffmpeg.exe" : "ffmpeg";
        var places = new[] { Environment.GetEnvironmentVariable("THEME_FFMPEG"), System.IO.Path.Combine(library, "ffmpeg", "ffmpeg.exe") }
            .Concat((Environment.GetEnvironmentVariable("PATH") ?? "").Split(System.IO.Path.PathSeparator).Where(p => p != "").Select(p => System.IO.Path.Combine(p.Trim('"'), name)));
        return places.FirstOrDefault(File.Exists) is { } found ? new(found) : null;
    }

    public static Ffmpeg Needed(string library) => Find(library) ??
        throw new ThemeException("ffmpeg is needed to make the backdrop video and was not found (set THEME_FFMPEG to ffmpeg.exe, or put it on PATH).");

    /// <summary>Processor threads for making a video: modest, so that the PC stays usable meanwhile.</summary>
    public static int Threads => Math.Clamp(Environment.ProcessorCount / 4, 1, 6);

    public Process Start(IEnumerable<string> args, bool feed = false)
    {
        var start = new ProcessStartInfo(Path, args) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true };
        try
        {
            var process = Process.Start(start)!;
            if (!feed) process.StandardInput.Close();
            return process;
        }
        catch (Win32Exception e) { throw new ThemeException($"ffmpeg could not be started ({e.Message})."); }
    }

    /// <summary>Runs it to the end. Cancelling stops it.</summary>
    public (bool Well, byte[] Output, string Said) Run(IEnumerable<string> args, CancellationToken cancel = default, bool quietly = false)
    {
        using var process = Start(args);
        if (quietly)
            try { process.PriorityClass = ProcessPriorityClass.BelowNormal; }
            catch (Exception e) when (e is Win32Exception or InvalidOperationException or NotSupportedException) { }
        using var stop = cancel.Register(() => Kill(process));
        var said = process.StandardError.ReadToEndAsync(CancellationToken.None);
        using var output = new MemoryStream();
        process.StandardOutput.BaseStream.CopyTo(output);
        process.WaitForExit();
        cancel.ThrowIfCancellationRequested();
        return (process.ExitCode == 0, output.ToArray(), said.Result);
    }

    public static void Kill(Process process)
    {
        try { process.Kill(); }
        catch (Exception e) when (e is InvalidOperationException or Win32Exception) { }
    }

    /// <summary>Makes a file, writing over one that is there.</summary>
    /// <param name="what">for the message when it fails: "take a still from the video"</param>
    public void Make(string what, IEnumerable<string> args, CancellationToken cancel = default)
    {
        var (well, _, said) = Run(["-hide_banner", "-loglevel", "error", "-y", .. args], cancel);
        if (!well) throw new ThemeException($"ffmpeg could not {what}: {End(said, 400)}");
    }

    public static string End(string said, int most) => said.Trim() is var text && text.Length > most ? text[^most..] : text;

    [GeneratedRegex(@"Stream #\d+:\d+[^\n]*: Video: (\w+)[^\n]*?, (\w+)[^\n]*?, (\d{2,5})x(\d{2,5})[^\n]*")]
    private static partial Regex Stream();

    [GeneratedRegex(@"([\d.]+) fps")]
    private static partial Regex Rate();

    [GeneratedRegex(@"Duration: (\d+):(\d+):([\d.]+)")]
    private static partial Regex Duration();

    public VideoFacts Facts(string video)
    {
        string said = Run(["-hide_banner", "-i", video]).Said;                 // it ends with an error, as no output is asked for
        static double Number(string text) => double.Parse(text, CultureInfo.InvariantCulture);
        if (Stream().Match(said) is not { Success: true } stream) throw new ThemeException("That video could not be read.");
        var (rate, time) = (Rate().Match(stream.Value), Duration().Match(said));
        return new(stream.Groups[1].Value, stream.Groups[2].Value, int.Parse(stream.Groups[3].Value), int.Parse(stream.Groups[4].Value), rate.Success ? Number(rate.Groups[1].Value) : 0,
            time.Success ? Number(time.Groups[1].Value) * 3600 + Number(time.Groups[2].Value) * 60 + Number(time.Groups[3].Value) : 0);
    }
}
