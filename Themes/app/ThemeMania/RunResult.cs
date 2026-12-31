using System.Text.RegularExpressions;

namespace ThemeMania;

/// <summary>One part's line in Setup-Theme.ps1's summary table.</summary>
public sealed record PartResult(string Part, string Status, string Note);

/// <summary>
/// What an Apply ended with, read from everything Setup-Theme.ps1 printed.
///
/// The script ends with a summary table (Part, Status, Note) and, under "Still to do by hand:", numbered steps that can be
/// several lines long. A part whose status is "by hand" has not failed: its files are ready, and the program concerned
/// (Google Chrome, for one) only takes a theme from inside the program.
/// </summary>
public sealed partial record RunResult(IReadOnlyList<PartResult> Results, IReadOnlyList<string> Steps, string PromptBlocked)
{
    private IReadOnlyList<string> With(string status) => Results.Where(r => r.Status == status).Select(r => r.Part).ToList();

    public IReadOnlyList<string> Failed => With("failed");
    public IReadOnlyList<string> ByHand => With("by hand");
    public IReadOnlyList<string> Done => With("done");
    public IReadOnlyList<string> Skipped => With("skipped");

    [GeneratedRegex(@"^(\S+)\s+(would apply|by hand|skipped|failed|done)\b\s*(.*)$", RegexOptions.IgnoreCase)]
    private static partial Regex Row();

    [GeneratedRegex(@"^\s+[0-9]+\.\s+(.*)$")]
    private static partial Regex Step();

    [GeneratedRegex(@"Prompt line not set for (.+?): PowerShell")]
    private static partial Regex Blocked();

    public static RunResult Read(string log)
    {
        var lines = log.ReplaceLineEndings("\n").Split('\n');
        var results = new List<PartResult>();
        int start = Array.FindIndex(lines, l => l.Contains("= Summary ="));
        for (int i = start + 1; start >= 0 && i < lines.Length; i++)
        {
            var line = lines[i];
            if (line.StartsWith("Still to do by hand:") || line.StartsWith("Nothing to do by hand.")) break;
            var m = Row().Match(line);
            if (m.Success && m.Groups[1].Value is not ("Part" or "----"))
                results.Add(new PartResult(m.Groups[1].Value, m.Groups[2].Value.ToLowerInvariant(), m.Groups[3].Value.Trim()));
            else if (results.Count > 0 && line.StartsWith(' ') && line.Trim().Length > 0)                 // a long note, wrapped by the table
                results[^1] = results[^1] with { Note = (results[^1].Note + " " + line.Trim()).Trim() };
        }

        var steps = new List<string>();
        int todo = Array.IndexOf(lines, "Still to do by hand:");
        for (int i = todo + 1; todo >= 0 && i < lines.Length; i++)
        {
            var line = lines[i];
            if (line.Trim().Length == 0 || line.StartsWith("Good to know:") || line.StartsWith("Log and backups:")) break;
            var m = Step().Match(line);
            if (m.Success) steps.Add(m.Groups[1].Value.TrimEnd());
            else if (steps.Count > 0) steps[^1] += "\n" + line.Trim();
        }
        var blocked = Blocked().Match(log);
        return new RunResult(results, steps, blocked.Success ? blocked.Groups[1].Value.Trim() : "");
    }

    public string StepsText => string.Join("\n\n", Steps.Select((s, n) => $"{n + 1}. {s}"));

    /// <summary>The sentence at the top of the result window, and whether it is good news.</summary>
    public (string Words, bool Good) Headline(string theme, bool ok, IReadOnlyCollection<string> missed)
    {
        if (!ok || Failed.Count > 0 || missed.Count > 0) return ($"{theme} finished with problems.", false);
        return Steps.Count switch
        {
            0 => ($"{theme} has been applied.", true),
            1 => ($"{theme} has been applied. One thing is left for you to do.", true),
            _ => ($"{theme} has been applied. {Steps.Count} things are left for you to do.", true),
        };
    }
}
