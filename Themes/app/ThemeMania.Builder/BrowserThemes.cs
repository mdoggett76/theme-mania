using System.Text.Json.Nodes;
using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Pictures the Edge and Chrome themes share. The frame is the dark title bar surface with the same faint wash of the
/// signature gradient and gradient top line as the window skin; the New Tab page shows a still from the backdrop.
/// The icon is the theme's Start emblem, which engine\browser_icon.py draws first (emblems are still Python).
/// </summary>
internal static class BrowserPictures
{
    private const int Width = 3840, Height = 160;

    private static Picture Frame(Palette p, bool active)
    {
        var picture = new Picture(Width, Height);
        Rgb surface = active ? p.TitleBg : p.TitleBgInactive;
        for (int x = 0; x < Width; x++)
        {
            Rgb hue = Mix(p.Green, p.GradEnd, x / (Width - 1.0));
            for (int y = 0; y < Height; y++)
            {
                double near = 1 - y / (double)Height;                   // strongest at the top
                picture[x, y] = active ? Mix(surface, hue, (p.TintFar + (p.TintEdge - p.TintFar) * near) / 255) : surface;
            }
            picture[x, 0] = active ? hue : Mix(surface, p.FrameLineInactive, 0.6);
            if (active) picture[x, 1] = Mix(hue, surface, 0.35);
        }
        return picture;
    }

    /// <summary>Writes the pictures into the theme's images folder. Gives the manifest's list of them.</summary>
    public static JsonObject Write(Palette p, string build, string theme)
    {
        string images = Directory.CreateDirectory(Path.Combine(theme, "images")).FullName, still = Output.Backdrop(build, p.BackdropStill);
        Frame(p, active: true).SavePng(Path.Combine(images, "frame.png"));
        Frame(p, active: false).SavePng(Path.Combine(images, "frame_inactive.png"));
        File.Copy(Path.Combine(build, "browser_icon.png"), Path.Combine(images, "icon.png"), overwrite: true);
        var list = new JsonObject { ["theme_frame"] = "images/frame.png", ["theme_frame_inactive"] = "images/frame_inactive.png" };
        if (File.Exists(still))
        {
            Picture.Load(still).Resize(1920, 1080).SaveJpeg(Path.Combine(images, "ntp_background.jpg"), 90);
            list["theme_ntp_background"] = "images/ntp_background.jpg";
        }
        return list;
    }

    public static JsonObject Manifest(Palette p, string description, JsonObject images, IEnumerable<KeyValuePair<string, Rgb>> colours) => new()
    {
        ["manifest_version"] = 3, ["name"] = p.Name, ["version"] = "1.0", ["description"] = description,
        ["icons"] = new JsonObject { ["128"] = "images/icon.png" },
        ["theme"] = new JsonObject
        {
            ["images"] = images,
            ["colors"] = new JsonObject(colours.Select(c => KeyValuePair.Create(c.Key, (JsonNode?)new JsonArray(c.Value.R, c.Value.G, c.Value.B)))),
            ["tints"] = new JsonObject { ["buttons"] = p.ButtonTint },
            ["properties"] = new JsonObject { ["ntp_background_alignment"] = "center", ["ntp_background_repeat"] = "no-repeat" },
        },
    };
}

