using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using ThemeMania.Builder.Art;
using ThemeMania.Builder.Drawing;
using ThemeMania.Builder.Library;
using ThemeMania.Builder.Moving;

namespace ThemeMania.Builder.Preview;

/// <summary>
/// What the Preview window shows of a theme, as picture files: its backdrop, Start button, icons, cursors and real colours.
/// Nothing on the PC is changed.
/// </summary>
public sealed class ThemePreview(ThemeLibrary library, string slug)
{
    private static readonly string[] Colours =
    [
        "BG_0", "BG_1", "BG_2", "BG_3", "BG_4", "LINE", "LINE_DIM", "GREEN", "GREEN_HI", "GRAD_END", "RED", "TITLE_TEXT", "TEXT", "TEXT_2", "TEXT_ON_GREEN", "TEXT_ON_RED", "SKIN_SELECTION", "PREVIEW_BG",
    ];

    private static readonly string[] TaskIcons = ["folder", "home", "gallery", "control_panel"];
    private static readonly (string Icon, string Label)[] DeskIcons = [("this_pc", "This PC"), ("bin_empty", "Recycle Bin"), ("folder_documents", "Documents"), ("network", "Network"), ("user", "Me")];

    private readonly string _build = library.Build(slug);

    private string? First(params IEnumerable<string> files) => files.Select(f => Path.Combine(_build, f)).FirstOrDefault(File.Exists);

    /// <summary>Saves the theme's pieces into a folder and says what they are: {"parts", "palette", "files"}.</summary>
    /// <param name="sizes">how big each must be, in pixels: "view" (width, height), "emblem", "task_icon", "desk_icon", "pointer"</param>
    public JsonObject Pieces(JsonObject sizes, string to)
    {
        int Size(string name) => (int)Math.Round(sizes[name]!.GetValue<double>());
        var (width, height) = ((int)sizes["view"]![0]!.GetValue<double>(), (int)sizes["view"]![1]!.GetValue<double>());
        var palette = ThemeLibrary.PaletteFor(_build);
        Directory.CreateDirectory(to);
        var files = new JsonObject();
        string Keep(string name, Layer picture)
        {
            string path = Path.Combine(to, name + ".png");
            picture.SavePng(path);
            return path;
        }

        string backdrop = Path.Combine(_build, "backdrop");
        string? still = First([Path.Combine("backdrop", palette.BackdropStill), .. (Directory.Exists(backdrop) ? Directory.GetFiles(backdrop, "still_*") : []).Order(StringComparer.Ordinal)]);
        if (still != null)
        {
            string path = Path.Combine(to, "backdrop.png");
            Picture.Load(still).Fill(width, height, Smoothing.Bilinear).SavePng(path);
            files["backdrop"] = path;
        }
        string? emblem = First(new[] { "200", "150", "100" }.Select(scale => Path.Combine("artwork", scale, "start", "startbutton_normal.png")));
        if (emblem != null) files["emblem"] = Keep("emblem", Layer.Load(emblem).Resize(Size("emblem"), Size("emblem")));

        string folder = Path.Combine(_build, "icons", "out", "system");
        var icons = Directory.Exists(folder) ? Directory.GetFiles(folder, "*.ico").Order(StringComparer.Ordinal).ToDictionary(f => Path.GetFileNameWithoutExtension(f)) : [];
        files["task"] = new JsonArray([.. TaskIcons.Where(icons.ContainsKey).Select(n => (JsonNode)Keep("task_" + n, IconFile.Load(icons[n], Size("task_icon"))))]);
        files["desk"] = new JsonArray([.. DeskIcons.Where(d => icons.ContainsKey(d.Icon)).Select(d => (JsonNode)new JsonArray(Keep("desk_" + d.Icon, IconFile.Load(icons[d.Icon], Size("desk_icon"))), d.Label))]);
        if (icons.Count > 0)
        {
            const int Icon = 36, Gap = 12;
            string[] shown = [.. icons.Values.Take(16)];
            var strip = new Layer(shown.Length * (Icon + Gap) - Gap, Icon);
            for (int i = 0; i < shown.Length; i++) strip.Lay(IconFile.Load(shown[i], Icon), i * (Icon + Gap));
            files["icon_strip"] = Keep("icon_strip", strip);
        }

        string? cursors = First("cursors/preview_1x.png", "cursors/preview_1.5x.png");
        if (cursors != null)
        {
            var (row, arrow) = Cursors(Layer.Load(cursors));
            int wide = Math.Min(row.Width, width - 90);
            files["cursor_strip"] = Keep("cursor_strip", row.Resize(wide, (int)Math.Round((double)row.Height * wide / row.Width)));
            if (arrow != null) files["pointer"] = Keep("pointer", arrow.Resize(Math.Max(1, (int)Math.Round((double)arrow.Width * Size("pointer") / arrow.Height)), Size("pointer")));
        }

        string? video = First(Path.Combine("backdrop", palette.BackdropVideo));
        var colours = new JsonObject(Colours.Select(n => KeyValuePair.Create(n, palette.Find(n)?.DeepClone()))) { ["TINT_EDGE"] = palette.Find("TINT_EDGE")?.DeepClone() };
        return new()
        {
            ["parts"] = new JsonObject
            {
                ["video"] = video, ["video_mb"] = (int)Math.Round(DownloadSize() / 1e6), ["still"] = still,
                ["missing"] = new JsonArray([.. new[] { (emblem == null, "its Start button"), (cursors == null, "its cursors"), (icons.Count == 0, "its icons") }.Where(m => m.Item1).Select(m => (JsonNode)m.Item2)]),
            },
            ["palette"] = colours, ["files"] = files, ["ffmpeg"] = Ffmpeg.Find(library.Root) != null,
        };
    }

