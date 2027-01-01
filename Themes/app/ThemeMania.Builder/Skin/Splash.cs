using ThemeMania.Builder.Art;
using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Skin;

/// <summary>
/// The panel WindowBlinds shows while it applies the skin: the theme's backdrop, blurred and darkened, with its emblem, its name
/// and "Applying theme…", on a soft shadow.
/// </summary>
internal static class Splash
{
    /// <param name="k">1 for 100%, 2 for 200%</param>
    public static Layer Draw(Palette p, string build, int k)
    {
        int width = 600 * k, height = 340 * k, margin = 18 * k, corner = 18 * k;
        var shadow = new Mask(width + 2 * margin, height + 2 * margin);
        shadow.Pen().RoundedRectangle(margin, margin + 4 * k, margin + width, margin + height + 4 * k, corner, new(150, 150, 150, 255));
        var picture = new Layer(shadow.Width, shadow.Height).WithAlpha(shadow.Blur(8 * k));

        var panel = Ground(p, build, width, height, k, corner);
        var emblem = new Canvas(130, 130, k, p.GradientSharp);
        new Emblems(p).Draw(emblem, 65, 65, 40, ButtonState.Normal, 5);
        emblem.Glow(p.Green.With(110), 9);
        panel.Lay(emblem.Done(), (width - 130 * k) / 2, 34 * k);

        WriteName(p, panel, k);
        using (var small = new Words("segoeui.ttf", 17 * k))
        {
            const string Message = "Applying theme\u2026";
            small.Write(panel, Message, (width - small.Width(Message)) / 2, 268 * k + small.Above, p.UiText.With(235));
        }

        var outline = new Mask(width, height);
        outline.Pen().RoundedRectangle(0, 0, width - 1, height - 1, corner, null, Rgba.White, Math.Max(1, (int)Math.Round(1.5 * k)));
        panel.Lay(new Layer(width, height).Paste(Layer.Make(width, height, (x, _) => Rgb.Mix(p.Green, p.GradEnd, x / (width - 1.0)).With(255)), mask: outline));
        return picture.Lay(panel, margin, margin);
    }

    private static Layer Ground(Palette p, string build, int width, int height, int k, int corner)
    {
        string still = Output.Backdrop(build, p.BackdropStill);
        var ground = new Layer(width, height, p.Bg1.With(255));
        if (File.Exists(still))
        {
            var backdrop = Layer.Load(still);
            backdrop = backdrop.WithAlpha(new Mask(backdrop.Width, backdrop.Height).With(_ => 255));
            double scale = Math.Max((double)width / backdrop.Width, (double)height / backdrop.Height);
            backdrop = backdrop.Resize((int)Math.Round(backdrop.Width * scale), (int)Math.Round(backdrop.Height * scale));
            int left = (backdrop.Width - width) / 2, top = (backdrop.Height - height) / 2;
            ground = backdrop.Crop(left, top, left + width, top + height).Blur(3 * k);
        }
        for (int i = 0; i < ground.Bytes.Length; i += 4)                       // halfway to the darkest colour
        {
            var c = p.Bg0;
            static byte Half(int a, int b) => (byte)(a + 0.5f * (b - a));
            (ground.Bytes[i], ground.Bytes[i + 1], ground.Bytes[i + 2]) = (Half(ground.Bytes[i], c.R), Half(ground.Bytes[i + 1], c.G), Half(ground.Bytes[i + 2], c.B));
        }
        ground.Paste(new Layer(width, height, p.Bg0.With(255)), mask: Mask.Down.Resize(width, height).With(v => (int)(v * 0.55)));      // and darker towards the words
        var shape = new Mask(width, height);
        shape.Pen().RoundedRectangle(0, 0, width - 1, height - 1, corner, Rgba.White);
        return new Layer(width, height).Paste(ground, mask: shape);
    }

    /// <summary>The theme's name in large letters that run through the signature gradient, with a soft glow, and a thin line under it.</summary>
    private static void WriteName(Palette p, Layer panel, int k)
    {
        using var big = new Words("bahnschrift.ttf", 54 * k);
        string[] letters = [.. p.Wordmark.EnumerateRunes().Select(r => r.ToString())];
        int gap = 10 * k;
        double[] widths = [.. letters.Select(big.Width)];
        double total = widths.Sum() + gap * (letters.Length - 1), x = (panel.Width - total) / 2, left = x, right = (panel.Width + total) / 2;
        var name = new Layer(panel.Width, panel.Height);
        for (int i = 0; i < letters.Length; i++)
        {
            big.Write(name, letters[i], x, 178 * k + big.Above, Rgb.Mix(p.GreenHi, p.GradEndHi, i / (double)Math.Max(1, letters.Length - 1)).With(255));
            x += widths[i] + gap;
        }
        panel.Lay(name.Blur(10 * k)).Lay(name);
        for (int at = (int)left; at < (int)right; at++)
            panel.Pen().Line([(at, 252 * k), (at, 252 * k + k)], Rgb.Mix(p.Green, p.GradEnd, (at - left) / Math.Max(1, right - left)).With(255));
    }
}
