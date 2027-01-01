using System.Text;
using System.Text.RegularExpressions;
using ThemeMania.Builder.Art;
using ThemeMania.Builder.Drawing;
using static ThemeMania.Builder.Skin.SkinPictures;

namespace ThemeMania.Builder.Skin;

/// <summary>
/// The theme's WindowBlinds skin: skin\ in the build folder, and &lt;Name&gt;.wba, the package WindowBlinds installs it from
/// (it takes no notice of a skin whose folder is copied in by hand).
///
/// It starts as a copy of the SkinStudio template in shared\template_backup. Pictures the theme has artwork for (the artwork
/// step makes it) are replaced, and single settings are changed; everything else stays as the template has it.
/// </summary>
public sealed partial class WindowSkin(Palette p) : IStep
{
    private const string TemplateName = "Reactor";                            // the name SkinStudio gave the template's files
    private const string SevenSettings = "Diamond (Windows 7).xp";
    private static readonly string[] SettingsFiles = [".uis", ".uis~", ".ssd", ".sss", ".xp", ".xps", ".xp~", ".xps~", ".animations", ".toolbaricons", ".toolbaricons~"];
    private static readonly string[] FontFiles = [".ttf", ".otf", ".ttc", ".fon"];

    private string _template = "", _skin = "", _art = "", _build = "";

    public void Build(string build, Action<string> say)
    {
        (_build, _template, _skin, _art) = (build, Path.Combine(Output.Library(build), "shared", "template_backup"), Path.Combine(build, "skin"), Path.Combine(build, "artwork", "100"));
        if (!Directory.Exists(_template)) throw new DirectoryNotFoundException($"{_template} is missing: every skin is built on that SkinStudio template");
        Output.Emptied(build, "skin");
        CopyTemplate(say);
        DropFonts(say);
        var skin = new SkinFile(Path.Combine(_skin, $"{p.Name}.uis"));
        var seven = new SkinFile(Path.Combine(_skin, SevenSettings));
        Frame(skin);
        CaptionButtons(skin);
        Controls(skin);
        Menus(skin);
        Taskbar(seven);
        Colours(skin);
        Scrollbars(skin);
        ProgressBars(skin);
        ToolTips(skin);
        ButtonText(skin);
        About(skin);
        PleaseWait();
        say($"leftover template images recoloured: {Leftovers.Recolour(p, _skin, _template)}");
        // The strip with column headings is pale. Explorer writes on it in black whatever this says; other programs follow it.
        foreach (string section in new[] { "HeaderBar", "HeaderBar.Glass" })
            skin.Set(section, ("TextColour", 14), ("TextColourOver", 14), ("NormalColour", 14), ("MouseOverColour", 14), ("PressedColour", 14));
        foreach (var (name, width, height) in new[] { ($"{p.Name}.uis.preview10", 240, 145), ("SKSPreview.png", 250, 165) })
            Thumbnail(width, height).SavePng(Path.Combine(_skin, name));
        skin.Save();
        seven.Save();
        say($"staged at {_skin}: {skin.Changes} .uis edits, {seven.Changes} .xp edits");
        string package = Path.Combine(build, $"{p.Name}.wba");
        Output.Zip(package, Output.Files(_skin));
        say($"package {package} ({new FileInfo(package).Length / 1024} KB)");
        say(FormattableString.Invariant($"selection text {Rgb.Contrast(p.Text, p.SkinSelection):f2}:1, disabled text on dialog {Rgb.Contrast(p.SkinDisabledText, p.Bg2):f2}:1"));
    }

    private Layer Art(string group, string name) => Layer.Load(Path.Combine(_art, group, name + ".png"));
    private void Keep(Layer picture, params string[] names) => Array.ForEach(names, name => Save(Path.Combine(_skin, name), picture));
    private string Named(string file) => $"{p.Name}\\{file}";
    private static Layer Plain(int width, int height, Rgb colour) => new(width, height, colour.With(255));
    private Canvas New(double width, double height) => new(width, height, 1, p.GradientSharp);

    private static Layer Edged(int width, int height, Rgb fill, Rgb edge)
    {
        var picture = Plain(width, height, fill);
        picture.Pen().Rectangle(0, 0, width - 1, height - 1, null, edge.With(255));
        return picture;
    }

