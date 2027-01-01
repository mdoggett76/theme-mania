using ThemeMania.Builder.Drawing;
using Point = (double X, double Y);

namespace ThemeMania.Builder.Art;

/// <summary>
/// The artwork of the theme's window skin and Start menu, at 100, 150 and 200%: artwork\&lt;scale&gt;\&lt;group&gt;\&lt;name&gt;_&lt;state&gt;.png.
///
/// The look: near-black surfaces, thin borders, corners rounded by 4 pixels. Green is the theme's main accent (hover, focus,
/// selection, progress), Red is for closing and alerts, and the signature gradient runs from Green to GradEnd along the
/// title bar, the frame and the taskbar. Signs are drawn with a heavier stroke than Windows' own, to read well.
/// </summary>
public sealed class Artwork(Palette p) : IStep
{
    private const double InactiveFade = 0.5;      // how strong the accents of a window that is not in use are
    private const double InactiveSign = 0.35;    // how far its buttons' signs fade towards the title bar
    public const int ActiveEdge = 170, InactiveEdge = 85;      // how solid the side borders are
    private const double Stroke = 1.6;           // the signs' stroke
    private static readonly Rgba White = Rgba.White;

    private readonly Emblems _emblems = new(p);

    public void Build(string build, Action<string> say)
    {
        string folder = Path.Combine(build, "artwork");
        int count = 0;
        foreach (var (name, scale) in new[] { ("100", 1.0), ("150", 1.5), ("200", 2.0) })
        {
            Parallel.Invoke([.. Groups(scale, (group, file, picture) =>
            {
                picture.SavePng(Path.Combine(folder, name, group, file + ".png"));
                Interlocked.Increment(ref count);
            })]);
            say($"done {name}");
        }
        say($"{count} images in {folder}");
    }

    /// <summary>What is done with a finished picture.</summary>
    public delegate void Keep(string group, string name, Layer picture);

    private IEnumerable<Action> Groups(double scale, Keep keep) =>
        new Action<double, Keep>[] { CaptionButtons, TitleBar, FrameEdges, Taskbar, TaskButtons, StartButton, StartMenu, PushButton, CheckAndRadio, Scrollbar, Progress, Tabs, Menus, TextBox }
            .Select(draw => (Action)(() => draw(scale, keep)));

    public Canvas New(double width, double height, double scale) => new(width, height, scale, p.GradientSharp);

    private static Rgb Lower(Rgb c) => new(c.R - 3, c.G - 3, c.B - 3);

    // ---------------------------------------------------------------- title bar and frame
    private static void Sign(Canvas c, string kind, double cx, double cy, Rgba colour)
    {
        const double H = 5, Back = 2.2;                                                            // half its size; how far back the window behind is
        switch (kind)
        {
            case "min": c.Line([(cx - H, cy), (cx + H, cy)], colour, Stroke); break;
            case "max": c.RoundRect(cx - H, cy - H, cx + H, cy + H, 1.5, outline: colour, width: Stroke); break;
            case "restore":
                c.Line([(cx - H + Back, cy - H + Back - 0.2), (cx - H + Back, cy - H), (cx + H, cy - H), (cx + H, cy + H - Back), (cx + H - Back + 0.2, cy + H - Back)], colour, Stroke);
                c.RoundRect(cx - H, cy - H + Back, cx + H - Back, cy + H, 1.2, outline: colour, width: Stroke);
                break;
            case "close":
                c.Line([(cx - H, cy - H), (cx + H, cy + H)], colour, Stroke);
                c.Line([(cx - H, cy + H), (cx + H, cy - H)], colour, Stroke);
                break;
            case "help":
                double r = H * 0.75;
                c.Line([.. Arc(190, 400, 15).Select(a => (cx + r * Math.Cos(a), cy - 1.6 + r * Math.Sin(a))), (cx, cy + 1.2), (cx, cy + 2.2)], colour, Stroke);
                c.Ellipse(cx - 1.1, cy + H - 0.6, cx + 1.1, cy + H + 1.6, colour);
                break;
        }
    }

    /// <summary>Angles from one to just before another, in radians.</summary>
    private static IEnumerable<double> Arc(int from, int before, int step)
    {
        for (int a = from; a < before; a += step) yield return a * (Math.PI / 180);
    }

