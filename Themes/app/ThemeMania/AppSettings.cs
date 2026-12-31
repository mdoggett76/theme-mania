using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania;

/// <summary>
/// The app's own settings (the notification area, the schedule, the parts last applied, the theme now on the PC).
///
/// They live in %LOCALAPPDATA%\ThemeMania\settings.json (or the file THEME_MANIA_SETTINGS names, which the tests use),
/// under one name, "app". The rest of the file belongs to the engine (installer/ai_engine.py), which writes it from its own
/// process: every change is made under the same lock file, reading the file afresh, and keeps what it does not know.
/// Each theme change made from the notification area or by the schedule is noted in theme_changes.log beside it.
/// </summary>
public sealed class AppSettings
{
    private const long LogLimit = 200_000;       // bytes: beyond this the older half of the log is dropped

    private readonly Lock _gate = new();

    public AppSettings(string? path = null)
    {
        path ??= Environment.GetEnvironmentVariable("THEME_MANIA_SETTINGS") is { Length: > 0 } named
            ? named : System.IO.Path.Combine(Paths.Local, "ThemeMania", "settings.json");
        Path = System.IO.Path.GetFullPath(path);
        LogPath = System.IO.Path.Combine(System.IO.Path.GetDirectoryName(Path)!, "theme_changes.log");
    }

    public string Path { get; }
    public string LogPath { get; }

    // -------------------------------------------------- the file
    private static T Patiently<T>(Func<T> work)
    {
        for (int left = 5; ; left--)
        {
            try { return work(); }
            catch (Exception e) when (left > 0 && e is (IOException or UnauthorizedAccessException)
                                      and not (FileNotFoundException or DirectoryNotFoundException)) { Thread.Sleep(20); }
        }
    }

    private JsonObject? Load()
    {
        try { return JsonNode.Parse(Patiently(() => File.ReadAllText(Path))) as JsonObject; }
        catch (Exception e) when (e is FileNotFoundException or DirectoryNotFoundException) { return new JsonObject(); }
    }

    private JsonNode? Get(string name)
    {
        try
        {
            lock (_gate) return (Load()?["app"] as JsonObject)?[name];
        }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return null; }
    }

    private void Set(string name, JsonNode? value)
    {
        lock (_gate)
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(Path)!);
            using var held = Hold();
            JsonObject root;
            try { root = Load() ?? new JsonObject(); }
            catch (JsonException)
            {
                File.Move(Path, System.IO.Path.ChangeExtension(Path, ".damaged.json"), overwrite: true);   // set aside, not lost
                root = new JsonObject();
            }
            if (root["app"] is not JsonObject app) root["app"] = app = new JsonObject();
            if (value == null) app.Remove(name);
            else app[name] = value;
            root["version"] ??= 1;
            var next = $"{Path}.{Environment.ProcessId}.tmp";
            File.WriteAllText(next, root.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
            Patiently(() => { File.Move(next, Path, overwrite: true); return true; });
        }
    }

    /// <summary>The lock the engine uses too: a file made beside the settings. One older than 30 seconds was abandoned.</summary>
    private Held Hold()
    {
        var file = Path + ".lock";
        for (var until = Environment.TickCount64 + 5000; ; Thread.Sleep(50))
        {
            try
            {
                new FileStream(file, FileMode.CreateNew, FileAccess.Write).Dispose();
                return new Held(file);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                try
                {
                    if (File.Exists(file) && DateTime.UtcNow - File.GetLastWriteTimeUtc(file) > TimeSpan.FromSeconds(30)) File.Delete(file);
                }
                catch (Exception e2) when (e2 is IOException or UnauthorizedAccessException) { }
                if (Environment.TickCount64 >= until) throw new IOException("Theme Mania's settings are in use. Try again in a moment.");
            }
        }
    }

    private sealed class Held(string file) : IDisposable
    {
        public void Dispose()
        {
            try { File.Delete(file); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
    }

    private bool Flag(string name) => Get(name) is JsonValue v && v.TryGetValue(out bool on) && on;
    private string Text(string name) => Get(name) is JsonValue v && v.TryGetValue(out string? text) ? text ?? "" : "";

    // -------------------------------------------------- by name
    public bool KeepInTray { get => Flag("keep_in_tray"); set => Set("keep_in_tray", value); }

    /// <summary>Device lights follow the theme.</summary>
    public bool MatchLighting { get => Flag("match_lighting"); set => Set("match_lighting", value); }

    /// <summary>The animated backdrop and the screensaver's video go on the main screen only.</summary>
    public bool MainScreenOnly { get => Text("monitors") == "primary"; set => Set("monitors", value ? "primary" : null); }

    /// <summary>The theme last applied from this app.</summary>
    public string CurrentTheme { get => Text("current_theme"); set => Set("current_theme", value.Length > 0 ? value : null); }

    /// <summary>What was ticked the last time Apply was pressed.</summary>
    public IReadOnlyList<string> LastParts
    {
        get => (Get("last_parts") as JsonArray)?.Select(p => p?.ToString() ?? "").Where(p => p.Length > 0).ToList() ?? [];
        set => Set("last_parts", new JsonArray(value.Select(p => (JsonNode)p).ToArray()));
    }

    public Schedule Schedule { get => Schedule.Read(Get("schedule")); set => Set("schedule", value.Write()); }

    // -------------------------------------------------- the log of theme changes
    /// <summary>Adds a dated line to theme_changes.log. Never throws: a log that cannot be written is not worth a crash.</summary>
    public void Note(string text, DateTime? now = null)
    {
        try
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(LogPath)!);
            if (File.Exists(LogPath) && new FileInfo(LogPath).Length > LogLimit)
            {
                var old = File.ReadAllLines(LogPath);
                File.WriteAllLines(LogPath, old[(old.Length / 2)..]);
            }
            File.AppendAllText(LogPath, $"{now ?? DateTime.Now:yyyy-MM-dd HH:mm:ss}  {text}\n", new UTF8Encoding(false));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}
