using System.Globalization;
using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Imaging;

namespace ThemeMania;

/// <summary>A theme's colours by the names its definition gives them (BG_0, GREEN, TITLE_TEXT …), as the engine sends them.</summary>
public sealed class Palette(JsonObject names)
{
    public Color this[string name] => Look.Colour(names[name]!);

    /// <summary>How strongly the title bar is tinted, 0 to 255.</summary>
    public double TintEdge => names["TINT_EDGE"]?.GetValue<double>() ?? 34;
}

/// <summary>The sizes, in pixels, of a theme's own pieces on a drawing this big.</summary>
public sealed record MockSizes(int[] view, int emblem, int task_icon, int desk_icon, int pointer)
{
    public static MockSizes For(Size size)
    {
        double s = size.Height / MockDesktop.SheetHeight;
        int At(double units) => (int)Math.Round(units * s);
        return new MockSizes([(int)size.Width, (int)size.Height], At(24), At(18), At(30), At(22));
    }
}

/// <summary>
/// A small desktop drawn in a theme's palette: a window with its title bar and caption buttons, text, a selection, a text
/// field, two buttons, a Start menu with tiles, and the taskbar. The theme creator's Colours page uses it, and the Preview
/// window draws it larger over the theme's own backdrop with the theme's real Start button, icons and pointer.
///
/// It is laid out on a sheet 304 units high and scaled to the control's height. One wider than 470 units has room for a
/// column of desktop icons on the right.
/// </summary>
public sealed class MockDesktop : Control
{
    public const double SheetHeight = 304, SheetWidth = 470;

    private static readonly Typeface Plain = new("Segoe UI, Inter, $Default"), SemiBold = new("Segoe UI, Inter, $Default", FontStyle.Normal, FontWeight.SemiBold);

    private DrawingContext _on = null!;

    public Palette? Colours { get; private set; }
    public Bitmap? Backdrop { get; private set; }
    public Bitmap? Emblem { get; set; }
    public Bitmap? Pointer { get; set; }
    public IReadOnlyList<Bitmap> TaskIcons { get; set; } = [];
    public IReadOnlyList<(Bitmap Picture, string Label)> DeskIcons { get; set; } = [];
    public string WindowTitle { get; set; } = "Pictures";

    public MockDesktop() => ClipToBounds = true;

    public void Show(Palette colours)
    {
        Colours = colours;
        InvalidateVisual();
    }

    /// <summary>Changes the picture behind the drawing. Null: a gradient in the theme's colours.</summary>
    public void ShowBackdrop(Bitmap? picture)
    {
        Backdrop = picture;
        InvalidateVisual();
    }

    private static IBrush Fill(Color c) => new SolidColorBrush(c);

    private static IBrush Across(Color from, Color to, bool down = false) => new LinearGradientBrush
    {
        StartPoint = new RelativePoint(0, 0, RelativeUnit.Relative), EndPoint = new RelativePoint(down ? 0 : 1, down ? 1 : 0, RelativeUnit.Relative),
        GradientStops = { new GradientStop(from, 0), new GradientStop(to, 1) },
    };

    private void Box(double x0, double y0, double x1, double y1, IBrush? fill, Color? line = null) =>
        _on.DrawRectangle(fill, line is { } c ? new Pen(Fill(c), 0.8) : null, new Rect(x0, y0, x1 - x0, y1 - y0));

    /// <summary>Words whose middle is at y; x is their left, middle or right (-1, 0 or 1).</summary>
    private void Words(double x, double y, string text, Color colour, double points = 9, bool bold = false, int side = -1)
    {
        var words = new FormattedText(text, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, bold ? SemiBold : Plain, points * 4 / 3, Fill(colour));
        _on.DrawText(words, new Point(side < 0 ? x : side == 0 ? x - words.Width / 2 : x - words.Width, y - words.Height / 2));
    }

    /// <summary>A picture made for this size, drawn pixel for pixel with its middle (or its corner) at a point.</summary>
    private void Picture(Bitmap picture, double x, double y, double scale, bool corner = false)
    {
        double w = picture.PixelSize.Width / scale, h = picture.PixelSize.Height / scale;
        _on.DrawImage(picture, corner ? new Rect(x, y, w, h) : new Rect(x - w / 2, y - h / 2, w, h));
    }