    private void CaptionButtons(double scale, Keep keep)
    {
        const int W = 46, H = 32;
        foreach (string kind in new[] { "min", "max", "restore", "close", "help" })
            foreach (bool active in new[] { true, false })
                foreach (string state in new[] { "normal", "hover", "pressed", "disabled" })
                {
                    var c = New(W, H, scale);
                    bool close = kind == "close";
                    var sign = active ? p.Text : p.TextInactive;
                    if (state is "hover" or "pressed")
                    {
                        bool hover = state == "hover";
                        sign = close ? p.TextOnRed : p.TextOnGreen;
                        c.RoundRect(3, 3, W - 3, H - 3, 5, (close ? hover ? p.Red : p.RedLo : hover ? p.Green : p.GreenLo).With(255));
                        if (hover) c.Glow((close ? p.RedHi : p.GreenHi).With(110), 2.5);
                    }
                    else if (state == "disabled") sign = p.TextDisabled;
                    else if (p.CaptionStyle is "glyph" or "plate")                                 // windows not in use keep the colours, fainter
                    {
                        bool plate = p.CaptionStyle == "plate";
                        var accent = close ? p.RedHi : p.Green;
                        sign = plate ? close ? p.CapRed : p.CapGreen : accent;
                        if (!active) sign = Rgb.Mix(sign, p.TitleBgInactive, InactiveSign);
                        double k = active ? 1 : InactiveFade;
                        if (plate) c.RoundRect(3, 3, W - 3, H - 3, 5, accent.With(30 * k), accent.With(110 * k));
                    }
                    Sign(c, kind, W / 2, H / 2, sign.With(255));
                    keep("caption", $"{kind}_{(active ? "active" : "inactive")}_{state}", c.Done());
                }
    }

    /// <summary>The title bar, made to be stretched: the signature gradient along its top.</summary>
    private void TitleBar(double scale, Keep keep)
    {
        const int W = 240, H = 32;
        foreach (bool active in new[] { true, false })
        {
            var c = New(W, H, scale);
            double k = active ? 1 : InactiveFade;
            var ground = active ? p.TitleBg : p.TitleBgInactive;
            c.Blend(0, 0, W, H, ground.With(255), Lower(ground).With(255), Way.Down);
            c.Tint(p.Green, p.GradEnd, (int)(p.TintEdge * k), (int)(p.TintFar * k), Way.Across);
            c.Blend(0, 0, W, 2, p.Green.With(255 * k), p.GradEnd.With(255 * k), Way.Across);
            c.Blend(0, 2, W, 3, p.Green.With(60 * k), p.GradEnd.With(60 * k), Way.Across);
            c.Rect(0, H - 1, W, H, p.LineDim.With(255));
            c.Picture = new Layer(c.Picture.Width, c.Picture.Height, ground.With(255)).Lay(c.Picture);      // nothing see-through
            keep("frame", $"titlebar_{(active ? "active" : "inactive")}", c.Done());
        }
    }

    private void FrameEdges(double scale, Keep keep)
    {
        const int B = 4, L = 64;
        foreach (bool active in new[] { true, false })
        {
            string tag = active ? "active" : "inactive";
            Rgba left = p.Green.With(active ? ActiveEdge : InactiveEdge), right = p.GradEnd.With(active ? ActiveEdge : InactiveEdge);
            foreach (var (name, x, colour) in new[] { ("left", 0, left), ("right", B - 1, right) })
            {
                var side = New(B, L, scale);
                side.Rect(0, 0, B, L, p.Bg1.With(255));
                side.Rect(x, 0, x + 1, L, colour);
                keep("frame", $"{name}_{tag}", side.Done());
            }
            var c = New(240, B, scale);
            c.Rect(0, 0, 240, B, p.Bg1.With(255));
            c.Blend(0, B - 1, 240, B, left, right, Way.Across);
            keep("frame", $"bottom_{tag}", c.Done());
        }
    }

