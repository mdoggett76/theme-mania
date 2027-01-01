using ThemeMania.Builder.Library;

namespace ThemeMania.Builder.Moving;

/// <summary>A moving picture written to a video file, in the form of the library's rendered backdrops: H.264, yuv420p, High profile.</summary>
public static class Film
{
    public static void Write(Motion motion, string file, Ffmpeg ffmpeg, Action<double> progress, CancellationToken cancel)
    {
        var first = motion.Frame(0);
        int width = first.Width, height = first.Height, threads = Ffmpeg.Threads, painters = Math.Max(1, threads / 2);
        // A ceiling on the bit rate keeps busy effects (rain, snow) near the size of the library's own backdrops: about 12 Mbit/s.
        int most = Math.Max(1500, (int)(12000L * width * height / (2560 * 1440)));
        using var process = ffmpeg.Start(
        [
            "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", $"{width}x{height}", "-r", $"{motion.FramesPerSecond}", "-i", "-", "-an",
            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-maxrate", $"{most}k", "-bufsize", $"{most * 2}k",
            "-x264-params", $"keyint={motion.FramesPerSecond * 2}", "-threads", $"{threads}",
            "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-colorspace", "bt709", "-color_range", "tv", "-movflags", "+faststart", file,
        ], feed: true);
        var said = process.StandardError.ReadToEndAsync(CancellationToken.None);
        try
        {
            var coming = new Queue<Task<Picture>>();
            for (int next = 0, done = 0; done < motion.Frames; done++)
            {
                while (next < motion.Frames && coming.Count < painters + 1)
                {
                    int i = next++;
                    coming.Enqueue(Task.Run(() => motion.Frame(i), cancel));
                }
                var frame = coming.Dequeue().GetAwaiter().GetResult();
                cancel.ThrowIfCancellationRequested();
                try { process.StandardInput.BaseStream.Write(frame.Bytes); }
                catch (IOException) { throw new ThemeException("ffmpeg stopped early: " + Ffmpeg.End(said.Result, 1500)); }
                progress((done + 1.0) / motion.Frames);
            }
            process.StandardInput.Close();
            process.WaitForExit();
            if (process.ExitCode != 0) throw new ThemeException("ffmpeg failed: " + Ffmpeg.End(said.Result, 1500));
        }
        finally
        {
            if (!process.HasExited)
            {
                Ffmpeg.Kill(process);
                process.WaitForExit();
            }
        }
    }
}