    // ---------------------------------------------------------------- the template
    /// <summary>The template's files carry its own name, in their names and in the paths of pictures: they get the theme's.</summary>
    private void CopyTemplate(Action<string> say)
    {
        int count = 0;
        foreach (string from in Directory.GetFiles(_template, "*", SearchOption.AllDirectories))
        {
            string name = Path.GetRelativePath(_template, from);
            bool top = name == Path.GetFileName(from);
            string to = Path.Combine(_skin, top && name.StartsWith(TemplateName, StringComparison.Ordinal) ? p.Name + name[TemplateName.Length..] : name);
            Directory.CreateDirectory(Path.GetDirectoryName(to)!);
            byte[] bytes = File.ReadAllBytes(from);
            if (top && p.Name != TemplateName && SettingsFiles.Contains(Path.GetExtension(name).ToLowerInvariant()))
            {
                string text = Encoding.Latin1.GetString(bytes);
                string renamed = text.Replace(TemplateName + "\\", p.Name + "\\").Replace("SkinName=" + TemplateName, "SkinName=" + p.Name).Replace("Skin=" + TemplateName, "Skin=" + p.Name);
                if (renamed != text) count++;
                bytes = Encoding.Latin1.GetBytes(renamed);
            }
            File.WriteAllBytes(to, bytes);
        }
        if (p.Name != TemplateName) say($"template renamed {TemplateName} -> {p.Name} ({count} files re-pointed)");
    }

    [GeneratedRegex(@"^Font[0-9]+=[^\r\n]*\.(?:ttf|otf|ttc|fon)[ \t]*\r?\n", RegexOptions.IgnoreCase | RegexOptions.Multiline)]
    private static partial Regex FontRequest();

    /// <summary>
    /// The template carries copies of Microsoft's Segoe UI fonts and asks WindowBlinds to install them. They are not ours to give
    /// out, and every Windows PC has them, so a built skin has neither the files nor the request. It still names Segoe UI.
    /// </summary>
    private void DropFonts(Action<string> say)
    {
        string[] fonts = [.. Directory.GetFiles(_skin).Where(f => FontFiles.Contains(Path.GetExtension(f).ToLowerInvariant()))];
        Array.ForEach(fonts, File.Delete);
        string settings = Path.Combine(_skin, $"{p.Name}.uis");
        File.WriteAllBytes(settings, Encoding.Latin1.GetBytes(FontRequest().Replace(Encoding.Latin1.GetString(File.ReadAllBytes(settings)), "")));
        say($"font files left out: {fonts.Length}");
    }

    // ---------------------------------------------------------------- frame and title bar
    /// <summary>A see-through colour over a solid one.</summary>
    private static Rgb Over(Rgb ground, Rgb colour, int alpha) => Rgb.Mix(ground, colour, alpha / 255.0);

    private (Rgb Left, Rgb Right) EdgeColours(bool active)
    {
        int alpha = active ? Artwork.ActiveEdge : Artwork.InactiveEdge;
        return (Over(p.Bg1, p.Green, alpha), Over(p.Bg1, p.GradEnd, alpha));
    }

    /// <summary>The picture with the frame's own coloured lines down its sides, so that they run on around the window.</summary>
    private Layer WithSides(Layer picture, bool active)
    {
        var (left, right) = EdgeColours(active);
        for (int y = 0; y < picture.Height; y++) (picture[0, y], picture[picture.Width - 1, y]) = (left.With(255), right.With(255));
        return picture;
    }

