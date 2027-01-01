using ThemeMania.Builder.Drawing;
using Point = (double X, double Y);

namespace ThemeMania.Builder.Art;

/// <summary>
/// The theme's icons. Windows' own (folders, drives, This PC, the Recycle Bin and others) are drawn here: dark bodies with an
/// outline in the signature gradient. When the icons of this PC's programs have been collected (shortcuts.json and
/// src\&lt;id&gt;.png in the folder THEME_ICON_SRC names, or in the library's shared\icons), AppIcons makes the theme's
/// versions of those too.
/// </summary>
public sealed class SystemIcons(Palette p) : IStep
{
    private delegate void Part(Canvas c, Rgba? fill, Rgba? outline, double width);

    private static readonly Rgba White = Rgba.White;

    public void Build(string build, Action<string> say)
    {
        string icons = Path.Combine(build, "icons"), folder = Path.Combine(icons, "out", "system");
        var drawn = Drawings.AsParallel().AsOrdered()
            .Select(d => (d.Name, Pictures: (IReadOnlyList<Layer>)[.. IconFile.Sizes.Select(size => Draw(d.Draw, size))])).ToList();
        foreach (var (name, pictures) in drawn) IconFile.Save(Path.Combine(folder, name + ".ico"), pictures);
        IconFile.Overview(Path.Combine(icons, "preview_system.png"), drawn);
        say($"{drawn.Count} system icons -> {folder}");
        if (File.Exists(AppIcons.List(build))) new AppIcons(p).Build(build, say);
    }

    private Canvas New(int size) => new(256, 256, size / 256.0, p.GradientSharp);

    private Layer Draw(Action<Canvas, int> draw, int size)
    {
        var c = New(size);
        draw(c, size);
        return c.Done();
    }

    private (string Name, Action<Canvas, int> Draw)[] Drawings =>
    [
        ("folder", (c, n) => Folder(c, n)), ("folder_open", (c, n) => Folder(c, n, open: true)),
        ("folder_documents", (c, n) => Folder(c, n, Document)), ("folder_downloads", (c, n) => Folder(c, n, Down)),
        ("folder_music", (c, n) => Folder(c, n, Music)), ("folder_pictures", (c, n) => Folder(c, n, Landscape)),
        ("folder_videos", (c, n) => Folder(c, n, Video)), ("folder_desktop", (c, n) => Folder(c, n, Desktop)),
        ("drive", Drive), ("this_pc", ThisPc), ("bin_empty", (c, n) => Bin(c, n, full: false)), ("bin_full", (c, n) => Bin(c, n, full: true)),
        ("network", Network), ("home", Home), ("gallery", Gallery), ("user", User), ("control_panel", ControlPanel),
    ];

    /// <summary>A stroke's width on a drawing 256 wide that is still just over a pixel when the icon is small.</summary>
    public static double Stroke(int size, double width) => Math.Max(width, 1.15 * 256 / size);

    private void Body(Canvas c, Part part, double width, Rgb? top = null, Rgb? bottom = null) => Body(p, c, (m, f, o, w) => part(m, f, o, w), width, top, bottom);

    /// <summary>A dark body with an outline in the signature gradient.</summary>
    public static void Body(Palette p, Canvas c, Action<Canvas, Rgba?, Rgba?, double> part, double width, Rgb? top = null, Rgb? bottom = null)
    {
        c.Shape(m => part(m, White, null, 0), top ?? p.Bg4, bottom ?? p.Bg2, Way.Down);
        c.Shape(m => part(m, null, White, width), p.GreenHi, p.GradEndHi, Way.Slant, sharp: 1.5);
    }

    private static Part Box(double x0, double y0, double x1, double y1, double radius) => (m, fill, outline, width) => m.RoundRect(x0, y0, x1, y1, radius, fill, outline, width);
    private static Part Outline(params Point[] points) => (m, fill, outline, width) => m.Polygon(points, fill, outline, width);

    // ---------------------------------------------------------------- folders
    private void Folder(Canvas c, int n, Action<Canvas, double, double, int>? sign = null, bool open = false)
    {
        double w = Stroke(n, 7);
        Body(c, Outline((22, 44), (98, 44), (116, 64), (234, 64), (234, 212), (22, 212)), w, p.Bg3, p.Bg1);
        Body(c, open ? Outline((44, 98), (250, 98), (222, 214), (18, 214)) : Box(22, 86, 234, 214, 14), w);
        var (x0, x1, y) = open ? (56, 230, 100) : (40, 216, 102);                                  // a line of light along the top of the front
        c.Shape(m => m.Line([(x0, y), (x1, y)], White, Math.Max(3, 1.6 * 256 / n)), p.GreenHi, p.GradEndHi, Way.Across, 200, 1.5);
        sign?.Invoke(c, 128, 160, n);
    }

    private Rgba Ink => p.Text.With(255);
    private Rgba Accent => p.GreenHi.With(255);

    private void Document(Canvas c, double x, double y, int n)
    {
        double w = Stroke(n, 6);
        c.RoundRect(x - 22, y - 30, x + 22, y + 30, 5, outline: Ink, width: w);
        for (int i = 0; i < 3; i++) c.Line([(x - 12, y - 12 + i * 12), (x + 12, y - 12 + i * 12)], Accent, w);
    }

    private void Down(Canvas c, double x, double y, int n)
    {
        double w = Stroke(n, 8);
        c.Line([(x, y - 30), (x, y + 18)], Accent, w);
        c.Line([(x - 20, y), (x, y + 20), (x + 20, y)], Accent, w);
        c.Line([(x - 26, y + 32), (x + 26, y + 32)], Ink, w);
    }

