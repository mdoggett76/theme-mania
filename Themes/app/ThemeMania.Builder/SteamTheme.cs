using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace ThemeMania.Builder;

/// <summary>
/// The theme for Steam with Millennium, written into &lt;Steam&gt;\millennium\themes\&lt;Name&gt; .
///
/// Steam's class names are hashed and change between Steam updates, and it exposes no colour variables, so this reads the
/// installed Steam stylesheets (steamui\css) and writes every rule that uses one of Steam's own colours again with the
/// theme's (same selectors, with "html" before them so that they win over Steam's own rule). Run it again after a Steam
/// update if parts of the theme stop applying.
///
/// Blue-grey surfaces become near-black greys, Steam's blue accents the theme's accent, blue-tinted text greys its text
/// colour. White, pure greys and the coloured collection tags are left alone.
/// </summary>
public sealed partial class SteamTheme(Palette p)
{
    [GeneratedRegex(@"^(color|background(-color|-image)?|border(-top|-bottom|-left|-right)?(-color)?|outline(-color)?|box-shadow|text-shadow|fill|stroke|caret-color|text-decoration-color|column-rule-color)$")]
    private static partial Regex ColourProperty();

    [GeneratedRegex(@"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*(?:,\s*[\d.]+\s*)?\)")]
    private static partial Regex Colour();

    [GeneratedRegex(@"[\d.]+")] private static partial Regex Number();
    [GeneratedRegex(@"([^{}]+)\{([^{}]*)\}")] private static partial Regex Frame();
    [GeneratedRegex(@"^(html|:root)\b")] private static partial Regex Top();
    [GeneratedRegex(@"\{\{|\}\}|\{(\w+)\}")] private static partial Regex Slot();

    private static (Rgb Colour, double Alpha) Read(string text)
    {
        if (!text.StartsWith('#'))
        {
            double[] n = [.. Number().Matches(text).Select(m => double.Parse(m.Value, CultureInfo.InvariantCulture))];
            return (new((int)n[0], (int)n[1], (int)n[2]), n.Length > 3 ? n[3] : 1);
        }
        string hex = text[1..];
        if (hex.Length == 3) hex = string.Concat(hex.Select(c => new string(c, 2)));
        return (Rgb.Parse(hex), hex.Length == 8 ? Convert.ToInt32(hex[6..], 16) / 255.0 : 1);
    }

    private static string Css((double R, double G, double B) c, double alpha = 1)
    {
        static int Part(double v) => Math.Clamp((int)Math.Round(v), 0, 255);
        return alpha >= 0.999 ? $"#{Part(c.R):x2}{Part(c.G):x2}{Part(c.B):x2}"
            : string.Create(CultureInfo.InvariantCulture, $"rgba({Part(c.R)},{Part(c.G)},{Part(c.B)},{alpha:F3})");
    }

    private static (double, double, double) Between(Rgb a, Rgb b, double t) => (a.R + (b.R - a.R) * t, a.G + (b.G - a.G) * t, a.B + (b.B - a.B) * t);
    private static (double, double, double) Times(Rgb c, double k) => (c.R * k, c.G * k, c.B * k);

    /// <summary>The theme's colour for one of Steam's; null to leave it as it is.</summary>
    public string? Themed(string colour)
    {
        var (c, alpha) = Read(colour);
        if (c == new Rgb(0x5c, 0x7e, 0x10)) return Css(Times(p.SteamBell, 1), alpha);               // the notification bell
        var (turn, s, v) = c.Hsv();
        double hue = turn * 360;
        int range = Math.Max(c.R, Math.Max(c.G, c.B)) - Math.Min(c.R, Math.Min(c.G, c.B));
        bool blue = hue is >= 185 and <= 235;
        (double, double, double)? own = 0 switch
        {
            _ when blue && s > 0.55 && v > 0.9 => Between(p.Green, p.GreenHi, Math.Min(1, (v - 0.9) * 10 + (1 - s))),       // blue accents
            _ when blue && s > 0.55 && v > 0.6 => Between(p.GreenLo, p.Green, (v - 0.6) / 0.3),
            _ when blue && s > 0.55 && v > 0.35 => Times(p.GreenLo, v / 0.6),
            _ when blue && s > 0.20 && v > 0.75 => Between(p.UiText, p.GreenHi, Math.Min(1, (s - 0.2) / 0.35)),             // light blues: gradient ends, glows
            _ when blue && s > 0.60 && v <= 0.35 => Times(p.GreenLo, v / 0.35 * 0.55),                                       // dark full blues
            _ when blue && s is >= 0.30 and <= 0.60 && v is >= 0.30 and <= 0.60 => Times(p.SteamSelection, v / 0.45),        // selected rows, highlights
            _ when hue is >= 180 and <= 245 && v < 0.42 && s < 0.60 && range >= 3 => Surface(v * 0.72 * 255),                // blue-grey surfaces: darker, more neutral
            _ when v >= 0.38 && s < 0.20 && c.B >= c.R && range >= 2 => Times(p.UiText, Math.Min(1, v / 0.87)),              // bluish text greys
            _ => null,
        };
        return own is { } found ? Css(found, alpha) : null;
    }

    private (double, double, double) Surface(double level) => p.SteamSurfaceTint is [var r, var g, var b] ? (level * r, level * g, level * b) : default;