    private void Frame(SkinFile skin)
    {
        Keep(Below(WithSides(Art("frame", "titlebar_active"), true), WithSides(Art("frame", "titlebar_inactive"), false)), "frame_top.tga", "frame_top_glass.tga");
        Keep(Below(Art("frame", "titlebar_active"), Art("frame", "titlebar_inactive")), "frame_top_max.tga", "frame_top_max_glass.tga");    // no side borders
        Keep(Beside(Art("frame", "left_active"), Art("frame", "left_inactive")), "frame_left.tga", "frame_left_glass.tga");
        Keep(Beside(Art("frame", "right_active"), Art("frame", "right_inactive")), "frame_right.tga", "frame_right_glass.tga");
        Keep(Below(WithSides(Art("frame", "bottom_active"), true), WithSides(Art("frame", "bottom_inactive"), false)), "frame_bottom.tga", "frame_bottom_glass.tga");

        (string, object)[] text = [("ContentLeft", -2), ("ContentRight", 145), ("ContentTop", 0), ("ContentBottom", 0), ("NormalFont", 1), ("PressedFont", 5),
                                   ("NormalColour", 0), ("PressedColour", 9), ("TextAlpha", 255), ("TextAlphaInactive", 255)];
        (string, string)[] kinds = [("", ""), ("Glass", "_glass")];
        foreach (var (glass, file) in kinds)
            skin.Set($"WindowFrame.TopPerPixel{glass}", [("Image", Named($"frame_top{file}.tga")), ("LeftWidth", 4), ("RightWidth", 4), ("TopHeight", 0), ("BottomHeight", 0), ("Tile", 0), .. text]);
        foreach (var (glass, file) in kinds)
            skin.Set($"WindowFrame.TopPerPixelMaximized{glass}", [("Image", Named($"frame_top_max{file}.tga")), ("LeftWidth", 4), ("RightWidth", 4), ("TopHeight", 0), ("BottomHeight", 0),
                                                                 ("NormalFont", 9), .. text.Where(t => t.Item1 != "NormalFont")]);
        foreach (var (glass, file) in kinds)
        {
            foreach (string side in new[] { "Left", "Right" })
                skin.Set($"WindowFrame.{side}PerPixel{glass}", ("Image", Named($"frame_{side.ToLowerInvariant()}{file}.tga")), ("TopHeight", 0), ("BottomHeight", 0), ("LeftWidth", 0), ("RightWidth", 0), ("Tile", 0));
            skin.Set($"WindowFrame.BottomPerPixel{glass}", ("Image", Named($"frame_bottom{file}.tga")), ("LeftWidth", 4), ("RightWidth", 4), ("TopHeight", 0), ("BottomHeight", 0), ("Tile", 0));
        }
        skin.Set("Metrics", "CaptionHeight", 28);
    }

    private void CaptionButtons(SkinFile skin)
    {
        foreach (var (kind, files) in new[] { ("close", new[] { "but_close_pp.tga", "but_close_single_pp.tga" }), ("max", ["but_max_pp.tga"]), ("min", ["but_min_pp.tga"]), ("restore", ["but_rest_pp.tga"]) })
            Keep(Beside([.. from active in new[] { "active", "inactive" } from state in new[] { "normal", "hover", "pressed", "disabled" } select Art("caption", $"{kind}_{active}_{state}")]), files);
        // from the frame's right edge to each button's left edge
        foreach (var (name, x) in new[] { ("Close", 47), ("CloseSingle", 47), ("Max", 93), ("Restore", 93), ("Min", 139) })
            skin.Set($"WindowFrame.{name}ButtonPerPixel", ("LeftCoord", x), ("TopCoord", 0), ("LeftCoordMaximized", x), ("TopCoordMaximized", 0));
        // our buttons have their own glow: the template's are made clear
        foreach (string file in new[] { "but_glow_close.tga", "but_glow_close_single.tga", "but_glow_min.tga", "but_glow_max_rest.tga" })
            if (File.Exists(Path.Combine(_template, file))) Keep(Load(Path.Combine(_template, file)) is var t ? new Layer(t.Width, t.Height) : null!, file);
    }

    // ---------------------------------------------------------------- what is inside windows
    private void Controls(SkinFile skin)
    {
        Keep(Beside([.. new[] { "normal", "pressed", "disabled", "default", "hover" }.Select(s => Art("controls", $"button_{s}"))]), "buttons.tga");
        skin.Set("Buttons", ("LeftWidth", 6), ("RightWidth", 6), ("TopHeight", 6), ("BottomHeight", 6), ("Tile", 0));

        // check boxes and radio buttons are 13 pixels in the template: drawn at that size, not made smaller
        var marks = new Dictionary<string, Layer>();
        new Artwork(p).CheckAndRadio(13 / 16.0, (_, name, picture) => marks[name] = picture);
        Layer Marks(string kind, params string[] values) =>
            Beside([.. from value in values from state in new[] { "normal", "hover", "pressed", "disabled" } select marks[$"{kind}_{value}_{state}"]]);
        Keep(Marks("check", "off", "on", "mixed"), "checkbox.tga");
        Keep(Marks("radio", "off", "on"), "radiobox.tga");

        Layer Tab(Rgb fill, Rgb edge, bool chosen = false)
        {
            var c = New(66, 24);
            c.RoundRect(0, 0, 66, 28, 4, fill.With(255), edge.With(255));
            if (chosen) c.RoundRect(8, 0, 58, 2.5, 1.2, p.Green.With(255));
            return c.Done();
        }
        Layer idle = Tab(p.Bg1, p.LineDim), selected = Tab(p.Bg2, p.Line, chosen: true);
        Keep(Beside(idle, selected, idle, selected, Tab(p.Bg3, p.Line)), "tabs.tga");                 // normal, pressed, disabled, focus, hover
        skin.Set("Tabs", ("LeftWidth", 6), ("RightWidth", 6), ("TopHeight", 6), ("BottomHeight", 2), ("Tile", 0));
        Keep(Edged(60, 73, p.Bg2, p.Line), "tab_pane.bmp");
        Keep(Plain(10, 10, p.Bg2), "tab_page.bmp");
    }

