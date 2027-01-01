using System.Text.Json.Nodes;

namespace ThemeMania.Builder;

/// <summary>
/// A theme's names and colours, from build\&lt;theme&gt;\palette.json, which the engine writes from the theme's theme.py
/// (engine\theme.py). The colours carry the palette's own role names: Green is the primary accent whatever its hue, Red
/// the close and alert colour, GradEnd the end of the signature gradient.
/// </summary>
public sealed class Palette
{
    /// <summary>The form of palette.json: PALETTE_FORMAT in engine\theme.py.</summary>
    public const int Format = 1;

    private readonly JsonObject _values;

    public Palette(JsonObject file)
    {
        if (file["format"]?.GetValue<int>() != Format) throw new InvalidDataException("palette.json was written by another version of the engine: run the info step again");
        Slug = file["slug"]!.GetValue<string>();
        _values = file["values"]!.AsObject();
    }

    public static Palette Load(string path) => new(JsonNode.Parse(File.ReadAllText(path))!.AsObject());

    private JsonNode Value(string name) => _values[name] ?? throw new InvalidDataException($"the theme's theme.py has no {name}");
    private string Words(string name) => Value(name).GetValue<string>();
    private Rgb Colour(string name) => Value(name).AsArray() is var c ? new(c[0]!.GetValue<int>(), c[1]!.GetValue<int>(), c[2]!.GetValue<int>()) : default;

    public string Slug { get; }
    public string Name => Words("NAME");
    public string Author => Words("AUTHOR");

    /// <summary>The theme's description for a program other than WindowBlinds.</summary>
    public string AppDescription => Words("DESCRIPTION").Replace("WindowBlinds skin", "desktop theme");

    // surfaces, darkest to lightest, and the lines between them
    public Rgb Bg0 => Colour("BG_0");
    public Rgb Bg1 => Colour("BG_1");
    public Rgb Bg2 => Colour("BG_2");
    public Rgb Bg3 => Colour("BG_3");
    public Rgb Bg4 => Colour("BG_4");
    public Rgb Line => Colour("LINE");
    public Rgb LineDim => Colour("LINE_DIM");
    public Rgb TitleBg => Colour("TITLE_BG");
    public Rgb TitleBgInactive => Colour("TITLE_BG_INACTIVE");

    // accents
    public Rgb Green => Colour("GREEN");
    public Rgb GreenHi => Colour("GREEN_HI");
    public Rgb Red => Colour("RED");
    public Rgb GradEnd => Colour("GRAD_END");
    public Rgb GradEndHi => Colour("GRAD_END_HI");
    public Rgb RedHi => Colour("RED_HI");
    public Rgb Warn => Colour("WARN");

    // text
    public Rgb Text => Colour("TEXT");
    public Rgb Text2 => Colour("TEXT_2");
    public Rgb TextDisabled => Colour("TEXT_DISABLED");
    public Rgb TextOnGreen => Colour("TEXT_ON_GREEN");
    public Rgb TitleText => Colour("TITLE_TEXT");
    public Rgb TitleTextInactive => Colour("TITLE_TEXT_INACTIVE");
    public Rgb UiText => Colour("UI_TEXT");

    public Rgb SkinSelection => Colour("SKIN_SELECTION");
    public Rgb ScrollThumb => Colour("SCROLL_THUMB");

    /// <summary>The theme's Windows Terminal colours, in the order theme.py gives them.</summary>
    public IEnumerable<(string Name, Rgb Colour)> Terminal =>
        from entry in Value("WT_SCHEME").AsObject()
        where entry.Value is JsonValue v && v.TryGetValue(out string? text) && text.StartsWith('#')
        select (entry.Key, Rgb.Parse(entry.Value.GetValue<string>()));

    /// <summary>One Windows Terminal colour as theme.py writes it; <paramref name="otherwise"/> when the theme leaves it out.</summary>
    public string TerminalText(string name, Rgb? otherwise = null) =>
        Value("WT_SCHEME")[name]?.GetValue<string>() ?? otherwise?.Hex() ?? throw new InvalidDataException($"the theme's WT_SCHEME has no {name}");
}
