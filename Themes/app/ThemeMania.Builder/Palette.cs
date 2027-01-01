using System.Text.Json.Nodes;

namespace ThemeMania.Builder;

/// <summary>
/// A theme's names and colours (see ThemeLibrary for where they come from). The colours carry the palette's own role names:
/// Green is the primary accent whatever its hue, Red the close and alert colour, GradEnd the end of the signature gradient.
/// </summary>
public sealed class Palette
{
    /// <summary>The form of palette.json, which engine\theme.py reads.</summary>
    private const int Format = 1;

    private readonly JsonObject _values;

    public Palette(string slug, JsonObject values) => (Slug, _values) = (slug, values);

    public Palette(JsonObject file)
    {
        if (file["format"]?.GetValue<int>() != Format) throw new InvalidDataException("palette.json was written by another version of the engine: run the info step again");
        Slug = file["slug"]!.GetValue<string>();
        _values = file["values"]!.AsObject();
    }

    public static Palette Load(string path) => new(JsonNode.Parse(System.IO.File.ReadAllText(path))!.AsObject());

    /// <summary>The palette as palette.json holds it.</summary>
    public JsonObject File() => new() { ["format"] = Format, ["slug"] = Slug, ["values"] = _values.DeepClone() };

    /// <summary>A value by its palette name; null when the theme does not have it.</summary>
    public JsonNode? Find(string name) => _values[name];

    private JsonNode Value(string name) => _values[name] ?? throw new InvalidDataException($"the theme's definition has no {name}");
    private string Words(string name) => Value(name).GetValue<string>();
    private double Number(string name, double? otherwise = null) => _values[name]?.GetValue<double>() ?? otherwise ?? Value(name).GetValue<double>();
    public Rgb Colour(string name) => Colour(Value(name));
    private static Rgb Colour(JsonNode value) => value.AsArray() is var c ? new(c[0]!.GetValue<int>(), c[1]!.GetValue<int>(), c[2]!.GetValue<int>()) : default;

    public string Slug { get; }
    public string Name => Words("NAME");
    public string Author => Words("AUTHOR");

    public string Description => Words("DESCRIPTION");

    /// <summary>The theme's description for a program other than WindowBlinds.</summary>
    public string AppDescription => Description.Replace("WindowBlinds skin", "desktop theme");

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
    public Rgb GreenLo => Colour("GREEN_LO");
    public Rgb Red => Colour("RED");
    public Rgb RedHi => Colour("RED_HI");
    public Rgb RedLo => Colour("RED_LO");
    public Rgb GradEnd => Colour("GRAD_END");
    public Rgb GradEndHi => Colour("GRAD_END_HI");
    public Rgb GradEndLo => Colour("GRAD_END_LO");
    public Rgb Warn => Colour("WARN");
    public Rgb WarnLo => Colour("WARN_LO");

    // text
    public Rgb Text => Colour("TEXT");
    public Rgb Text2 => Colour("TEXT_2");
    public Rgb TextInactive => Colour("TEXT_INACTIVE");
    public Rgb TextDisabled => Colour("TEXT_DISABLED");
    public Rgb TextOnGreen => Colour("TEXT_ON_GREEN");
    public Rgb TextOnRed => Colour("TEXT_ON_RED");
    public Rgb TitleText => Colour("TITLE_TEXT");
    public Rgb TitleTextInactive => Colour("TITLE_TEXT_INACTIVE");
    public Rgb UiText => Colour("UI_TEXT");

    // the WindowBlinds skin
    public Rgb Accent => Colour("ACCENT");
    public Rgb SkinSelection => Colour("SKIN_SELECTION");
    public Rgb SkinDisabledText => Colour("SKIN_DISABLED_TEXT");
    public Rgb ProgressSheen => Colour("PROGRESS_SHEEN");
    public Rgb PreviewBg => Colour("PREVIEW_BG");
    public string SkinNotes => Words("SKIN_NOTES");
    public string SkinCategory => Words("SKIN_CATEGORY");

    /// <summary>The theme's name as it is written large: on the skin's loading panel and in the backdrop.</summary>
    public string Wordmark => _values["WORDMARK"]?.GetValue<string>() ?? Name.ToUpperInvariant();
    public Rgb ScrollThumb => Colour("SCROLL_THUMB");