    private void Music(Canvas c, double x, double y, int n)
    {
        c.Ellipse(x - 26, y + 12, x - 6, y + 30, Accent);
        c.Ellipse(x + 6, y + 4, x + 26, y + 22, p.RedHi.With(255));
        c.Line([(x - 8, y + 20), (x - 8, y - 28), (x + 24, y - 36), (x + 24, y + 12)], Ink, Stroke(n, 7));
    }

    private void Landscape(Canvas c, double x, double y, int n)
    {
        c.RoundRect(x - 34, y - 26, x + 34, y + 30, 6, outline: Ink, width: Stroke(n, 6));
        c.Polygon([(x - 26, y + 22), (x - 6, y - 4), (x + 8, y + 12), (x + 16, y + 4), (x + 28, y + 22)], p.Green.With(255));
        c.Ellipse(x + 10, y - 18, x + 22, y - 6, p.RedHi.With(255));
    }

    private void Video(Canvas c, double x, double y, int n)
    {
        c.RoundRect(x - 34, y - 26, x + 34, y + 30, 6, outline: Ink, width: Stroke(n, 6));
        c.Polygon([(x - 10, y - 12), (x + 16, y + 2), (x - 10, y + 16)], Accent);
    }

    private void Desktop(Canvas c, double x, double y, int n)
    {
        double w = Stroke(n, 6);
        c.RoundRect(x - 34, y - 28, x + 34, y + 18, 5, outline: Ink, width: w);
        c.Line([(x, y + 18), (x, y + 30)], Ink, w);
        c.Line([(x - 16, y + 32), (x + 16, y + 32)], Accent, w);
    }

    // ---------------------------------------------------------------- the others
    private void Drive(Canvas c, int n)
    {
        Body(c, Box(18, 92, 238, 180, 20), Stroke(n, 7));
        c.Line([(40, 158), (150, 158)], p.Line.With(255), Stroke(n, 6));
        c.Ellipse(196, 148, 216, 168, Accent);
        c.Glow(p.Green.With(70), 3);
    }

    private void ThisPc(Canvas c, int n)
    {
        Body(c, Box(20, 30, 236, 186, 16), Stroke(n, 7), p.Bg3, p.Bg1);
        c.Polygon([(104, 186), (152, 186), (160, 216), (96, 216)], p.Bg3.With(255));
        Body(c, Box(70, 212, 186, 228, 8), Stroke(n, 5));
        new Emblems(p).Hexagon(c, 128, 108, 48, ButtonState.Normal, Math.Max(9, 1.4 * 256 / n));
    }

    private void Bin(Canvas c, int n, bool full)
    {
        double w = Stroke(n, 7);
        if (full)
        {
            c.Polygon([(70, 62), (110, 30), (130, 64)], p.Green.With(255));
            c.Polygon([(120, 66), (168, 26), (188, 70)], p.RedHi.With(255));
            c.Polygon([(96, 66), (140, 46), (150, 70)], p.Warn.With(255));
        }
        Body(c, Outline((52, 78), (204, 78), (188, 230), (68, 230)), w);
        Body(c, Box(36, 58, 220, 80, 9), w, p.Bg4, p.Bg3);
        foreach (int x in new[] { 98, 128, 158 }) c.Line([(x, 104), (x - (x - 128) * 0.08, 206)], p.Line.With(255), Stroke(n, 6));
    }

    private void Network(Canvas c, int n)
    {
        double w = Stroke(n, 7);
        Point[] places = [(128, 52), (56, 186), (200, 186)];
        foreach (var (a, b) in new[] { (0, 1), (0, 2), (1, 2) })
            c.Shape(m => m.Line([places[a], places[b]], White, w), p.GreenHi, p.GradEndHi, Way.Slant, sharp: 1.5);
        foreach (var (x, y) in places)
        {
            Body(c, Outline(Emblems.HexagonPoints(x, y, 38)), w);
            c.Ellipse(x - 10, y - 10, x + 10, y + 10, Accent);
        }
    }

    private void User(Canvas c, int n)
    {
        double w = Stroke(n, 7);
        Body(c, Box(40, 126, 216, 236, 60), w);
        Body(c, (m, fill, outline, width) => m.Ellipse(88, 30, 168, 110, fill, outline, width), w);
    }

    private void ControlPanel(Canvas c, int n)
    {
        Body(c, Box(20, 28, 236, 228, 22), Stroke(n, 7), p.Bg3, p.Bg1);
        foreach (var (i, place, colour) in new[] { (0, 0.3, p.GreenHi), (1, 0.7, p.Warn), (2, 0.5, p.RedHi) })
        {
            double y = 74 + i * 54, x = 56 + place * 144;
            c.Line([(56, y), (200, y)], p.Line.With(255), Stroke(n, 8));
            c.Ellipse(x - 15, y - 15, x + 15, y + 15, colour.With(255));
        }
    }

    private void Home(Canvas c, int n)
    {
        Body(c, Outline((128, 26), (236, 118), (210, 118), (210, 228), (46, 228), (46, 118), (20, 118)), Stroke(n, 7));
        c.Shape(m => m.RoundRect(104, 150, 152, 228, 8, White), p.GreenHi, p.GradEndHi, Way.Slant, sharp: 1.5);     // the door
    }

    private void Gallery(Canvas c, int n)
    {
        double w = Stroke(n, 7);
        Body(c, Box(56, 24, 236, 168, 16), w, p.Bg3, p.Bg1);
        Body(c, Box(20, 78, 200, 228, 16), w);
        c.Polygon([(40, 210), (88, 142), (120, 182), (140, 160), (182, 210)], p.Green.With(255));
        c.Ellipse(146, 104, 172, 130, p.RedHi.With(255));
    }
}