    private void Menus(SkinFile skin)
    {
        Keep(Edged(167, 111, p.Bg1, p.Line), "menu_back.bmp");
        Keep(Beside(new Layer(64, 28), Art("menu", "menu_item_hover")), "menu_item.tga", "menu_item_2.tga");
        foreach (string section in new[] { "MenuItem", "MenuItem.MSMenus" }) skin.Set(section, ("LeftWidth", 10), ("RightWidth", 6), ("TopHeight", 6), ("BottomHeight", 6), ("Tile", 0));
        foreach (string section in new[] { "MenuBackground", "MenuBackground.MSMenus" }) skin.Set(section, ("LeftWidth", 4), ("RightWidth", 4), ("TopHeight", 4), ("BottomHeight", 4));
        foreach (string file in new[] { "menu_bar.bmp", "menu_bar_2.bmp" })                           // the menu bar of older programs
            Keep(Load(Path.Combine(_template, file)) is var t ? Plain(t.Width, t.Height, p.Bg1) : null!, file);
        Keep(Beside(new Layer(48, 24), Art("menu", "menubar_item_hover"), Art("menu", "menubar_item_pressed")), "menu_bar_button.tga");
        skin.Set("MenuBar", ("Image", Named("menu_bar_button.tga")), ("LeftWidth", 6), ("RightWidth", 6), ("TopHeight", 6), ("BottomHeight", 6), ("Tile", 0), ("FrameCount", 3));
    }

    private void Taskbar(SkinFile seven)
    {
        Keep(Art("taskbar", "taskbar_bottom"), "taskbar_win7.tga");
        seven.Set("Taskbar.Horz", ("LeftWidth", 0), ("RightWidth", 0), ("TopHeight", 2), ("BottomHeight", 0), ("Tile", 0), ("FrameCount", 1));
        Keep(Art("taskbar", "taskbar_left"), "taskbar_vert_win7.tga");
        seven.Set("Taskbar.Vert", ("LeftWidth", 0), ("RightWidth", 2), ("TopHeight", 0), ("BottomHeight", 0), ("Tile", 0));

        Layer Start(string state) => Art("start", $"startbutton_{state}");
        Keep(Beside(Start("normal"), Start("pressed"), Start("normal"), Start("normal"), Start("hover")), "start_but_win7.tga");      // normal, pressed, disabled, focus, hover
        Layer Task(string state) => Art("taskbar", $"taskbutton_wide_{state}");
        Keep(Beside(Task("normal"), Task("pressed"), Task("normal"), Task("active"), Task("hover"), Task("active_hover")), "taskbar_but_win7.tga");      // the same, and focus pressed
        foreach (string section in new[] { "Taskbar.ButtonHorz", "Taskbar.PinnedApp", "Taskbar.FlashingButton" })
            seven.Set(section, ("LeftWidth", 8), ("RightWidth", 8), ("TopHeight", 6), ("BottomHeight", 6));
        var hover = Task("hover");
        Keep(Beside(new Layer(hover.Width, hover.Height), hover), "taskbar_but_pinned_win7.tga");
        Keep(Task("flash"), "taskbar_but_flashing_win7.tga");
    }

    private static string Commas(Rgb c) => $"{c.R}, {c.G}, {c.B}";
    private static string Spaces(Rgb c) => $"{c.R} {c.G} {c.B}";

