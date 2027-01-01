using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Library;

/// <summary>
/// The info step: what others need to know about a theme, in its build folder.
///   theme.json     for the setup scripts and the app
///   palette.json   every name and colour, for the parts of the engine that are Python (sounds and rendered backdrops)
/// </summary>
public sealed class ThemeFacts(Palette p) : IStep
{
    private const string PublicDocuments = @"C:\Users\Public\Documents";

    public void Build(string build, Action<string> say)
    {
        Directory.CreateDirectory(build);
        Output.Json(Path.Combine(build, "theme.json"), Facts(build, say));
        Output.Json(Path.Combine(build, "palette.json"), p.File(), 1);
        say($"wrote {Path.Combine(build, "theme.json")}");
        say($"wrote {Path.Combine(build, "palette.json")}");
    }

    private static JsonArray Parts(Rgb c) => [c.R, c.G, c.B];

    private JsonObject Facts(string build, Action<string> say)
    {
        // Start11's Start menu: the skin's selection colour, an edge in the main accent, chamfered corners, half solid over the
        // wallpaper. A theme can set any of these otherwise.
        var start = new JsonObject { ["highlight"] = Parts(p.SkinSelection), ["edge"] = Parts(p.Green), ["shape"] = "chamfered", ["solid"] = 50, ["wallpaper"] = true };
        if (p.Find("START11") is JsonObject own)
            foreach (var (name, value) in own) start[name] = value?.DeepClone();
        return new()
        {
            ["slug"] = p.Slug, ["name"] = p.Name, ["author"] = p.Author, ["build"] = build,
            // One icon folder for every theme: shortcuts, desktop.ini files and the registry point into it, so that another theme
            // only changes the files inside.
            ["iconsInstall"] = PublicDocuments + @"\Theme Icons", ["soundsInstall"] = $@"{PublicDocuments}\{p.Name} Sounds",
            ["backdropFile"] = p.BackdropVideo,
            ["accentShades"] = p.Find("ACCENT_SHADES")?.DeepClone(), ["accentPaletteTail"] = p.Find("ACCENT_PALETTE_TAIL")?.DeepClone(),
            ["fences"] = p.Find("FENCES_NOTES")?.DeepClone() ?? "", ["fencesStyle"] = FencesStyle(say), ["skinFile"] = p.Name + ".uis", ["start11"] = start,
            ["credits"] = new JsonObject
            {
                ["note"] = p.Find("CREDITS_NOTE")?.DeepClone() ?? "", ["licenceUrl"] = p.Find("CREDITS_LICENCE_URL")?.DeepClone() ?? "",
                ["items"] = p.Find("CREDITS")?.DeepClone() ?? new JsonArray(),
            },
            ["ui"] = new JsonObject
            {
                ["bg"] = Parts(p.Bg0), ["panel"] = Parts(p.Bg1), ["raised"] = Parts(p.Bg3), ["line"] = Parts(p.Line), ["accent"] = Parts(p.Green),
                ["accentHi"] = Parts(p.GreenHi), ["text"] = Parts(p.Text), ["dim"] = Parts(p.Text2), ["warn"] = Parts(p.Warn), ["alert"] = Parts(p.RedHi),
            },
        };
    }

    /// <summary>
    /// The rule for every theme (16 Dec 2026): fences follow the taskbar's gradient. Those in the left third of the screen have its
    /// left colour, those in the right third its right colour, those between the colour halfway. A fence's background is a dark
    /// tint of its colour, and a title too dark to read on it (under 4:1) is lifted towards white just enough. FENCES in the
    /// definition gives only the style: outline, darken_titlebars, corner_radius.
    /// </summary>
    private JsonObject? FencesStyle(Action<string> say)
    {
        if (p.Find("FENCES") is not JsonObject { Count: > 0 } own) return null;
        var style = own.DeepClone().AsObject();
        foreach (string name in new[] { "background", "title", "middle", "right" }) style.Remove(name);
        foreach (var (place, colour) in new[] { ("left", p.Green), ("middle", Rgb.Mix(p.Green, p.GradEnd, 0.5)), ("right", p.GradEnd) })
        {
            Rgb background = Rgb.Mix(p.Bg0, colour, 0.16), title = Rgb.Lift(colour, background, 4);
            if (title != colour) say(FormattableString.Invariant($"Fences {place}: {colour.Hex()} lifted to {title.Hex()} to read on its background ({Rgb.Contrast(title, background):f1}:1)"));
            if (place == "left") (style["background"], style["title"]) = (Parts(background), Parts(title));
            else style[place] = new JsonObject { ["background"] = Parts(background), ["title"] = Parts(title) };
        }
        return style;
    }
}