    // the Windows taskbar, and the title bar's buttons
    public Rgb TaskbarBg => Colour("TASKBAR_BG");
    public Rgb TaskbarHover => Colour("TASKBAR_HOVER");
    public Rgb TaskbarActive => Colour("TASKBAR_ACTIVE");
    public Rgb CapGreen => Colour("CAP_GREEN");
    public Rgb CapRed => Colour("CAP_RED");

    /// <summary>How idle title bar buttons look: "plate", "glyph" (no plate), or anything else for plain ones.</summary>
    public string CaptionStyle => Words("CAPTION_STYLE");

    /// <summary>The Start button's emblem: a name from Art\Emblems.cs.</summary>
    public string StartEmblem => _values["START_EMBLEM"]?.GetValue<string>() ?? "hexagon";

    /// <summary>Above 1, the middle part of every blend of two colours is narrower.</summary>
    public double GradientSharp => Number("GRADIENT_SHARP", 1);

    /// <summary>A wash over the left end of the taskbar, for a theme whose first colour is too dark there.</summary>
    public (Rgb Colour, int Strength)? TaskbarLeftWash =>
        _values["TASKBAR_LEFT_WASH"] is JsonArray w ? (Colour(w[0]!), w[1]!.GetValue<int>()) : null;

    public Rgb CursorFill => Colour("CURSOR_FILL");

    /// <summary>How the icons of programs take the theme's colours: hues in degrees, and how much colour and light the cool side keeps.</summary>
    public (double WarmHue, double CoolHue, double SplitHue, double CoolSaturation, double CoolValue, int Direction) Recolour =>
        (Number("RECOLOR_WARM_HUE"), Number("RECOLOR_COOL_HUE"), Number("RECOLOR_SPLIT_HUE"), Number("RECOLOR_COOL_SAT", 1), Number("RECOLOR_COOL_VALUE", 1),
         (int)Number("RECOLOR_DIRECTION", 1));

    // browsers: the wash of accent over the window frame, in 255ths (at the top, and far from it)
    public double TintEdge => Value("TINT_EDGE").GetValue<double>();
    public double TintFar => Value("TINT_FAR").GetValue<double>();
    public Rgb FrameLineInactive => Colour("EDGE_INACTIVE_LINE");
    public JsonNode ButtonTint => Value("EDGE_BUTTON_TINT").DeepClone();

    // Steam
    public Rgb SteamBell => Colour("STEAM_BELL");
    public Rgb SteamSelection => Colour("STEAM_SELECTION");
    public string SteamExtraCss => Words("STEAM_EXTRA_CSS");
    public JsonNode Tags => Value("TAGS").DeepClone();

    /// <summary>How Steam's blue-grey surfaces are tinted: what red, green and blue are multiplied by.</summary>
    public double[] SteamSurfaceTint => _values["STEAM_SURFACE_TINT"] is JsonArray tint ? [.. tint.Select(v => v!.GetValue<double>())] : [0.86, 0.96, 1.10];

    // the backdrop: files in the build folder's backdrop folder
    public string BackdropVideo => $"{Name} Backdrop.mp4";

    /// <summary>The frame the app themes use for backgrounds and splash pictures.</summary>
    public string BackdropStill => _values["BACKDROP_STILL"]?.GetValue<string>() ?? "still_0225.png";

    /// <summary>The frame for the lock screen, when the theme names another.</summary>
    public string LockScreenStill => _values["LOCKSCREEN_STILL"]?.GetValue<string>() ?? BackdropStill;

    /// <summary>The theme's Windows Terminal colours, in the order its definition gives them.</summary>
    public IEnumerable<(string Name, Rgb Colour)> Terminal =>
        from entry in Value("WT_SCHEME").AsObject()
        where entry.Value is JsonValue v && v.TryGetValue(out string? text) && text.StartsWith('#')
        select (entry.Key, Rgb.Parse(entry.Value.GetValue<string>()));

    /// <summary>One Windows Terminal colour as its definition has it; <paramref name="otherwise"/> when the theme leaves it out.</summary>
    public string TerminalText(string name, Rgb? otherwise = null) =>
        Value("WT_SCHEME")[name]?.GetValue<string>() ?? otherwise?.Hex() ?? throw new InvalidDataException($"the theme's WT_SCHEME has no {name}");
}