    private void Colours(SkinFile skin)
    {
        // the skin's numbered colours: 0 the title in use and headings of groups, 7 and 9 other titles, 2 and 3 the taskbar, menu bar
        // and tabs, 5 hover and focus, 4 and 8 disabled, 14 dark
        Rgb words = p.UiText, title = p.TitleText, other = p.TitleTextInactive, off = p.SkinDisabledText;
        Rgb[] numbered = [title, words, words, words, off, title, words, other, off, other, words, words, words, words, p.Bg1, words];
        for (int i = 0; i < numbered.Length; i++) skin.Set($"Colour{i}", ("R", numbered[i].R), ("G", numbered[i].G), ("B", numbered[i].B));
        skin.Set("Colour16", "Colour", Spaces(words));
        foreach (int font in new[] { 1, 5, 9 })                                                     // a little larger and heavier, on a dark halo
            skin.Set($"Font{font}", ("FontName", "Segoe UI"), ("FontHeight", -12), ("FontWeight", 600), ("ShadowR", 0), ("ShadowG", 0), ("ShadowB", 0));
        skin.Set("Font5", "FontWeight", 400);                                                       // titles of windows not in use
        foreach (var (name, colour) in new[]
        {
            ("Scrollbar", p.Bg1), ("ActiveTitle", p.TitleBg), ("InactiveTitle", p.TitleBgInactive), ("Menu", p.Bg1),
            ("Window", p.Bg1), ("MenuText", p.UiText), ("WindowText", p.Text), ("TitleText", p.TitleText),
            ("ActiveBorder", p.Bg1), ("InactiveBorder", p.Bg1), ("AppWorkSpace", p.Bg0),
            ("Hilight", p.SkinSelection), ("HilightText", p.Text), ("ButtonFace", p.Bg2), ("ButtonShadow", p.Line),
            ("GrayText", off), ("ButtonText", p.UiText), ("InactiveTitleText", p.TitleTextInactive),
            ("ButtonHilight", p.Bg4), ("ButtonDkShadow", p.Bg0), ("ButtonLight", p.Bg3),
            ("InfoText", p.UiText), ("InfoWindow", p.Bg3), ("ButtonAlternateFace", p.Bg3),
            ("HotTrackingColor", p.Green), ("GradientActiveTitle", p.TitleBg), ("GradientInactiveTitle", p.TitleBgInactive),
            ("MenuHilight", p.Bg3), ("Background", p.Bg0), ("WindowFrame", p.Line),
        }) skin.Set("Colours", name, Commas(colour));
        // The last three are Explorer's file list: without them WindowBlinds writes its headings and group titles in black.
        foreach (var (name, colour) in new[] { ("MenuBar", p.Bg1), ("AccentColour", p.Accent), ("ExplorerBackground", p.Bg1), ("ExplorerFolderBarBackground", p.Bg1), ("ExplorerBackgroundText", p.Text) })
            skin.Set("Colours", name, Spaces(colour));
    }

    private void Scrollbars(SkinFile skin)
    {
        const int S = 16;
        var ground = p.Bg1.With(255);
        Canvas OnGround(double width, double height)
        {
            var c = New(width, height);
            c.Picture = new(c.Picture.Width, c.Picture.Height, ground);
            return c;
        }
        // 23 looks: left, right, up, down, each normal, pressed, disabled and hover; 6 for the grip on the thumb; 1 spare
        var (buttons, signs) = (new List<Layer>(), new List<Layer>());
        const double M = S / 2.0, K = 3.2;
        foreach (var points in new (double, double)[][] { [(M + 1.6, M - K), (M - 1.8, M), (M + 1.6, M + K)], [(M - 1.6, M - K), (M + 1.8, M), (M - 1.6, M + K)],
                                                          [(M - K, M + 1.6), (M, M - 1.8), (M + K, M + 1.6)], [(M - K, M - 1.6), (M, M + 1.8), (M + K, M - 1.6)] })
            foreach (var (fill, sign) in new (Rgb?, Rgb)[] { (null, p.Text2), (p.Bg4, p.GreenHi), (null, p.TextDisabled), (p.Bg3, p.Green) })
            {
                var c = OnGround(S, S);
                if (fill is { } f) c.RoundRect(1, 1, S - 1, S - 1, 3, f.With(255));
                buttons.Add(c.Done());
                c = New(S, S);
                c.Polygon(points, sign.With(255));
                signs.Add(c.Done());
            }
        IEnumerable<Layer> Six(Rgba colour) => Enumerable.Repeat(new Layer(S, S, colour), 6);
        var track = new Layer(S, S, ground);
        Keep(Beside([.. buttons, .. Six(Magenta), track]), "arrows.bmp");
        Keep(Beside([.. buttons, .. Six(Rgba.Clear), track]), "arrows_glass.tga");
        Keep(Beside([.. signs, .. Six(Rgba.Clear), new Layer(S, S)]), "arrows_glyph.tga", "arrows_glyph_glass.tga");
        foreach (string way in new[] { "v", "h" }) Keep(Plain(64, 16, p.Bg1), $"scrollbar_back_{way}.bmp", $"scrollbar_back_{way}_glass.tga");

        // the thumb: 8 pixels thick, in the middle of the bar. Idle it can be seen, without calling for attention.
        Rgb[] colours = [p.ScrollThumb, p.Green, Over(p.Bg1, p.Green, 200), p.LineDim];            // normal, pressed, hover, disabled
        Layer Thumb(bool upright, int length, Rgb colour)
        {
            var c = upright ? OnGround(S, length) : OnGround(length, S);
            if (upright) c.RoundRect(4, 1, 12, length - 1, 4, colour.With(255));
            else c.RoundRect(1, 4, length - 1, 12, 4, colour.With(255));
            return c.Done();
        }
        foreach (var (way, upright) in new[] { ("v", true), ("h", false) })
        {
            Keep(Beside([.. colours[..3].Select(c => Thumb(upright, 16, c))]), $"scrollbar_{way}.bmp");
            Keep(Beside([.. colours.Select(c => Thumb(upright, 54, c))]), $"scrollbar_{way}_glass.tga");
        }
        foreach (string section in new[] { "VERTSCROLLTHUMB", "SMALLVSCROLLTHUMB", "VertScrollThumb.Glass", "SmallVScrollThumb.Glass" })
            skin.Set(section, ("LeftWidth", 15), ("RightWidth", 0), ("TopHeight", 5), ("BottomHeight", 5), ("ShowDot", 0), ("Tile", 0));
        foreach (string section in new[] { "HORZSCROLLTHUMB", "SmallHScrollThumb", "HorzScrollThumb.Glass", "SmallHScrollThumb.Glass" })
            skin.Set(section, ("LeftWidth", 5), ("RightWidth", 5), ("TopHeight", 15), ("BottomHeight", 0), ("ShowDot", 0), ("Tile", 0));
        foreach (string section in new[] { "SCROLLBAR", "Scrollbar.Glass" }) skin.Set(section, ("LeftWidth", 3), ("RightWidth", 3), ("TopHeight", 3), ("BottomHeight", 3));
    }

