using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Creator;

/// <summary>The worst contrast of text on the title bar and the taskbar, measured on every pixel of the artwork, with what can show through them.</summary>
public static class BarContrast
{
    private const double Needed = 4.5;

    public static bool Check(Palette p, string build, Action<string> say)
    {
        var (title, inactive, taskbar) = ("frame/titlebar_active.png", "frame/titlebar_inactive.png", "taskbar/taskbar_bottom.png");
        bool well = true;
        foreach (var (what, file, first, end, behind, text) in new[]
        {
            ("Title bar (active), title text", title, 3, 31, 0, p.Text), ("Title bar (active), secondary", title, 3, 31, 0, p.Text2), ("Title bar (inactive), title", inactive, 3, 31, 0, p.TextInactive),
            ("Taskbar over black, clock text", taskbar, 1, 48, 0, p.Text), ("Taskbar over WHITE, clock text", taskbar, 1, 48, 255, p.Text), ("Taskbar over WHITE, date text", taskbar, 1, 48, 255, p.Text2),
        })
        {
            var bar = Layer.Load(Path.Combine(build, "artwork", "100", file));
            var seen = new Layer(bar.Width, bar.Height, new(behind, behind, behind, 255)).Lay(bar);
            double worst = (from y in Enumerable.Range(first, end - first) from x in Enumerable.Range(0, seen.Width) select seen[x, y].Solid).Distinct().Min(c => Rgb.Contrast(text, c));
            well &= worst >= Needed;
            say(FormattableString.Invariant($"{what,-34} worst {worst,5:F2}:1  {(worst >= Needed ? "PASS" : "FAIL")}"));
        }
        return well;
    }
}