    // ---------------------------------------------------------------- taskbar and Start
    private void Taskbar(double scale, Keep keep)
    {
        const int W = 240, H = 48;
        var c = New(W, H, scale);
        c.Rect(0, 0, W, H, p.TaskbarBg.With(238));
        c.Tint(p.Green, p.GradEnd, (int)p.TintEdge, (int)p.TintFar, Way.Across);
        if (p.TaskbarLeftWash is var (colour, strength))                                           // full at the left, gone by the middle
        {
            var ramp = Mask.Right.With(v => 255 - v).Resize(c.Picture.Width, c.Picture.Height)
                .With(v => (int)(strength * Math.Pow(Math.Max(0.0, (v / 255.0 - 0.5) / 0.5), 1.3)));
            c.Picture.Lay(new Layer(c.Picture.Width, c.Picture.Height, colour.With(0)).WithAlpha(ramp.Times(c.Picture.Alpha)));
        }
        c.Blend(0, 0, W, 1, p.Green.With(200), p.GradEnd.With(200), Way.Across);
        keep("taskbar", "taskbar_bottom", c.Done());

        c = New(H, W, scale);                                                                      // for a taskbar at the side of the screen
        c.Rect(0, 0, H, W, p.TaskbarBg.With(238));
        c.Tint(p.Green, p.GradEnd, (int)p.TintEdge, (int)p.TintFar, Way.Down, fromRight: true);
        c.Blend(H - 1, 0, H, W, p.Green.With(200), p.GradEnd.With(200), Way.Down);
        keep("taskbar", "taskbar_left", c.Done());
    }

    /// <summary>A program's button on the taskbar: with only its icon, and with its name too.</summary>
    private void TaskButtons(double scale, Keep keep)
    {
        foreach (var (kind, width) in new[] { ("icon", 44), ("wide", 120) })
            foreach (string state in new[] { "normal", "hover", "active", "active_hover", "pressed", "flash" })
            {
                var c = New(width, 40, scale);
                Rgba? fill = state switch
                {
                    "hover" => p.TaskbarHover.With(150), "active" => p.TaskbarActive.With(200), "active_hover" => p.TaskbarHover.With(220),
                    "pressed" => p.TaskbarActive.With(130), "flash" => p.Red.With(70), _ => null,
                };
                if (fill is not null) c.RoundRect(1, 2, width - 1, 38, 4, fill);
                double middle = width / 2.0, bar = kind == "icon" ? 16 : width - 16;
                if (state is "active" or "active_hover" or "flash")
                    c.RoundRect(middle - bar / 2, 35, middle + bar / 2, 38, 1.5, (state == "flash" ? p.Red : p.Green).With(255));
                else c.RoundRect(middle - 3, 35.5, middle + 3, 37.5, 1, p.Text2.With(200));        // running, but not in front
                keep("taskbar", $"taskbutton_{kind}_{state}", c.Done());
            }
    }

    /// <summary>The Start button's rounded plate: a faint fill and an outline in the signature gradient.</summary>
    public void StartTile(Canvas c, double x0, double y0, double x1, double y1, double radius, ButtonState state)
    {
        var (from, to) = state == ButtonState.Pressed ? (p.GreenLo, p.GradEndLo) : (p.Green, p.GradEnd);
        c.RoundRect(x0, y0, x1, y1, radius, p.Bg1.With(200));
        c.Shape(m => m.RoundRect(x0, y0, x1, y1, radius, White), p.Green, p.GradEnd, Way.Slant,
            state switch { ButtonState.Hover => 70, ButtonState.Pressed => 105, _ => 34 }, 2.0);
        c.Shape(m => m.RoundRect(x0, y0, x1, y1, radius, outline: White, width: 1.4), from, to, Way.Slant, state == ButtonState.Normal ? 190 : 255, 3.5);
    }

    private void StartButton(double scale, Keep keep)
    {
        foreach (var state in Enum.GetValues<ButtonState>())
        {
            const double S = 48, Right = 4;                                                        // moved right, clear of the taskbar's rounded end
            bool pressed = state == ButtonState.Pressed;
            var c = New(S, S, scale);
            double inset = pressed ? 7 : 6;                                                        // pressed, it sinks a pixel
            StartTile(c, inset + Right, inset, S - inset + Right - 2, S - inset, 9, state);
            if (state == ButtonState.Hover) c.Glow(p.GreenHi.With(90), 2.5);
            _emblems.Draw(c, S / 2 + Right - 1, S / 2 + 0.5, pressed ? 10 : 10.5, state, 2.0);
            keep("start", $"startbutton_{state.ToString().ToLowerInvariant()}", c.Done());

            const double W = 104, H = 40;                                                          // with the word START, for a taskbar that starts at the left
            c = New(W, H, scale);
            inset = pressed ? 5 : 4;
            StartTile(c, inset, inset, W - inset, H - inset, 8, state);
            if (state == ButtonState.Hover) c.Glow(p.GreenHi.With(80), 2.5);
            _emblems.Draw(c, 22, H / 2 + 0.5, 9, state, 1.9);
            using var words = new Words("segoeuib.ttf", (int)Math.Round(13 * c.Scale));
            words.Write(c.Picture, "START", 38 * c.Scale, H / 2 * c.Scale + (words.Above - words.Below) / 2, p.Text.With(255));
            keep("start", $"startbutton_wide_{state.ToString().ToLowerInvariant()}", c.Done());
        }
        var logo = New(128, 128, scale);                                                           // for the Start menu's head and the about box
        StartTile(logo, 8, 8, 120, 120, 24, ButtonState.Normal);
        _emblems.Draw(logo, 64, 65, 36, ButtonState.Normal, 5);
        logo.Glow(p.Green.With(70), 6);
        keep("start", "logo_128", logo.Done());
    }