    /// <summary>A see-through picture made solid: on a dialog's own colour, with magenta where there was nothing.</summary>
    private Layer OnDialog(Layer picture)
    {
        var solid = Plain(picture.Width, picture.Height, p.Bg2).Lay(picture);
        return Layer.Make(picture.Width, picture.Height, (x, y) => picture[x, y].A < 40 ? Magenta : solid[x, y]);
    }

    private void ProgressBars(SkinFile skin)
    {
        const int W = 108, H = 16;
        var c = New(W, H);
        c.RoundRect(0, 2, W, H - 2, 6, p.Bg3.With(255), p.Line.With(255));
        var track = c.Done();
        Layer Fill(Rgb low, Rgb high)
        {
            var (bar, shape) = (New(W, H), New(W, H));
            shape.RoundRect(1, 3, W - 1, H - 3, 5, Rgba.White);
            bar.Blend(1, 3, W - 1, H - 3, high.With(255), low.With(255), Way.Down);
            bar.Picture = bar.Picture.WithAlpha(shape.Picture.Alpha);
            return bar.Done();
        }
        var usual = Fill(p.GreenLo, p.Green);
        Keep(OnDialog(track), "progress_back_h.bmp");
        foreach (var (name, fill) in new[] { ("", usual), ("_r", Fill(p.RedLo, p.Red)), ("_y", Fill(p.WarnLo, p.Warn)), ("_b", Fill(p.GreenLo, p.GreenHi)) })
            Keep(OnDialog(fill), $"progress_shunk_h{name}.bmp");
        Keep(OnDialog(Beside(track, usual)), "progress_bar.bmp");
        Keep(OnDialog(Turned(track)), "progress_back_v.bmp");
        Keep(OnDialog(Turned(usual)), "progress_shunk_v.bmp");
        var sheen = Layer.Make(W, H, (x, y) => y is >= 4 and < H - 4 ? p.ProgressSheen.With(70 * Math.Pow(Math.Sin(Math.PI * x / (W - 1)), 2)) : Rgba.Clear);      // the light that runs along
        Keep(sheen, "progress_glow_h.tga");
        Keep(Turned(sheen), "progress_glow_v.tga");
        foreach (string section in new[] { "Progress", "ProgressXP.HorzBlock", "ProgressXP.HorzEdge", "Progressxp.HorzBlockRed", "Progressxp.HorzBlockYellow", "Progressxp.HorzBlockBlue" })
            skin.Set(section, ("LeftWidth", 6), ("RightWidth", 6), ("TopHeight", 4), ("BottomHeight", 4));
        foreach (string section in new[] { "ProgressXP.VertBlock", "ProgressXP.VertEdge" }) skin.Set(section, ("LeftWidth", 4), ("RightWidth", 4), ("TopHeight", 6), ("BottomHeight", 6));
    }

