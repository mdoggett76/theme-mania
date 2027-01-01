using static ThemeMania.Builder.Rgb;

namespace ThemeMania.Builder;

/// <summary>
/// Colours the browser and editor themes share (Firefox, VS Code, Notepad++), worked out from the theme's palette: the
/// window surfaces, and a syntax palette for code built from the theme's accents. engine\app_colors.py works out the same
/// for the Chrome theme, which is still Python: change both together.
///
/// Rules: code text needs 4.5:1 on the editor background (comments 4:1); a colour that is too dark is lifted towards white
/// just enough. Two kinds of code word must not look the same: when an accent is too close to one already used (or to plain
/// text), the next candidate is taken, first the theme's other accents, then its terminal colours.
/// </summary>
public sealed class AppColours
{
    private const double MinApart = 95;

    private readonly Palette _p;

    /// <summary>The theme's Windows Terminal colours.</summary>
    public OrderedDictionary<string, Rgb> Terminal { get; } = [];

    /// <summary>Code colours by role: "keyword", "string", "comment" and so on.</summary>
    public OrderedDictionary<string, Rgb> Syntax { get; } = [];

    /// <summary>Behind selected code: the skin's selection colour, kept dark enough that every code colour still reads on it.</summary>
    public Rgb Selection { get; }

    /// <summary>The line the caret is on.</summary>
    public Rgb LineBg => Mix(_p.Bg0, _p.Bg2, 0.6);

    /// <summary>Focus rings, the caret, active marks.</summary>
    public Rgb Accent => Lift(_p.Green, _p.Bg0, 3.0);

    public Rgb AccentText => Contrast(_p.TextOnGreen, _p.Green) >= 4.5 ? _p.TextOnGreen
        : new[] { Black, White }.MaxBy(c => Contrast(c, _p.Green));

    /// <summary>Text on the selected row of a list (the skin's selection colour as a solid background).</summary>
    public Rgb SelText => new[] { _p.Text, _p.TextOnGreen }.MaxBy(c => Contrast(c, _p.SkinSelection));

    /// <summary>Secondary text on panels.</summary>
    public Rgb Dim => Lift(_p.Text2, _p.Bg1);

    public Rgb Link => Lift(Apart(_p.GreenHi, _p.UiText) >= 60 ? _p.GreenHi : _p.GradEndHi, _p.Bg0);

    public AppColours(Palette p)
    {
        _p = p;
        foreach (var (name, colour) in p.Terminal) Terminal[name] = colour;
        FillSyntax();

        Selection = p.SkinSelection;
        for (double t = 0; Syntax.Values.Min(c => Contrast(c, Selection)) < 3.0 && t < 0.8;)
        {
            t += 0.05;
            Selection = Mix(p.SkinSelection, p.Bg0, t);
        }
    }

    private Rgb FromTerminal(string name, Rgb otherwise) => Terminal.TryGetValue(name, out var colour) ? colour : otherwise;

    private void FillSyntax()
    {
        Rgb editor = _p.Bg0;
        Rgb[] pool = [.. from name in new[] { "brightGreen", "brightCyan", "brightYellow", "brightPurple", "brightBlue", "brightRed",
                                              "cyan", "yellow", "purple", "blue", "green", "red" }
                         where Terminal.ContainsKey(name) select Terminal[name]];
        List<Rgb> taken = [Lift(_p.UiText, editor)];
        Rgb invalid = Lift(FromTerminal("red", new(255, 90, 104)), editor);      // errors: only a theme's own accent may look like it

        void Pick(string role, params Rgb[] first)
        {
            Rgb[] candidates = [.. first.Concat(pool).Select(c => Lift(c, editor))];
            bool Distinct(Rgb c, IEnumerable<Rgb> others) => others.All(t => Apart(c, t) >= MinApart && !SameFamily(c, t));
            int found = Array.FindIndex(candidates, c => Distinct(c, taken));
            while (found >= first.Length && !Distinct(candidates[found], [invalid]))
                found = Array.FindIndex(candidates, found + 1, c => Distinct(c, taken));
            Rgb colour;
            if (found >= 0) colour = candidates[found];
            else                                                // nothing is far enough from the rest: the one furthest away
            {
                Rgb[] rest = [.. candidates.Where(c => !SameFamily(c, invalid))];
                colour = (rest.Length > 0 ? rest : candidates).MaxBy(c => taken.Min(t => Apart(c, t)));
            }
            taken.Add(colour);
            Syntax[role] = colour;
        }

        Pick("keyword", _p.Green, _p.GradEndHi, _p.RedHi);                    // the primary accent
        Pick("number", _p.Warn);
        Pick("string", _p.GradEndHi, _p.GradEnd, _p.RedHi, _p.GreenHi);       // the other end of the gradient
        Pick("function", FromTerminal("brightBlue", _p.RedHi));
        Pick("type", FromTerminal("brightCyan", _p.GreenHi));
        Pick("constant", FromTerminal("brightPurple", _p.RedHi));
        Pick("attribute", FromTerminal("brightYellow", _p.Warn));
        Syntax["text"] = taken[0];
        Syntax["comment"] = Lift(Mix(_p.Text2, editor, 0.25), editor, 4.0);
        Syntax["punctuation"] = Lift(Mix(_p.Text2, _p.UiText, 0.35), editor);
        Syntax["tag"] = Syntax["keyword"];
        Syntax["escape"] = Lift(_p.RedHi, editor);
        Syntax["invalid"] = invalid;
        Syntax["added"] = Lift(FromTerminal("green", new(92, 214, 138)), editor);
        Syntax["removed"] = invalid;
        Syntax["changed"] = Lift(_p.Warn, editor);
    }
}
