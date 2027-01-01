using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder.Setup;

/// <summary>What Setup-Theme.ps1 asks for when it puts a part of a theme in place.</summary>
/// <param name="Library">The theme library: build\ and shared\ are in it.</param>
/// <param name="Backup">Where a copy of every file goes before it is changed (made only if something is changed).</param>
/// <param name="DryRun">Say what would be done, change nothing.</param>
/// <param name="Running">Names of the programs that are open now. Nothing is ever closed.</param>
public sealed record InstallOptions(string Library, string Theme, string Backup, bool DryRun, IReadOnlySet<string> Running)
{
    /// <summary>LockScreen: the file set_lockscreen.ps1 -Report was written to.</summary>
    public string Report { get; init; } = "";

    /// <summary>Screensaver: the video on the main screen only.</summary>
    public bool PrimaryMonitor { get; init; }

    /// <summary>Screensaver: the minutes before it starts, 0 for never; null keeps what Windows has.</summary>
    public int? Delay { get; init; }
}

/// <summary>How a part went. Written as the last line: RESULT {"status", "note", "manual", "notes"}.</summary>
/// <param name="Status">done, by hand, skipped or failed; LockScreen also "apply", with the picture to set.</param>
public sealed record InstallResult(string Status, string Note, string? Image = null, string? ByHand = null);

/// <summary>One part being put in place: it says what it does, and copies a file before it changes it.</summary>
public sealed class InstallRun(InstallOptions options, Action<string> print)
{
    private readonly HashSet<string> _backedUp = [];

    public InstallOptions Options { get; } = options;
    public bool DryRun => Options.DryRun;
    public string Slug => Options.Theme;
    public string Build => Path.Combine(Options.Library, "build", Slug);

    /// <summary>Steps left for the user.</summary>
    public List<string> Manual { get; } = [];

    /// <summary>Things worth knowing.</summary>
    public List<string> Notes { get; } = [];

    public void Say(string what) => print((DryRun ? "    [dry run] would " : "    ") + what);

    /// <summary>Copies a file or folder that is about to be changed into the backup folder, once per run.</summary>
    public void Backup(string path)
    {
        if (!Path.Exists(path) || !_backedUp.Add(path)) return;
        if (DryRun)
        {
            Say($"copy {path} to the backup folder first");
            return;
        }
        string kept = Path.Combine(Options.Backup, Regex.Replace(Path.GetFullPath(path), @"[:\\/]", "_").Trim('_'));
        Directory.CreateDirectory(Options.Backup);
        if (Directory.Exists(path)) CopyFolder(path, kept);
        else File.Copy(path, kept, overwrite: true);
        print($"    backup: {kept}");
    }

    public static void CopyFolder(string from, string to)
    {
        Directory.CreateDirectory(to);
        foreach (string file in Directory.GetFiles(from)) File.Copy(file, Path.Combine(to, Path.GetFileName(file)), overwrite: true);
        foreach (string folder in Directory.GetDirectories(from)) CopyFolder(folder, Path.Combine(to, Path.GetFileName(folder)));
    }

    /// <summary>
    /// Replaces a file's contents, after a backup. They are written beside it first, so that a failure leaves the old file
    /// whole. False when the file already says the same.
    /// </summary>
    public bool Write(string path, byte[] data, string what)
    {
        if (File.Exists(path) && Read(path).AsSpan().SequenceEqual(data)) return false;
        Backup(path);
        Say(what);
        if (DryRun) return true;
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        string beside = path + ".thememania.tmp";
        File.WriteAllBytes(beside, data);
        File.Move(beside, path, overwrite: true);
        return true;
    }

    public bool Copy(string from, string to, string what) => Write(to, Read(from), what);

    public void Finish(InstallResult result)
    {
        var line = new JsonObject { ["status"] = result.Status };
        if (result.Image != null) line["image"] = result.Image;
        if (result.ByHand != null) line["by_hand"] = result.ByHand;
        line["note"] = result.Note;
        line["manual"] = new JsonArray([.. Manual]);
        line["notes"] = new JsonArray([.. Notes]);
        print("RESULT " + line.ToJsonString());
    }

    // -------------------------------------------------- files, which their own programs may have open
    public static byte[] Read(string path)
    {
        using var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        using var data = new MemoryStream();
        file.CopyTo(data);
        return data.ToArray();
    }

    public static JsonObject ReadJson(string path) => JsonNode.Parse(SettingsText.Load(path).Text) as JsonObject
        ?? throw new JsonException($"{path} does not hold a JSON object");

    /// <summary>A folder or file given with Windows' separators, under another.</summary>
    public static string Under(string folder, string path) => Path.Combine(folder, path.Replace('\\', Path.DirectorySeparatorChar));

    /// <summary>An environment variable; empty when it is not set.</summary>
    public static string Env(string name) => Environment.GetEnvironmentVariable(name) ?? "";
}

/// <summary>
/// A settings file as text that turns back into the same bytes: with its byte-order mark, and with any byte that is not
/// UTF-8 carried through (as a lone surrogate, the way Python's "surrogateescape" does).
/// </summary>
public sealed record SettingsText(string Text, bool Mark)
{
    private static readonly byte[] MarkBytes = [0xEF, 0xBB, 0xBF];

    public string NewLine => Text.Contains("\r\n") ? "\r\n" : "\n";

    public static SettingsText Load(string path) => File.Exists(path) ? Decode(InstallRun.Read(path)) : new("", false);

    public static SettingsText Decode(ReadOnlySpan<byte> data)
    {
        bool mark = data.StartsWith(MarkBytes);
        if (mark) data = data[MarkBytes.Length..];
        var text = new StringBuilder(data.Length);
        while (data.Length > 0)
        {
            if (Rune.DecodeFromUtf8(data, out var rune, out int used) == System.Buffers.OperationStatus.Done) text.Append(rune.ToString());
            else
                for (int i = 0; i < used; i++) text.Append((char)(0xDC00 + data[i]));
            data = data[used..];
        }
        return new(text.ToString(), mark);
    }

    public byte[] Encode()
    {
        var data = new List<byte>(Text.Length + 3);
        if (Mark) data.AddRange(MarkBytes);
        Span<byte> four = stackalloc byte[4];
        for (int i = 0; i < Text.Length;)
        {
            if (Rune.TryGetRuneAt(Text, i, out var rune))
            {
                data.AddRange(four[..rune.EncodeToUtf8(four)]);
                i += rune.Utf16SequenceLength;
            }
            else data.Add((byte)(Text[i++] - 0xDC00));
        }
        return [.. data];
    }
}