    private void ToolTips(SkinFile skin)
    {
        Keep(Edged(50, 22, p.Bg3, p.Line), "tooltip_back.bmp");
        var tails = Load(Path.Combine(_template, "tooltip_arrows.bmp"));                             // a balloon's tail keeps its shape
        Keep(Layer.Make(tails.Width, tails.Height, (x, y) => tails[x, y] with { A = 255 } == Magenta ? Magenta : p.Bg3.With(255)), "tooltip_arrows.bmp");

        Layer Button(bool close, string state)
        {
            var c = New(16, 16);
            if (state != "normal") c.RoundRect(0.5, 0.5, 15.5, 15.5, 3.5, (close ? state == "hover" ? p.Red : p.RedLo : state == "hover" ? p.Green : p.GreenLo).With(255));
            var sign = (state == "normal" ? close ? p.CapRed : p.Text2 : close ? p.Text : p.TextOnGreen).With(255);
            if (close)
            {
                c.Line([(5, 5), (11, 11)], sign, 1.6);
                c.Line([(5, 11), (11, 5)], sign, 1.6);
                return c.Done();
            }
            for (int i = 0; i < 8; i++)                                                             // a cog
            {
                double a = i * 45 * (Math.PI / 180);
                c.Line([(8 + 4.2 * Math.Cos(a), 8 + 4.2 * Math.Sin(a)), (8 + 5.6 * Math.Cos(a), 8 + 5.6 * Math.Sin(a))], sign, 1.6);
            }
            c.Ellipse(4.6, 4.6, 11.4, 11.4, outline: sign, width: 1.5);
            return c.Done();
        }
        foreach (var (close, file) in new[] { (true, "tooltip_but_close.tga"), (false, "tooltip_but_settings.tga") })
            Keep(Beside(Button(close, "normal"), Button(close, "hover"), Button(close, "pressed")), file);
    }

    /// <summary>
    /// The words on push buttons, in the theme's light text colour. Windows' own dialogs that take no notice of dark mode (such as
    /// "Folder Access Denied") ask the skin for black ones, which can not be read on our dark buttons. WindowBlinds' colour file
    /// for a part overrides it: how many lines, then "part, state, R, G, B,". Part 1 is the push button; its states are any, normal,
    /// hover, pressed, disabled, default and glowing default. Not for check boxes: their words can be on a white dialog.
    /// </summary>
    private void ButtonText(SkinFile skin)
    {
        string file = $"{p.Name}.uis~_Button.colours";
        Rgb[] states = [p.UiText, p.UiText, p.Text, p.Text, p.SkinDisabledText, p.UiText, p.UiText];
        Output.Text(Path.Combine(_skin, file), $"{states.Length}\n" + string.Concat(states.Select((c, i) => $"1, {i}, {Commas(c)}, \n")), "\r\n");
        skin.Set("Button.VFonts", "Colours", Named(file));
    }

    // ---------------------------------------------------------------- what WindowBlinds shows about the skin
    private void About(SkinFile skin)
    {
        skin.Set("TitlebarSkin", ("SkinName", p.Name), ("SkinAuthor", p.Author), ("SpecialNotes", $"{p.Name} (c) 2026 {p.Author} - {p.SkinNotes}, built on the SkinStudio template"),
            ("AuthorsURL", ""), ("AuthorEmail", ""), ("Category", p.SkinCategory));
        string rights = $"{p.Name} (c) 2026 {p.Author}";
        var about = new Dictionary<string, string> { ["SkinAuthor"] = p.Author, ["AuthorsURL"] = "", ["AuthorEmail"] = "", ["SpecialNotes"] = rights, ["EditorNotes"] = rights };
        foreach (string file in Directory.GetFiles(_skin).Where(f => Path.GetExtension(f).ToLowerInvariant() is ".sss" or ".animations" or ".toolbaricons" or ".uis~" or ".toolbaricons~"))
            if (new SkinFile(file) is var other && other.SetEverywhere(about)) other.Save();
        skin.Set("Settings", "LightMode", 0);                                                       // otherwise WindowBlinds puts Windows' own programs in light mode
        var styles = new SkinFile(Path.Combine(_skin, $"{p.Name}.SSD"));                             // the names in WindowBlinds' list of substyles
        styles.Set("SkinStyle0", "Name", p.Name);
        styles.Set("SkinStyle1", "Name", $"{p.Name} (legacy Vista)");
        styles.Set("SkinStyle2", "Name", $"{p.Name} (legacy XP)");
        styles.Save();
    }