    /// <summary>A property's value with Steam's colours changed; null when it has none.</summary>
    private string? Recoloured(string value)
    {
        bool changed = false;
        string text = Colour().Replace(value, m =>
        {
            if (Themed(m.Value) is not { } own) return m.Value;
            changed = true;
            return own;
        });
        return changed ? text : null;
    }

    private static string Winning(string selectors) => string.Join(',', selectors.Split(',', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries)
        .Select(s => Top().IsMatch(s) ? s : "html " + s));

    private static IEnumerable<(string Name, string Value)> Declarations(string body) =>
        from part in body.Split(';') let colon = part.IndexOf(':') where colon >= 0 select (part[..colon].Trim(), part[(colon + 1)..]);

    /// <summary>The rules of a stylesheet that need one of the theme's: also those inside @media and the like, and animations.</summary>
    public IEnumerable<string> Rules(string css)
    {
        for (int at = 0; css.IndexOf('{', at) is >= 0 and var open;)
        {
            int depth = 1, end = open + 1;
            for (; end < css.Length && depth > 0; end++) depth += css[end] switch { '{' => 1, '}' => -1, _ => 0 };
            string head = css[at..open].Trim(), body = css[(open + 1)..Math.Max(open + 1, end - 1)];
            at = end;
            if (head.StartsWith("@keyframes") || head.StartsWith("@-webkit-keyframes"))
            {
                if (Animation(body) is { } frames) yield return head + "{" + frames + "}";       // same name, defined later: it takes the place of Steam's
            }
            else if (head.StartsWith("@media") || head.StartsWith("@supports") || head.StartsWith("@container"))
            {
                if (string.Concat(Rules(body)) is { Length: > 0 } inner) yield return head + "{" + inner + "}";
            }
            else if (head != "" && !head.StartsWith('@'))
            {
                var ours = new List<string>();
                foreach (var (name, value) in Declarations(body))
                    if (name.ToLowerInvariant() is var property && ColourProperty().IsMatch(property) && Recoloured(value.Replace("!important", "")) is { } own)
                        ours.Add($"{property}:{own.Trim()}{(value.Contains("!important") ? " !important" : "")}");
                if (ours.Count > 0) yield return Winning(head) + "{" + string.Join(';', ours) + "}";
            }
        }
    }

    private string? Animation(string body)
    {
        bool changed = false;
        var frames = new StringBuilder();
        foreach (Match frame in Frame().Matches(body))
            frames.Append(frame.Groups[1].Value.Trim()).Append('{').AppendJoin(';', Declarations(frame.Groups[2].Value).Select(d =>
            {
                string? own = ColourProperty().IsMatch(d.Name.ToLowerInvariant()) ? Recoloured(d.Value) : null;
                changed |= own is not null;
                return d.Name + ":" + (own ?? d.Value).Trim();
            })).Append('}');
        return changed ? frames.ToString() : null;
    }

    private string Extras() => $"\n/* ---- {p.Name} extras ---- */" + Slot().Replace(p.SteamExtraCss, m => m.Value switch
    {
        "{{" => "{", "}}" => "}",
        "{thumb_hover}" => Css(Times(p.GreenLo, 1)), "{page_bg}" => Css(Times(p.Bg0, 1)),
        _ => throw new InvalidDataException($"the theme's STEAM_EXTRA_CSS has {m.Value}, which is not known"),
    });

    public void Build(string build, string steam, Action<string> say)
    {
        var still = Picture.Load(Output.Backdrop(build, p.BackdropStill));
        var decoder = Encoding.GetEncoding("utf-8", EncoderFallback.ExceptionFallback, new DecoderReplacementFallback(""));
        string[] rules = [.. Directory.GetFiles(Path.Combine(steam, "steamui", "css"), "*.css").Where(f => Path.GetFileName(f) != "virtualkeyboard.css")
            .Order(StringComparer.Ordinal).SelectMany(f => Rules(decoder.GetString(File.ReadAllBytes(f)).ReplaceLineEndings("\n")))];
        string css = $"/* {p.Name} theme for Steam - made by Theme Mania from Steam's own stylesheets */\n" + string.Join('\n', rules) + Extras();
        string folder = Directory.CreateDirectory(Path.Combine(steam, "millennium", "themes", p.Name)).FullName;
        foreach (string name in new[] { "libraryroot.custom.css", "friends.custom.css" }) Output.Text(Path.Combine(folder, name), css);
        still.Resize(960, 540).SaveJpeg(Path.Combine(folder, "splash.jpg"), 88);
        still.Resize(480, 270).SaveJpeg(Path.Combine(folder, "header.jpg"), 88);
        Output.Json(Path.Combine(folder, "skin.json"), new JsonObject
        {
            ["name"] = p.Name, ["author"] = p.Author, ["description"] = p.Description, ["version"] = "1.0.0",
            ["header_image"] = "header.jpg", ["splash_image"] = "splash.jpg", ["tags"] = p.Tags,
            ["github"] = new JsonObject { ["owner"] = "local", ["repo_name"] = p.Slug }, ["UseDefaultPatches"] = true,
        });
        say($"{rules.Length} rules, {css.Length / 1024} KB in {folder}");
    }

    /// <summary>Makes the theme the one Millennium shows, in its settings file. Everything else there is kept.</summary>
    public void Select(string config)
    {
        var settings = JsonNode.Parse(File.ReadAllText(config))!.AsObject();
        if (!settings.ContainsKey("themes")) settings["themes"] = new JsonObject();
        settings["themes"]!["activeTheme"] = p.Name;
        Output.Json(config, settings);
    }
}