/// <summary>
/// Browser theme for Microsoft Edge (Chromium's theme format), in build\&lt;theme&gt;\edge_theme\ . Setup-Theme.ps1 has Edge
/// load that folder itself.
/// </summary>
public sealed class EdgeTheme(Palette p) : IStep
{
    public void Build(string build, Action<string> say)
    {
        string folder = Path.Combine(build, "edge_theme"), still = Output.Backdrop(build, p.BackdropStill);
        if (!File.Exists(still)) throw new FileNotFoundException($"the backdrop still is missing ({still}): run the backdrop step first");
        var images = BrowserPictures.Write(p, build, folder);
        Output.Json(Path.Combine(folder, "manifest.json"), BrowserPictures.Manifest(p, p.Description, images, new OrderedDictionary<string, Rgb>
        {
            ["frame"] = p.TitleBg, ["frame_inactive"] = p.TitleBgInactive, ["frame_incognito"] = p.Bg0, ["frame_incognito_inactive"] = p.Bg0,
            ["toolbar"] = p.Bg1,
            ["tab_text"] = p.TitleText, ["tab_background_text"] = p.TitleTextInactive, ["tab_background_text_inactive"] = p.Text2,
            ["bookmark_text"] = p.UiText, ["toolbar_text"] = p.UiText, ["toolbar_button_icon"] = p.GreenHi,
            ["omnibox_background"] = p.Bg0, ["omnibox_text"] = p.UiText, ["button_background"] = p.Bg3,
            ["ntp_background"] = p.Bg0, ["ntp_text"] = p.UiText, ["ntp_link"] = p.GreenHi, ["ntp_header"] = p.Green,
        }));
        say($"Edge theme at {folder}");
    }
}

/// <summary>
/// Browser theme for Google Chrome, in build\&lt;theme&gt;\chrome_theme\ .
///
/// Chrome no longer takes an unpacked theme from the command line (--load-extension is ignored by Google Chrome 137 and
/// later), so it is loaded by hand once: chrome://extensions &gt; Developer mode &gt; Load unpacked &gt; this folder.
/// Only colour keys Chrome really reads are written (chrome/browser/themes/browser_theme_pack.cc, kOverwritableColorTable).
/// Without a backdrop still, the New Tab page is a plain dark colour.
/// </summary>
public sealed class ChromeTheme(Palette p) : IStep
{
    private static readonly (string Name, string Text, string Background)[] Pairs =
    [
        ("tab text on the toolbar", "tab_text", "toolbar"), ("toolbar text", "toolbar_text", "toolbar"),
        ("address bar text", "omnibox_text", "omnibox_background"), ("other tabs' text on the frame", "tab_background_text", "frame"),
        ("New Tab text", "ntp_text", "ntp_background"),
    ];

    public void Build(string build, Action<string> say)
    {
        string folder = Output.Emptied(build, "chrome_theme");
        var images = BrowserPictures.Write(p, build, folder);
        if (!images.ContainsKey("theme_ntp_background"))
            say("WARNING: no backdrop still yet - the New Tab page is a plain colour until the backdrop is built");
        var colours = new OrderedDictionary<string, Rgb>
        {
            ["frame"] = p.TitleBg, ["frame_inactive"] = p.TitleBgInactive, ["frame_incognito"] = p.Bg0, ["frame_incognito_inactive"] = p.Bg0,
            ["background_tab"] = p.TitleBg, ["background_tab_inactive"] = p.TitleBgInactive,
            ["background_tab_incognito"] = p.Bg0, ["background_tab_incognito_inactive"] = p.Bg0,
            ["toolbar"] = p.Bg1, ["tab_text"] = p.TitleText,
            ["tab_background_text"] = Lift(p.TitleTextInactive, p.TitleBg), ["tab_background_text_inactive"] = Lift(p.Text2, p.TitleBgInactive),
            ["tab_background_text_incognito"] = Lift(p.TitleTextInactive, p.Bg0), ["tab_background_text_incognito_inactive"] = Lift(p.Text2, p.Bg0),
            ["bookmark_text"] = p.UiText, ["toolbar_text"] = p.UiText, ["toolbar_button_icon"] = Lift(p.GreenHi, p.Bg1),
            ["omnibox_background"] = p.Bg0, ["omnibox_text"] = p.UiText, ["button_background"] = p.Bg3,
            ["ntp_background"] = p.Bg0, ["ntp_text"] = p.UiText, ["ntp_link"] = new AppColours(p).Link, ["ntp_header"] = p.Green,
        };
        Output.Json(Path.Combine(folder, "manifest.json"), BrowserPictures.Manifest(p, p.AppDescription, images, colours));
        foreach (var (name, text, background) in Pairs)
            if (Contrast(colours[text], colours[background]) is < 4.5 and var contrast)
                say(FormattableString.Invariant($"WARNING: Chrome {name} is only {contrast:F1}:1"));
        say($"Chrome theme at {folder}");
    }
}