    public override void Render(DrawingContext on)
    {
        if (Colours is not { } p || Bounds.Height < 10) return;
        _on = on;
        double s = Bounds.Height / SheetHeight, wide = Bounds.Width / s;
        if (Backdrop is { } back) on.DrawImage(back, new Rect(back.Size), new Rect(Bounds.Size));
        using var scaled = on.PushTransform(Matrix.CreateScale(s, s));
        Color accent = p["GREEN"], end = p["GRAD_END"], text = p["TEXT"], text2 = p["TEXT_2"], line = p["LINE"];
        if (Backdrop == null) Box(0, 0, wide, SheetHeight, Across(Look.Mix(p["BG_0"], end, 0.30), p["PREVIEW_BG"], down: true));

        // ---- the desktop's icons, down the right-hand side (only where there is room beside the Start menu)
        if (wide - SheetWidth >= 56)
            foreach (var ((picture, label), i) in DeskIcons.Take(5).Select((d, i) => (d, i)))
            {
                double cx = wide - 34, cy = 30 + i * 50;
                Picture(picture, cx, cy, s);
                Words(cx + 0.6, cy + 24.6, label, Colors.Black, 8, side: 0);              // a soft shadow, as Windows draws
                Words(cx, cy + 24, label, Colors.White, 8, side: 0);
            }

        // ---- the window
        const double x0 = 16, y0 = 14, x1 = 318, y1 = 226;
        Box(x0, y0, x1, y1, Fill(p["BG_1"]), line);
        double wash = p.TintEdge / 255 * 1.6;
        Box(x0 + 1, y0 + 1, x1 - 1, y0 + 27, Across(Look.Mix(p["BG_2"], accent, wash), Look.Mix(p["BG_2"], end, wash)));
        Words(x0 + 10, y0 + 14, WindowTitle, p["TITLE_TEXT"], bold: true);
        Box(x1 - 29, y0 + 1, x1 - 1, y0 + 27, Fill(p["RED"]));
        Words(x1 - 71, y0 + 14, "–", text, side: 0);
        Words(x1 - 43, y0 + 14, "□", text, side: 0);
        Words(x1 - 15, y0 + 14, "✕", p["TEXT_ON_RED"], side: 0);
        Words(x0 + 12, y0 + 46, "Text looks like this", text);
        Words(x0 + 12, y0 + 64, "Secondary text, such as dates and sizes", text2, 8);
        Box(x0 + 8, y0 + 78, x1 - 8, y0 + 100, Fill(p["SKIN_SELECTION"]));
        Words(x0 + 14, y0 + 89, "A selected item", text);
        Words(x0 + 14, y0 + 113, "An item that is not selected", text);
        Box(x0 + 10, y0 + 130, x1 - 10, y0 + 156, Fill(p["BG_0"]), line);
        Words(x0 + 18, y0 + 143, "A text field", text);
        Box(x0 + 84, y0 + 135, x0 + 84.8, y0 + 151, Fill(accent));
        const double by = y0 + 172;
        Box(x1 - 172, by, x1 - 94, by + 28, Fill(accent), p["GREEN_HI"]);
        Words(x1 - 133, by + 14, "OK", p["TEXT_ON_GREEN"], bold: true, side: 0);
        Box(x1 - 88, by, x1 - 10, by + 28, Fill(p["BG_3"]), line);
        Words(x1 - 49, by + 14, "Cancel", text, side: 0);
        Words(x0 + 12, by + 14, "Button text", text2, 8);
        if (Pointer is { } pointer) Picture(pointer, x0 + 196, y0 + 104, s, corner: true);

        // ---- the Start menu
        const double sx0 = 330, sy0 = 96, sx1 = SheetWidth - 12, sy1 = SheetHeight - 40, tile = (sx1 - sx0 - 30) / 2;
        Box(sx0, sy0, sx1, sy1, Fill(p["BG_1"]), line);
        Words(sx0 + 10, sy0 + 14, "Start", text, bold: true);
        Color[] marks = [accent, end, text2];
        for (int i = 0; i < 4; i++)
        {
            double tx = sx0 + 10 + (tile + 10) * (i % 2), ty = sy0 + 28 + (tile + 10) * (i / 2);
            if (i == 0) Box(tx, ty, tx + tile, ty + tile, Across(accent, end));
            else
            {
                Box(tx, ty, tx + tile, ty + tile, Fill(p["BG_3"]), p["LINE_DIM"]);
                Box(tx + tile / 2 - 8, ty + tile / 2 - 8, tx + tile / 2 + 8, ty + tile / 2 + 8, Fill(marks[i - 1]));
            }
        }

        // ---- the taskbar
        const double top = SheetHeight - 32;
        Box(0, top, wide, SheetHeight, Fill(p["BG_1"]));
        Box(0, top, wide, top + 2, Across(accent, end));
        if (Emblem is { } emblem) Picture(emblem, 20, top + 17, s);
        else on.DrawEllipse(Fill(accent), new Pen(Fill(p["GREEN_HI"]), 0.8), new Point(20, top + 17), 10, 10);
        for (int i = 0; i < Math.Max(4, Math.Min(TaskIcons.Count, 8)); i++)
        {
            double ax = 44 + i * 30;
            if (i < TaskIcons.Count) Picture(TaskIcons[i], ax + 9, top + 17, s);
            else Box(ax, top + 8, ax + 18, top + 26, Fill(p[i > 0 ? "BG_3" : "BG_4"]), line);
            if (i == 0) Box(ax + 2, top + 29, ax + 16, top + 31, Fill(accent));
        }
        Words(wide - 10, top + 11, "14:05", text, 8, side: 1);
        Words(wide - 10, top + 23, "29/12/2026", text2, 8, side: 1);
    }
}