    /// <summary>The icon of the Edge and Chrome themes: the emblem on a rounded tile; for the hexagon, a hexagon.</summary>
    public Layer BrowserIcon()
    {
        if (p.StartEmblem != "hexagon")
        {
            var c = New(128, 128, 1);
            StartTile(c, 6, 6, 122, 122, 24, ButtonState.Normal);
            _emblems.Draw(c, 64, 66, 40, ButtonState.Normal, 5);
            return c.Done();
        }
        var icon = new Layer(128, 128);
        var pen = icon.Pen();
        Point[] hexagon = [(64, 8), (112, 36), (112, 92), (64, 120), (16, 92), (16, 36)];
        pen.Polygon(hexagon, p.Bg1.With(255));
        pen.Outline(hexagon, p.Green.With(255));
        for (int i = 0; i < 3; i++) pen.Line([.. hexagon, hexagon[0]], Rgb.Mix(p.Green, p.GradEnd, i / 2.0).With(255), 6 - i * 2);
        pen.Ellipse(46, 46, 82, 82, p.Green.With(255));
        return icon;
    }

    private void StartMenu(double scale, Keep keep)
    {
        var c = New(96, 96, scale);                                                                // the panel; its outer 12 pixels are not stretched
        c.RoundRect(0, 0, 96, 96, 8, p.Bg1.With(246), p.Line.With(255));
        c.Blend(8, 0, 96 - 8, 2, p.Green.With(255), p.GradEnd.With(255), Way.Across);
        keep("startmenu", "panel", c.Done());
        foreach (string state in new[] { "hover", "selected", "pressed" })
        {
            c = New(64, 36, scale);
            c.RoundRect(0, 0, 64, 36, 5, (state == "pressed" ? p.Bg4 : p.Bg3).With(255));
            if (state == "selected") c.RoundRect(0, 0, 64, 36, 5, outline: p.Green.With(255), width: 1.2);
            c.RoundRect(2, 10, 5, 26, 1.5, p.Green.With(255));
            keep("startmenu", $"item_{state}", c.Done());
        }
        foreach (string state in new[] { "normal", "hover", "focused" })
        {
            bool focused = state == "focused";
            c = New(120, 36, scale);
            c.RoundRect(0, 0, 120, 36, 18, p.Bg0.With(255), (focused ? p.Green : state == "hover" ? p.Text2 : p.Line).With(255), focused ? 2 : 1);
            keep("startmenu", $"search_{state}", c.Done());
            c = New(20, 20, scale);                                                                // the magnifier on its own: the box is stretched
            var colour = (focused ? p.Green : p.Text2).With(255);
            c.Ellipse(3, 3, 14, 14, outline: colour, width: 1.7);
            c.Line([(12.6, 12.6), (16.5, 16.5)], colour, 1.8);
            keep("startmenu", $"search_icon_{state}", c.Done());
        }
        foreach (string state in new[] { "normal", "hover", "pressed" })
        {
            c = New(36, 36, scale);
            if (state != "normal") c.RoundRect(1, 1, 35, 35, 6, (state == "hover" ? p.Red : p.RedLo).With(255));
            var sign = (state == "normal" ? p.Text : p.TextOnRed).With(255);
            c.Line([.. Arc(-60, 241, 10).Select(a => (18 + 7 * Math.Cos(a), 18 + 7 * Math.Sin(a)))], sign, 1.8);
            c.Line([(18, 18 - 9), (18, 18 - 2)], sign, 1.8);
            keep("startmenu", $"power_{state}", c.Done());
        }
        foreach (string state in new[] { "hover", "pressed" })
        {
            c = New(96, 84, scale);
            c.RoundRect(0, 0, 96, 84, 6, (state == "hover" ? p.Bg3 : p.Bg4).With(255));
            keep("startmenu", $"tile_{state}", c.Done());
        }
    }

