using System.IO.Compression;
using System.Text.Json.Nodes;
using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Directory Opus 13 Lister Theme, build\&lt;theme&gt;\opus\&lt;Name&gt;.dlt, and opus.json, facts for Setup-Theme.ps1.
///
/// A .dlt is a zip: theme.xml (the colour settings), preview.jpg (the thumbnail in Preferences &gt; Themes) and an empty
/// Images/ folder. Opus only stores colours that differ from its defaults, so the theme lists every colour it sets.
///
/// Which colours to set comes from opus_template.json: the setting names of a complete Opus 13 dark theme, each with a
/// reference colour that says what role it plays. The reference colours are changed like this:
///   greys             to the theme's surfaces and text shades, by level
///   the blue family   to the theme's accent, keeping each shade's lightness relative to the main accent
///   everything else   (reds for errors, purple = compressed, green = encrypted, yellow = search, pie charts) is kept,
///                     because those colours carry meaning.
/// Fonts and layout are not touched: the theme says fonts="no" and images="no".
/// Apply:  dopusrt /cmd Prefs THEMEIMPORT="&lt;file&gt;"  then  dopusrt /cmd Prefs THEMENAME="&lt;Name&gt;" THEMELOAD
/// </summary>
public sealed class OpusTheme(Palette p) : IStep
{
    private static readonly JsonObject Template = ReadTemplate();

    private static JsonObject ReadTemplate()
    {
        using var file = typeof(OpusTheme).Assembly.GetManifestResourceStream("opus_template.json")!;
        return JsonNode.Parse(file)!.AsObject();
    }

    /// <summary>Grey level in the reference, and the theme's own shade for it; straight lines between them.</summary>
    private readonly (int Level, Rgb Colour)[] _greys =
    [
        (0x00, Black), (0x10, Mix(p.Bg0, Black, 0.4)), (0x18, p.Bg0), (0x20, p.Bg1), (0x30, p.Bg2), (0x40, p.Bg3), (0x50, p.Bg4),
        (0x5c, p.Line), (0x80, p.TextInactive), (0xa0, p.Text2), (0xc0, Mix(p.Text2, p.Text, 0.55)), (0xe1, p.Text), (0xff, White),
    ];

    private Rgb Grey(int level)
    {
        int i = Math.Max(1, Array.FindIndex(_greys, g => level <= g.Level));
        var (low, high) = (_greys[i - 1], _greys[i]);
        return Mix(low.Colour, high.Colour, (double)(level - low.Level) / (high.Level - low.Level));
    }

    /// <summary>The same shade of the theme's accent: lightness is scaled so that the reference accent (#0080ff) lands exactly on it.</summary>
    private Rgb Accent(Rgb c)
    {
        const double reference = 0.5;
        var (hue, lightness, saturation) = p.Green.Hls();
        var (_, l, s) = c.Hls();
        l = l <= reference ? l / reference * lightness : lightness + (l - reference) / (1 - reference) * (1 - lightness);
        return FromHls(hue, l, Math.Min(1, saturation * (s > 0 ? s : 1)));
    }

    /// <summary>A reference colour ("#rrggbb", with "aa" after it for some) in the theme's colours. "none" stays.</summary>
    private string Themed(string value)
    {
        if (!value.StartsWith('#')) return value;
        Rgb c = Parse(value);
        Rgb? own = Math.Max(c.R, Math.Max(c.G, c.B)) - Math.Min(c.R, Math.Min(c.G, c.B)) < 12 ? Grey((int)Math.Round((c.R + c.G + c.B) / 3.0))
            : c.Hls().Hue * 360 is >= 190 and <= 225 ? Accent(c) : null;
        return own is { } colour ? colour.Hex().ToLowerInvariant() + value[7..] : value;
    }

    private static string Quoted(string value)
    {
        value = value.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace("\n", "&#10;").Replace("\r", "&#13;").Replace("\t", "&#9;");
        return !value.Contains('"') ? $"\"{value}\"" : !value.Contains('\'') ? $"'{value}'" : $"\"{value.Replace("\"", "&quot;")}\"";
    }

    private static string Attributes(IEnumerable<KeyValuePair<string, string>> values) => string.Join(' ', values.Select(v => $"{v.Key}={Quoted(v.Value)}"));

    private static IEnumerable<KeyValuePair<string, string>> Of(string group) => Template[group]!.AsObject().Select(v => KeyValuePair.Create(v.Key, v.Value!.GetValue<string>()));

    private IEnumerable<KeyValuePair<string, string>> ThemedOf(string group) => Of(group).Select(v => KeyValuePair.Create(v.Key, Themed(v.Value)));

    private string Xml() => string.Join('\n',
    [
        """<?xml version="1.0" encoding="UTF-8"?>""",
        $"<opus_theme_nc {Attributes(new OrderedDictionary<string, string>
        {
            ["author"] = p.Author, ["blending"] = "yes", ["color_set_bank"] = "dark", ["colors"] = "yes",
            ["desc"] = $"{p.Name} colours, matching the {p.Name} WindowBlinds skin", ["fonts"] = "no", ["images"] = "no",
            ["min_version_beta"] = "0", ["min_version_major"] = "13", ["min_version_minor"] = "0", ["name"] = p.Name,
            ["opus_version_beta"] = "0", ["opus_version_major"] = "13", ["opus_version_minor"] = "26", ["syscols"] = "yes",
        })}>",
        "\t<images>\n\t\t<lister_images />\n\t</images>",
        "\t<fonts />",
        "\t<font_flags />",
        "\t<colors version=\"13\">",
        .. Template["gridlines"]!.GetValue<string>().Split('\n', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries).Select(line => "\t\t" + line),
        "\t\t<system_colors_enabled />",
        $"\t\t<system_colors {Attributes(ThemedOf("system_colors"))} />",
        $"\t\t<named_color_bools {Attributes(Of("named_color_bools"))} />",
        $"\t\t<named_dwords {Attributes(Of("named_dwords"))} />",
        $"\t\t<named_colors {Attributes(ThemedOf("named_colors"))} />",
        "\t</colors>",
        "</opus_theme_nc>",
        "",
    ]);

    public void Build(string build, Action<string> say)
    {
        byte[] preview = Picture.Load(Output.Backdrop(build, p.BackdropStill)).Resize(960, 540).Jpeg(88);
        string folder = Output.Emptied(build, "opus"), file = $"{p.Name}.dlt";
        Output.Zip(Path.Combine(folder, file),
            [("Images/", []), ("preview.jpg", preview), ("theme.xml", [0xEF, 0xBB, 0xBF, .. Output.Utf8(Xml())])], CompressionLevel.NoCompression);
        const string shows = "fd_background_source";                      // the colour that tells Setup-Theme.ps1 whether it is applied
        Output.Json(Path.Combine(folder, "opus.json"), new JsonObject
        {
            ["name"] = p.Name, ["file"] = file, ["check"] = new JsonObject { [shows] = Themed(Template["named_colors"]![shows]!.GetValue<string>()) },
        }, indent: 1);
        say($"Opus theme at {Path.Combine(folder, file)}");
    }
}
