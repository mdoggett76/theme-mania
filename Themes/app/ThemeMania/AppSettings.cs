using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;
using ThemeMania.Builder.Setup;

namespace ThemeMania;

/// <summary>
/// The app's own settings (the notification area, the schedule, the parts last applied, the theme now on the PC).
///
/// They are kept under one name, "app", in the settings file the AI's settings are in too (SettingsFile).
/// Each theme change made from the notification area or by the schedule is noted in theme_changes.log beside it.
/// </summary>
public sealed class AppSettings
{
    private const long LogLimit = 200_000;       // bytes: beyond this the older half of the log is dropped

    private readonly SettingsFile _file;

    public AppSettings(string? path = null)
    {
        _file = new(path);
        LogPath = Path.Combine(Path.GetDirectoryName(_file.Path)!, "theme_changes.log");
    }

    public string LogPath { get; }

    private JsonNode? Get(string name) => (_file.Read()["app"] as JsonObject)?[name];

    private void Set(string name, JsonNode? value) => _file.Change(root =>
    {
        if (root["app"] is not JsonObject app) root["app"] = app = [];
        if (value == null) app.Remove(name);
        else app[name] = value;
    });

    private bool Flag(string name) => Get(name) is JsonValue v && v.TryGetValue(out bool on) && on;
    private string Text(string name) => Get(name) is JsonValue v && v.TryGetValue(out string? text) ? text ?? "" : "";

    // -------------------------------------------------- by name
    public bool KeepInTray { get => Flag("keep_in_tray"); set => Set("keep_in_tray", value); }

    /// <summary>Device lights follow the theme.</summary>
    public bool MatchLighting { get => Flag("match_lighting"); set => Set("match_lighting", value); }

    /// <summary>The animated backdrop and the screensaver's video go on the main screen only.</summary>
    public bool MainScreenOnly { get => Text("monitors") == "primary"; set => Set("monitors", value ? "primary" : null); }

    /// <summary>The minutes before the screensaver starts, 0 for never; null until it is chosen here.</summary>
    public int? ScreensaverDelay
    {
        get => Get("screensaver_delay") is JsonValue v && v.TryGetValue(out int minutes) && minutes is >= 0 and <= DesktopParts.LongestDelay ? minutes : null;
        set => Set("screensaver_delay", value);
    }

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
            Directory.CreateDirectory(Path.GetDirectoryName(LogPath)!);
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