    /// <summary>
    /// The theme's own panel in place of the template's grey one and its moving bar. WindowBlinds finds it in
    /// [PleaseWait.BackgroundPerPixel] of the .xps files; the one for 200% is named in a .tga.dpi file, as in Stardock's own Diamond.
    /// </summary>
    private void PleaseWait()
    {
        const string Panel = "PleaseWait.BackgroundPerPixel";
        Keep(Splash.Draw(p, _build, 1), "please_wait_splash.tga");
        Keep(Splash.Draw(p, _build, 2), "please_wait_splash@2x.tga");
        Output.Text(Path.Combine(_skin, "please_wait_splash.tga.dpi"), $"[192]\nImage={Named("please_wait_splash@2x.tga")}\n", "\r\n");
        foreach (string file in Directory.GetFiles(_skin).Where(f => Path.GetExtension(f).Equals(".xps", StringComparison.OrdinalIgnoreCase)))
        {
            var settings = new SkinFile(file);
            if (!settings.Lines.Any(l => l.Trim() == $"[{Panel}]")) continue;
            settings.Set(Panel, "Image", Named("please_wait_splash.tga"));
            bool moving = false;
            settings.Lines = [.. settings.Lines.Where(l =>
            {
                if (l.Trim().StartsWith('[')) moving = l.Trim().StartsWith("[PleaseWait.Animation", StringComparison.Ordinal);
                return !moving;
            })];
            settings.Save();
        }
        foreach (string old in new[] { "please_wait_panel_win7.tga", "please_wait_ani_win7.NWA" }) File.Delete(Path.Combine(_skin, old));
    }

    /// <summary>The small picture in WindowBlinds' list of styles and in SkinStudio: two windows over a taskbar.</summary>
    private Layer Thumbnail(int width, int height)
    {
        const int Bar = 26;
        static Layer Small(Layer picture, int w, int h) => picture.Resize(w, h, Smoothing.Bicubic);
        var picture = Plain(width, height, p.PreviewBg);
        foreach (var (left, top, across, down, active) in new[] { (width * 0.36, 10, width * 0.56, height * 0.42, false), (width * 0.08, height * 0.2, width * 0.62, height * 0.5, true) })
        {
            int w = (int)across, h = (int)down;
            var window = Plain(w, h, p.Bg1);
            string tag = active ? "active" : "inactive";
            var (leftEdge, rightEdge) = EdgeColours(active);
            window.Lay(Small(Art("frame", $"titlebar_{tag}"), w, 20));
            var pen = window.Pen();
            pen.Rectangle(0, 0, w - 1, h - 1, null, leftEdge.With(255));
            if (active)
            {
                pen.Line([(w - 1, 0), (w - 1, h - 1)], rightEdge.With(255));
                pen.Line([(0, h - 1), (w - 1, h - 1)], p.GradEnd.With(255));
            }
            foreach (var (i, kind) in new[] { (0, "min"), (1, "max"), (2, "close") })
                window.Lay(Small(Art("caption", $"{kind}_{tag}_{(active && kind == "close" ? "hover" : "normal")}"), 23, 16), w - 23 * (3 - i) - 1, 2);
            if (active)
            {
                window.Lay(Small(Art("controls", "button_default"), 40, 13), 8, h - 22);
                window.Lay(Small(Art("controls", "check_on_normal"), 10, 10), 54, h - 20);
                pen.RoundedRectangle(8, 28, w - 30, 32, 2, p.Bg3.With(255));
                pen.RoundedRectangle(8, 28, (int)((w - 30) * 0.7), 32, 2, p.Green.With(255));
            }
            picture.Lay(window, (int)left, (int)top);
        }
        picture.Lay(Small(Art("taskbar", "taskbar_bottom"), width, Bar), 0, height - Bar);
        picture.Lay(Small(Art("start", "startbutton_normal"), 24, 24), width / 2 - 40, height - Bar + 1);
        picture.Lay(Small(Art("taskbar", "taskbutton_icon_active"), 22, 20), width / 2 - 12, height - Bar + 3);
        picture.Pen().RoundedRectangle(width / 2 - 6, height - Bar + 7, width / 2 + 4, height - Bar + 16, 2, p.Green.With(255));
        return picture;
    }
}
