using System.IO.Compression;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder;

/// <summary>One step of Build-Theme.ps1.</summary>
public interface IStep
{
    /// <summary>Writes the step's files into the theme's build folder. A line starting with WARNING is shown to the user.</summary>
    void Build(string build, Action<string> say);
}

/// <summary>Writing files the way the setup scripts and the other programs expect them.</summary>
public static class Output
{
    public static byte[] Utf8(string text) => new UTF8Encoding(false).GetBytes(text);

    /// <summary>The step's folder inside the build folder, with nothing left in it from the last build.</summary>
    public static string Emptied(string build, string name)
    {
        string folder = Path.Combine(build, name);
        if (Directory.Exists(folder)) Directory.Delete(folder, recursive: true);
        Directory.CreateDirectory(folder);
        return folder;
    }

    /// <summary>A file in the theme's backdrop folder.</summary>
    public static string Backdrop(string build, string name) => Path.Combine(build, "backdrop", name);

    /// <summary>The library a build folder is in: build\&lt;theme&gt; is two folders down.</summary>
    public static string Library(string build) => Path.GetFullPath(Path.Combine(build, "..", ".."));

    /// <summary>UTF-8 without a mark. The text's line ends become Windows' own, unless others are named.</summary>
    public static void Text(string path, string text, string? newLine = null) => File.WriteAllBytes(path, Utf8(text.ReplaceLineEndings(newLine ?? Environment.NewLine)));

    /// <summary>
    /// Everything beyond ASCII is written as \uXXXX: Windows PowerShell, which reads these files, takes a file without a mark
    /// for the PC's own code page.
    /// </summary>
    public static void Json(string path, JsonNode node, int indent = 2)
    {
        var text = new StringBuilder();
        Write(text, node, "\n", new string(' ', indent));
        Text(path, text.ToString());
    }

    /// <summary>A string as JSON writes it.</summary>
    public static string Quoted(string value)
    {
        var text = new StringBuilder();
        Quote(text, value);
        return text.ToString();
    }

    private static void Write(StringBuilder text, JsonNode? node, string line, string indent)
    {
        void Items<T>(char open, char close, IEnumerable<T> items, Action<T> write)
        {
            bool any = false;
            text.Append(open);
            foreach (var item in items)
            {
                text.Append(any ? "," : "").Append(line).Append(indent);
                write(item);
                any = true;
            }
            text.Append(any ? line : "").Append(close);
        }
        switch (node)
        {
            case JsonObject o:
                Items('{', '}', o, entry =>
                {
                    Quote(text, entry.Key);
                    text.Append(": ");
                    Write(text, entry.Value, line + indent, indent);
                });
                break;
            case JsonArray a: Items('[', ']', a, item => Write(text, item, line + indent, indent)); break;
            case JsonValue v when v.GetValueKind() == JsonValueKind.String: Quote(text, v.GetValue<string>()); break;
            default: text.Append(node?.ToJsonString() ?? "null"); break;
        }
    }

    private static void Quote(StringBuilder text, string value)
    {
        text.Append('"');
        foreach (char c in value)
            _ = c switch
            {
                '"' => text.Append("\\\""), '\\' => text.Append("\\\\"), '\n' => text.Append("\\n"), '\r' => text.Append("\\r"),
                '\t' => text.Append("\\t"), '\b' => text.Append("\\b"), '\f' => text.Append("\\f"),
                < ' ' or > '~' => text.Append($"\\u{(int)c:x4}"),
                _ => text.Append(c),
            };
        text.Append('"');
    }

    /// <summary>Every file in a folder, for a zip: those at the top first, then each folder's, by name.</summary>
    public static IEnumerable<(string Name, byte[] Data)> Files(string folder, string prefix = "")
    {
        foreach (string file in Directory.GetFiles(folder).Order(StringComparer.Ordinal))
            yield return (prefix + Path.GetFileName(file), File.ReadAllBytes(file));
        foreach (string inner in Directory.GetDirectories(folder).Order(StringComparer.Ordinal))
            foreach (var file in Files(inner, prefix + Path.GetFileName(inner) + "/"))
                yield return file;
    }

    /// <summary>A zip with fixed dates, so that the same theme gives the same file.</summary>
    public static void Zip(string path, IEnumerable<(string Name, byte[] Data)> files, CompressionLevel packing = CompressionLevel.Optimal)
    {
        using var zip = new ZipArchive(File.Create(path), ZipArchiveMode.Create);
        foreach (var (name, data) in files)
        {
            var entry = zip.CreateEntry(name, packing);
            entry.LastWriteTime = new DateTimeOffset(1980, 1, 1, 0, 0, 0, TimeSpan.Zero);
            using var stream = entry.Open();
            stream.Write(data);
        }
    }
}
