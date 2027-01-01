using System.Text;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder.Skin;

/// <summary>
/// One of a skin's settings files: [sections] of key=value lines. Only the lines that change are written anew; all others,
/// comments and line ends too, stay exactly as they were.
/// </summary>
public sealed partial class SkinFile
{
    private readonly string _path, _newLine;

    public SkinFile(string path)
    {
        string text = Encoding.Latin1.GetString(File.ReadAllBytes(path));
        (_path, _newLine) = (path, text.Contains("\r\n") ? "\r\n" : "\n");
        Lines = [.. text.Split(_newLine)];
    }

    public List<string> Lines { get; set; }
    public int Changes { get; private set; }

    [GeneratedRegex(@"^\[(.+)\]\s*$")]
    private static partial Regex Heading();

    private static string Key(string line) => line.Split('=', 2)[0].Trim();
    private static string Value(string line) => line.Split('=', 2) is [_, var value] ? value.Trim() : "";

    private (int Start, int End)? Section(string name)
    {
        int start = Lines.FindIndex(l => Heading().IsMatch(l) && l.Trim()[1..^1].Equals(name, StringComparison.OrdinalIgnoreCase));
        if (start < 0) return null;
        int end = Lines.FindIndex(start + 1, l => Heading().IsMatch(l));
        return (start, end < 0 ? Lines.Count : end);
    }

    public void Set(string section, string key, object value)
    {
        string line = $"{key}={value}";
        if (Section(section) is not var (start, end))
        {
            Lines.AddRange([$"[{section}]", line, ""]);
            Changes++;
            return;
        }
        int at = Lines.FindIndex(start + 1, end - start - 1, l => Key(l).Equals(key, StringComparison.OrdinalIgnoreCase));
        if (at >= 0)
        {
            if (Value(Lines[at]) == value.ToString()) return;
            Lines[at] = $"{Key(Lines[at])}={value}";
        }
        else
        {
            while (end > start + 1 && Lines[end - 1].Trim() == "") end--;
            Lines.Insert(end, line);
        }
        Changes++;
    }

    public void Set(string section, params (string Key, object Value)[] values)
    {
        foreach (var (key, value) in values) Set(section, key, value);
    }

    /// <summary>Gives every line with one of these keys its value, in whatever section it is. Says if there were any.</summary>
    public bool SetEverywhere(IReadOnlyDictionary<string, string> values)
    {
        bool any = false;
        for (int i = 0; i < Lines.Count; i++)
            if (Lines[i].Contains('=') && values.TryGetValue(Key(Lines[i]), out string? value))
            {
                Lines[i] = $"{Key(Lines[i])}={value}";
                any = true;
            }
        return any;
    }

    public void Save() => File.WriteAllBytes(_path, Encoding.Latin1.GetBytes(string.Join(_newLine, Lines)));
}
