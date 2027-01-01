using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Library;

/// <summary>release.json: this copy's version, and the GitHub repository its updates come from.</summary>
public sealed record Release(string Version, string Repository)
{
    public static Release Load(string? library)
    {
        foreach (var folder in new[] { AppContext.BaseDirectory, library, library == null ? null : Path.Combine(library, "installer") })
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