    // ---------------------------------------------------------------- what is inside windows
    /// <summary>Dialog buttons, in the style of the title bar's: white words read well on every one.</summary>
    private void PushButton(double scale, Keep keep)
    {
        const int W = 80, H = 28;                                                                  // stretched, so that the gradient spans the button
        void Plate(Canvas c, Rgba? fill, Rgba? outline = null, double width = 1) => c.RoundRect(1, 1, W - 1, H - 1, 5, fill, outline, width);
        foreach (var (state, fill, edge, width) in new[] { ("normal", 30, 150, 1.0), ("default", 45, 255, 2.0), ("hover", 70, 230, 1.0), ("pressed", 110, 255, 1.5), ("disabled", 10, 255, 1.0) })
        {
            var c = New(W, H, scale);
            Plate(c, p.Bg2.With(255));
            if (state is "normal" or "default")
            {
                c.Shape(m => Plate(m, White), p.Green, p.GradEnd, Way.Across, fill, 1.6);
                c.Shape(m => Plate(m, null, White, width), p.Green, p.GradEnd, Way.Across, edge, 1.6);
            }
            else
            {
                var plate = New(W, H, scale);                                                      // on its own, so that it tints what is under it
                Plate(plate, (state == "disabled" ? p.Line : p.Green).With(fill), (state switch { "disabled" => p.Line, "hover" => p.GreenHi, _ => p.Green }).With(edge), width);
                c.Picture.Lay(plate.Picture);
            }
            if (state == "hover") c.Glow(p.GreenHi.With(90), 2.0);
            keep("controls", $"button_{state}", c.Done());
        }
    }

    public void CheckAndRadio(double scale, Keep keep)
    {
        const int S = 16;
        foreach (var (kind, value) in new[] { ("check", "off"), ("check", "on"), ("check", "mixed"), ("radio", "off"), ("radio", "on") })
            foreach (string state in new[] { "normal", "hover", "pressed", "disabled" })
            {
                var c = New(S, S, scale);
                T By<T>(T normal, T hover, T pressed, T disabled) => state switch { "hover" => hover, "pressed" => pressed, "disabled" => disabled, _ => normal };
                var on = By(p.Green, p.GreenHi, p.GreenLo, p.TextDisabled);
                var fill = value == "off" ? By(p.Bg1, p.Bg3, p.Bg4, p.Bg1) : on;
                var edge = value == "off" ? By(p.Text2, p.Green, p.GreenLo, p.TextDisabled) : on;
                var mark = (state == "disabled" ? p.Bg1 : p.TextOnGreen).With(255);
                if (kind == "check")
                {
                    c.RoundRect(1, 1, S - 1, S - 1, 3, fill.With(255), edge.With(255), 1.3);
                    if (value == "on") c.Line([(4.2, 8.4), (6.8, 11), (11.8, 5.2)], mark, 1.9);
                    else if (value == "mixed") c.Line([(4.8, 8), (11.2, 8)], mark, 2);
                }
                else
                {
                    c.Ellipse(1, 1, S - 1, S - 1, fill.With(255), edge.With(255), 1.3);
                    if (value == "on") c.Ellipse(5, 5, S - 5, S - 5, mark);
                }
                keep("controls", $"{kind}_{value}_{state}", c.Done());
            }
    }

    private void Scrollbar(double scale, Keep keep)
    {
        const int T = 14;
        foreach (var (name, w, h) in new[] { ("v", T, 64), ("h", 64, T) })
        {
            var c = New(w, h, scale);
            c.Rect(0, 0, w, h, p.Bg1.With(255));
            keep("controls", $"scroll_track_{name}", c.Done());
        }
        foreach (var (state, colour, sign) in new[] { ("normal", p.Line.With(255), p.Text2), ("hover", p.Green.With(220), p.Green),
                                                      ("pressed", p.Green.With(255), p.GreenHi), ("disabled", p.LineDim.With(255), p.TextDisabled) })
        {
            var c = New(T, 48, scale);
            c.RoundRect(3.5, 2, T - 3.5, 46, 3.5, colour);
            keep("controls", $"scroll_thumb_v_{state}", c.Done());
            c = New(48, T, scale);
            c.RoundRect(2, 3.5, 46, T - 3.5, 3.5, colour);
            keep("controls", $"scroll_thumb_h_{state}", c.Done());
            foreach (var (way, points) in new (string, Point[])[] { ("up", [(4, 9), (7, 5), (10, 9)]), ("down", [(4, 5), (7, 9), (10, 5)]),
                                                                    ("left", [(9, 4), (5, 7), (9, 10)]), ("right", [(5, 4), (9, 7), (5, 10)]) })
            {
                c = New(T, T, scale);
                c.Polygon(points, sign.With(255));
                keep("controls", $"scroll_arrow_{way}_{state}", c.Done());
            }
        }
    }