    /// <summary>How large the backdrop video is that the theme downloads; 0 when it is not published.</summary>
    private double DownloadSize() => (library.Downloads()[slug]?["DeskScapes"] as JsonArray ?? []).FirstOrDefault(i => i?["what"]?.GetValue<string>() == "backdrop")?["size"]?.GetValue<double>() ?? 0;

    /// <summary>
    /// From the sheet of cursors the build draws (15 across, names above, a dark row and then a light one): the dark row, and
    /// the arrow alone on clear ground.
    /// </summary>
    private static (Layer Row, Layer? Arrow) Cursors(Layer sheet)
    {
        double cell = sheet.Width / 15.0;
        var row = sheet.Crop(0, (int)Math.Round(sheet.Height * 18 / 186.0), sheet.Width, (int)Math.Round(sheet.Height * 102 / 186.0));
        var arrow = row.Crop((int)Math.Round(cell * 0.2), 0, (int)Math.Round(cell * 0.8), row.Height);
        var ground = arrow[0, 0];
        int left = arrow.Width, top = arrow.Height, right = 0, bottom = 0;
        for (int y = 0; y < arrow.Height; y++)
            for (int x = 0; x < arrow.Width; x++)
            {
                var c = arrow[x, y];
                int away = Math.Abs(c.R - ground.R) * 19595 + Math.Abs(c.G - ground.G) * 38470 + Math.Abs(c.B - ground.B) * 7471 + 0x8000 >> 16;
                arrow[x, y] = c with { A = Math.Min(255, away * 8) };
                if (away > 0) (left, top, right, bottom) = (Math.Min(left, x), Math.Min(top, y), Math.Max(right, x + 1), y + 1);
            }
        return (row, right == 0 ? null : arrow.Crop(left, top, right, bottom));
    }

    // ------------------------------------------------------------------ the moving backdrop
    private const int Seconds = 12, FramesPerSecond = 12, Blended = 6;

    /// <summary>
    /// The backdrop's first seconds as numbered JPEGs, taken out by ffmpeg once, into the temporary folder, on two processor
    /// threads at low priority. A few frames more than that are taken and blended into the first ones, so that the last frame
    /// runs into the first without a jump.
    /// </summary>
    /// <returns>the files, in order</returns>
    public static IReadOnlyList<string> Frames(Ffmpeg ffmpeg, string video, int width, int height, string? folder = null, CancellationToken cancel = default)
    {
        var about = new FileInfo(video);
        string name = Regex.Replace(about.Name, "[^A-Za-z0-9]+", "_");
        string all = folder ?? Path.Combine(Path.GetTempPath(), "ThemeManiaPreview");
        string to = Path.Combine(all, $"{name[..Math.Min(40, name.Length)]}_{about.Length}_{new DateTimeOffset(about.LastWriteTimeUtc).ToUnixTimeSeconds()}_{width}x{height}"), done = Path.Combine(to, "done.txt");
        const int Count = Seconds * FramesPerSecond;
        List<string> Made(int most) => [.. Enumerable.Range(1, most).Select(i => Path.Combine(to, $"f_{i:D4}.jpg")).Where(File.Exists)];
        if (File.Exists(done) && Made(Count) is { Count: > 0 } before) return before;

        void Forget() { if (Directory.Exists(to)) Directory.Delete(to, recursive: true); }
        Forget();
        Directory.CreateDirectory(to);
        try
        {
            var (well, _, said) = ffmpeg.Run(
            [
                "-hide_banner", "-loglevel", "error", "-y", "-threads", "2", "-t", FormattableString.Invariant($"{Seconds + (double)Blended / FramesPerSecond + 0.5}"), "-i", video, "-an", "-sn",
                "-vf", $"fps={FramesPerSecond},scale={width}:{height}:force_original_aspect_ratio=increase:flags=bilinear,crop={width}:{height}",
                "-frames:v", $"{Count + Blended}", "-threads", "2", "-q:v", "4", Path.Combine(to, "f_%04d.jpg"),
            ], cancel, quietly: true);
            var frames = Made(Count + Blended);
            if (!well || frames.Count < 2) throw new ThemeException(Ffmpeg.End(said, 300) is { Length: > 0 } words ? words : "ffmpeg made no pictures");
            string[] after = [.. frames.Skip(Count)];
            for (int i = 0; i < after.Length; i++)
            {
                Picture late = Picture.Load(after[i]), early = Picture.Load(frames[i]);
                double part = (i + 1.0) / (after.Length + 1);
                for (int k = 0; k < early.Bytes.Length; k++) early.Bytes[k] = (byte)(late.Bytes[k] + part * (early.Bytes[k] - late.Bytes[k]));
                early.SaveJpeg(frames[i], 88);
                File.Delete(after[i]);
            }
            File.WriteAllText(done, $"{Math.Min(Count, frames.Count)}");
            foreach (var old in new DirectoryInfo(all).GetDirectories().OrderByDescending(d => d.LastWriteTimeUtc).Skip(3).Where(d => d.FullName != Path.GetFullPath(to)))      // the last three stay
                try { old.Delete(recursive: true); }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            return frames[..Math.Min(Count, frames.Count)];
        }
        catch
        {
            Forget();
            throw;
        }
    }
}
