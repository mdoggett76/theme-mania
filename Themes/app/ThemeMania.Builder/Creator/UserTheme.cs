using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Creator;

/// <summary>What is fixed about a theme the user made, and its palette values.</summary>
public static class UserTheme
{
    /// <summary>The still of the backdrop that the skin and the app themes use.</summary>
    public const string Still = "still_0000.png";

    /// <summary>Theme Mania's own sound design that a user's theme borrows: clean, neutral tones.</summary>
    public const string DefaultSounds = "reactor";

    private static string Words(JsonObject theme, string name) => theme[name]?.GetValue<string>() ?? "";

    /// <summary>Every value of the theme by its palette name, worked out from its definition (user_theme.json).</summary>
    public static JsonObject Values(JsonObject theme)
    {
        string name = Words(theme, "name");
        var values = new JsonObject
        {
            ["NAME"] = name, ["AUTHOR"] = Words(theme, "author"), ["WORDMARK"] = name.ToUpperInvariant(), ["DESCRIPTION"] = Words(theme, "description"),
            ["TAGS"] = theme["tags"]?.DeepClone() ?? new JsonArray(), ["SKIN_NOTES"] = "made with the Theme Mania theme creator", ["SKIN_CATEGORY"] = "Abstract",
            ["USER_THEME"] = true,
        };
        foreach (var (key, value) in new UserPalette(theme["seeds"] as JsonObject).Values) values[key] = value!.DeepClone();
        return JsonNode.Parse(values.ToJsonString())!.AsObject();             // as if read from a file: a number can then be taken as a whole one or not
    }
}
