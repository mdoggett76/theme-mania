using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder;

/// <summary>
/// Theme Mania's settings: %LOCALAPPDATA%\ThemeMania\settings.json, or the file THEME_MANIA_SETTINGS names, which the tests use.
/// The program keeps its own under "app" (AppSettings); the rest belongs to the AI (AiSetup). Every change is made under a lock
/// file, starting from what the file holds at that moment, and is swapped in whole; what is not known is kept.
/// </summary>
public sealed class SettingsFile
{
    private static readonly JsonSerializerOptions Written = new() { WriteIndented = true };
    private static readonly Lock Gate = new();

    public SettingsFile(string? path = null)
    {
        string? named = path ?? (Environment.GetEnvironmentVariable("THEME_MANIA_SETTINGS") is { Length: > 0 } variable ? variable : null);
        Named = named != null;
        Path = System.IO.Path.GetFullPath(named ?? System.IO.Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") is { Length: > 0 } local ? local
            : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ThemeMania", "settings.json"));
    }

    public string Path { get; }

    /// <summary>It is not the usual file.</summary>
    public bool Named { get; }

    private static T Patiently<T>(Func<T> work)
    {
        for (int left = 5; ; left--)
        {
            try { return work(); }
            catch (Exception e) when (left > 0 && e is (IOException or UnauthorizedAccessException) and not (FileNotFoundException or DirectoryNotFoundException)) { Thread.Sleep(20); }
        }
    }

    private JsonObject Load()
    {
        try { return JsonNode.Parse(Patiently(() => File.ReadAllText(Path))) as JsonObject ?? []; }
        catch (Exception e) when (e is FileNotFoundException or DirectoryNotFoundException) { return []; }
    }

    /// <summary>What the file holds; empty when there is none, or it cannot be read.</summary>
    public JsonObject Read()
    {
        try { lock (Gate) return Load(); }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return []; }
    }

    /// <summary>Changes the file. A damaged one is set aside, not lost. Throws when it is there but cannot be read, rather than write over it.</summary>
    public void Change(Action<JsonObject> change)
    {
        lock (Gate)
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(Path)!);
            using var held = Hold();
            JsonObject root;
            try { root = Load(); }
            catch (JsonException)
            {
                File.Move(Path, System.IO.Path.ChangeExtension(Path, ".damaged.json"), overwrite: true);
                root = [];
            }
            change(root);
            root["version"] ??= 1;
            string next = $"{Path}.{Environment.ProcessId}.tmp";
            File.WriteAllText(next, root.ToJsonString(Written));
            Patiently(() => { File.Move(next, Path, overwrite: true); return true; });
        }
    }

    /// <summary>The lock: a file made beside the settings. One older than 30 seconds was abandoned.</summary>
    private Held Hold()
    {
        string file = Path + ".lock";
        for (long until = Environment.TickCount64 + 5000; ; Thread.Sleep(50))
        {
            try
            {
                new FileStream(file, FileMode.CreateNew, FileAccess.Write).Dispose();
                return new(file);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                try { if (File.Exists(file) && DateTime.UtcNow - File.GetLastWriteTimeUtc(file) > TimeSpan.FromSeconds(30)) File.Delete(file); }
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
}
