using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania;

/// <summary>
/// Where Theme Mania keeps things.
///
/// Velopack puts the program in %LOCALAPPDATA%\ThemeManiaApp\current and replaces that whole folder at every update.
/// Nothing that has to last may live there, so the theme library (Setup-Theme.ps1, engine, themes, each theme's built
/// files, the downloaded backdrop videos and sounds, the user's own themes, the backups) has a folder of its own:
///
///   the data folder   %LOCALAPPDATA%\ThemeMania      (settings.json, the screensaver's settings, the log)
///   the library       data folder\library            for a new install, or the folder named in data folder\location.json
///                     ("library"): a copy updated from the old Setup (2.1.0 or earlier) keeps its library where it was
///
/// The program folder carries the shipped library in its "library" folder. When the installed program starts and its
/// version differs from the one the library was last filled from, <see cref="Library.Sync"/> copies it over: shipped files
/// are added or replaced, files of the last version that are no longer shipped are removed, everything else is left alone.
/// </summary>
public static class Paths
{
    /// <summary>The folder ThemeMania.exe is in.</summary>
    public static string Program { get; } = Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory);

    /// <summary>True for the program as Velopack installed it.</summary>
    public static bool Installed => File.Exists(Path.Combine(Path.GetDirectoryName(Program) ?? "", "Update.exe"));

    /// <summary>The library that came with this version of the program.</summary>
    public static string Shipped => Path.Combine(Program, "library");

    public static string Local => Environment.GetEnvironmentVariable("LOCALAPPDATA") is { Length: > 0 } named
        ? named : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

    /// <summary>The folder for settings and the log (THEME_MANIA_DATA names another, for tests).</summary>
    public static string Data => Environment.GetEnvironmentVariable("THEME_MANIA_DATA") is { Length: > 0 } named
        ? named : Path.Combine(Local, "ThemeMania");

    /// <summary>Where the installed program's library is.</summary>
    public static string InstalledLibrary()
    {
        try
        {
            var named = JsonNode.Parse(File.ReadAllText(Path.Combine(Data, "location.json")))?["library"]?.GetValue<string>();
            if (!string.IsNullOrEmpty(named) && Directory.Exists(named)) return named;
        }
        catch (Exception e) when (e is IOException or JsonException or InvalidOperationException or UnauthorizedAccessException) { }
        return Path.Combine(Data, "library");
    }

    /// <summary>
    /// The library to work with: the one THEME_MANIA_LIBRARY names, the installed program's, the one beside a program
    /// Velopack did not install (the self-test's copy), or this repository. Null when there is none.
    /// </summary>
    public static string? FindLibrary()
    {
        var places = new List<string>();
        if (Environment.GetEnvironmentVariable("THEME_MANIA_LIBRARY") is { Length: > 0 } named) places.Add(named);
        if (Installed) places.Add(InstalledLibrary());
        places.Add(Shipped);
        for (var up = Program; up != null; up = Path.GetDirectoryName(up)) places.Add(up);
        return places.FirstOrDefault(IsLibrary);
    }

    public static bool IsLibrary(string folder) => File.Exists(Path.Combine(folder, "Setup-Theme.ps1"));

    /// <summary>Where ThemeMania.log goes: the data folder when installed (updates replace the program folder).</summary>
    public static string LogFolder => Installed ? Data : Program;
}

/// <summary>Keeping the library in step with the files the program ships.</summary>
public static class Library
{
    /// <summary>Written into a library this app filled: {"version", "files"}.</summary>
    public const string Marker = ".theme_mania_library";

    private sealed record Filled(string Version, IReadOnlyList<string> Files);

    private static Filled ReadMarker(string library)
    {
        try
        {
            var root = JsonNode.Parse(File.ReadAllText(Path.Combine(library, Marker)))!.AsObject();
            var files = (root["files"] as JsonArray)?.Select(f => f?.GetValue<string>() ?? "").Where(f => f.Length > 0).ToList();
            return new Filled(root["version"]?.GetValue<string>() ?? "", files ?? []);
        }
        catch (Exception) { return new Filled("", []); }
    }

    public static bool NeedsSync(string library, string version) => ReadMarker(library).Version != version;

