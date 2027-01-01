using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder.Setup;

/// <summary>
/// JSON with comments, as VS Code keeps its settings: one top-level value read or set, and every other character kept.
/// Comments, strings and nested values are skipped, never parsed or written again.
/// </summary>
public static class JsonComments
{
    private sealed record Top(int Start, int Close, Dictionary<string, Range> Keys);

    /// <summary>The value of a top-level key; null when it is not there or cannot be read.</summary>
    public static JsonNode? Get(string text, string key)
    {
        if (Read(text) is not { } top || !top.Keys.TryGetValue(key, out var value)) return null;
        try { return JsonNode.Parse(text[value]); }
        catch (JsonException) { return null; }
    }

    /// <summary>The text with one top-level key set. A FormatException when it is not an object.</summary>
    public static string Set(string text, string key, string value)
    {
        string entry = $"{Output.Quoted(key)}: {Output.Quoted(value)}";
        if (string.IsNullOrWhiteSpace(text)) return $"{{\n    {entry}\n}}\n";
        var (start, close, keys) = Read(text) ?? throw new FormatException("not a JSON object");
        if (keys.TryGetValue(key, out var old)) return text[..old.Start] + Output.Quoted(value) + text[old.End..];
        string newLine = text.Contains("\r\n") ? "\r\n" : "\n", body = text[start..close];
        var indent = Regex.Match(body, "\n([ \t]+)\"");
        entry = newLine + (indent.Success ? indent.Groups[1].Value : "    ") + entry;
        if (keys.Count > 0) return text[..start] + entry + "," + text[start..];
        return text[..start] + entry + (string.IsNullOrWhiteSpace(body) ? newLine : body) + text[close..];
    }

    /// <summary>Where the top-level object's braces and values are; null when the text has no such object.</summary>
    private static Top? Read(string text)
    {
        int n = text.Length;
        bool At(int i, string what) => string.CompareOrdinal(text, i, what, 0, what.Length) == 0;
        int After(string what, int from) => text.IndexOf(what, Math.Min(from, n), StringComparison.Ordinal) is >= 0 and var at ? at + what.Length : n;

        int SkipSpace(int i)
        {
            while (i < n)
            {
                if (text[i] is ' ' or '\t' or '\r' or '\n' or '\uFEFF') i++;
                else if (At(i, "//")) i = After("\n", i);
                else if (At(i, "/*")) i = After("*/", i + 2);
                else break;
            }
            return i;
        }

        int SkipString(int i)
        {
            for (i++; i < n && text[i] != '"';) i += text[i] == '\\' ? 2 : 1;
            return Math.Min(i + 1, n);
        }

        int SkipValue(int i)
        {
            for (int depth = 0; i < n;)
            {
                char c = text[i];
                if (c == '"')
                {
                    i = SkipString(i);
                    if (depth == 0) return i;
                    continue;
                }
                if (At(i, "//") || At(i, "/*"))
                {
                    i = SkipSpace(i);
                    continue;
                }
                if (c is '{' or '[') depth++;
                else if (c is '}' or ']')
                {
                    if (depth == 0) return i;
                    if (--depth == 0) return i + 1;
                }
                else if (depth == 0 && c is ',' or ' ' or '\t' or '\r' or '\n') return i;
                i++;
            }
            return i;
        }

        int i = SkipSpace(0);
        if (i >= n || text[i] != '{') return null;
        int start = i + 1;
        var keys = new Dictionary<string, Range>();
        i = SkipSpace(start);
        while (i < n && text[i] != '}')
        {
            if (text[i] == ',')
            {
                i = SkipSpace(i + 1);
                continue;
            }
            if (text[i] != '"') return null;
            int end = SkipString(i);
            string key;
            try { key = JsonSerializer.Deserialize<string>(text[i..end])!; }
            catch (JsonException) { return null; }
            i = SkipSpace(end);
            if (i >= n || text[i] != ':') return null;
            int from = SkipSpace(i + 1), to = SkipValue(from);
            if (to <= from) return null;
            keys[key] = from..to;
            i = SkipSpace(to);
        }
        return i >= n ? null : new(start, i, keys);
    }
}