    private void Progress(double scale, Keep keep)
    {
        const int W = 120, H = 8;
        var c = New(W, H, scale);
        c.RoundRect(0, 0, W, H, 4, p.Bg3.With(255));
        keep("controls", "progress_track", c.Done());
        foreach (var (name, from, to) in new[] { ("normal", p.GreenLo, p.Green), ("error", p.RedLo, p.Red), ("paused", p.WarnLo, p.Warn) })
        {
            c = New(W, H, scale);
            c.Blend(0, 0, W, H, from.With(255), to.With(255), Way.Across);
            var shape = New(W, H, scale);
            shape.RoundRect(0, 0, W, H, 4, White);
            c.Picture = c.Picture.WithAlpha(shape.Picture.Alpha);
            keep("controls", $"progress_fill_{name}", c.Done());
        }
    }

    private void Tabs(double scale, Keep keep)
    {
        const int W = 96, H = 32;
        foreach (string state in new[] { "normal", "hover", "selected", "disabled" })
        {
            var c = New(W, H, scale);
            if (state == "hover") c.RoundRect(0, 0, W, H + 4, 5, p.Bg3.With(255));
            else if (state == "selected")
            {
                c.RoundRect(0, 0, W, H + 4, 5, p.Bg2.With(255), p.Line.With(255));
                c.RoundRect(10, 0, W - 10, 2.5, 1.2, p.Green.With(255));
            }
            keep("controls", $"tab_{state}", c.Done());
        }
        var pane = New(64, 64, scale);
        pane.Rect(0, 0, 64, 64, p.Bg2.With(255));
        pane.Rect(0, 0, 64, 1, p.Line.With(255));
        keep("controls", "tab_pane", pane.Done());
    }

    private void Menus(double scale, Keep keep)
    {
        void One(string name, double w, double h, Action<Canvas> draw)
        {
            var c = New(w, h, scale);
            draw(c);
            keep("menu", name, c.Done());
        }
        One("menu_bg", 64, 64, c => c.RoundRect(0, 0, 64, 64, 6, p.Bg1.With(250), p.Line.With(255)));
        One("menu_item_hover", 64, 28, c =>
        {
            c.RoundRect(4, 1, 60, 27, 4, p.Bg3.With(255));
            c.RoundRect(5, 8, 8, 20, 1.5, p.Green.With(255));
        });
        One("menu_item_disabled_hover", 64, 28, c => c.RoundRect(4, 1, 60, 27, 4, p.Bg2.With(255)));
        One("menu_separator", 64, 9, c => c.Rect(10, 4, 54, 5, p.Line.With(255)));
        One("menubar_item_hover", 48, 24, c => c.RoundRect(0, 1, 48, 23, 4, p.Bg3.With(255)));
        One("menubar_item_pressed", 48, 24, c => c.RoundRect(0, 1, 48, 23, 4, p.Bg4.With(255)));
        One("menu_check", 16, 16, c => c.Line([(4, 8.4), (6.8, 11), (12, 5)], p.Green.With(255), 1.8));
        One("menu_radio", 16, 16, c => c.Ellipse(5, 5, 11, 11, p.Green.With(255)));
        One("menu_submenu", 16, 16, c => c.Line([(6.5, 4.5), (10, 8), (6.5, 11.5)], p.Text2.With(255), 1.5));
    }

    private void TextBox(double scale, Keep keep)
    {
        foreach (var (state, edge, width) in new[] { ("normal", p.Line, 1), ("hover", p.Text2, 1), ("focused", p.Green, 2), ("disabled", p.LineDim, 1) })
        {
            var c = New(64, 28, scale);
            c.RoundRect(0.5, 0.5, 63.5, 27.5, 4, (state == "disabled" ? p.Bg1 : p.Bg0).With(255), edge.With(255), width);
            keep("controls", $"textbox_{state}", c.Done());
        }
    }
}