    /// <summary>
    /// Brings the library in step with the shipped files. Returns those that could not be put in place (in use by another
    /// program, and different): the marker then keeps the old version, so that the next start tries again.
    /// </summary>
    public static IReadOnlyList<string> Sync(string shipped, string library, string version, Action<int, int>? progress = null)
    {
        var files = Directory.EnumerateFiles(shipped, "*", SearchOption.AllDirectories)
            .Select(f => Path.GetRelativePath(shipped, f).Replace('\\', '/')).Where(f => f != Marker).Order(StringComparer.Ordinal).ToList();
        var before = ReadMarker(library);
        Directory.CreateDirectory(library);
        var failed = new List<string>();
        for (int i = 0; i < files.Count; i++)
        {
            string from = Path.Combine(shipped, files[i]), to = Path.Combine(library, files[i]);
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(to)!);
                File.Copy(from, to, overwrite: true);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                if (!Same(from, to)) failed.Add(files[i]);        // a file some program holds open is fine when it is the same
            }
            if (i % 40 == 0) progress?.Invoke(i, files.Count);
        }

        var now = files.ToHashSet(StringComparer.OrdinalIgnoreCase);
        foreach (var old in before.Files.Where(f => !now.Contains(f) && !f.Split('/').Contains("..") && !Path.IsPathRooted(f)))
        {
            var gone = Path.Combine(library, old);
            try
            {
                File.Delete(gone);
                for (var folder = Path.GetDirectoryName(gone)!;
                     folder.Length > library.Length && Directory.Exists(folder) && !Directory.EnumerateFileSystemEntries(folder).Any();
                     folder = Path.GetDirectoryName(folder)!)
                    Directory.Delete(folder);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }

        var kept = failed.Count == 0 ? files : files.Union(before.Files).Order(StringComparer.Ordinal).ToList();
        var marker = new JsonObject
        {
            ["version"] = failed.Count == 0 ? version : before.Version,
            ["files"] = new JsonArray(kept.Select(f => (JsonNode)f).ToArray()),
        };
        try { File.WriteAllText(Path.Combine(library, Marker), marker.ToJsonString()); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        progress?.Invoke(files.Count, files.Count);
        return failed;
    }

    private static bool Same(string a, string b)
    {
        try
        {
            if (new FileInfo(a).Length != new FileInfo(b).Length) return false;
            using FileStream one = File.OpenRead(a), two = new(b, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            return SHA256.HashData(one).AsSpan().SequenceEqual(SHA256.HashData(two));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>
    /// Uninstalling: removes the library this app filled (it carries the marker). The data folder with the settings stays.
    /// </summary>
    public static void Remove(string library)
    {
        if (!File.Exists(Path.Combine(library, Marker)) || !Paths.IsLibrary(library)) return;
        try { Directory.Delete(library, recursive: true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}

/// <summary>release.json: this copy's version, and the GitHub repository its updates come from.</summary>
public sealed record Release(string Version, string Repository)
{
    public static Release Load(string? library)
    {
        foreach (var folder in new[] { Paths.Program, library, library == null ? null : Path.Combine(library, "installer") })
        {
            if (folder == null) continue;
            try
            {
                var root = JsonNode.Parse(File.ReadAllText(Path.Combine(folder, "release.json")))!;
                return new Release(root["version"]!.GetValue<string>(), root["repo"]!.GetValue<string>());
            }
            catch (Exception) { }
        }
        return new Release("0.0.0", "");
    }

    /// <summary>The version as shown in the window: "V2.1.1", or "V2.1" when the last number is 0.</summary>
    public string Label => "V" + (Version.EndsWith(".0") && Version.Count(c => c == '.') == 2 ? Version[..^2] : Version);
}

/// <summary>ThemeMania.log: what went wrong, and what the engine printed.</summary>
public static class Log
{
    private static readonly Lock Gate = new();
    private static StreamWriter? _file;

    public static void Open()
    {
        try
        {
            Directory.CreateDirectory(Paths.LogFolder);
            _file = new StreamWriter(new FileStream(Path.Combine(Paths.LogFolder, "ThemeMania.log"), FileMode.Append, FileAccess.Write,
                FileShare.ReadWrite | FileShare.Delete)) { AutoFlush = true };
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    public static void Write(string text)
    {
        lock (Gate)
        {
            try { _file?.WriteLine(text); }
            catch (Exception e) when (e is IOException or ObjectDisposedException) { }
        }
    }

    public static void Write(Exception problem) => Write($"{DateTime.Now:yyyy-MM-dd HH:mm:ss}  {problem}");
}
