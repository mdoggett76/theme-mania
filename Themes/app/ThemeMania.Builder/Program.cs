namespace ThemeMania.Builder;

/// <summary>
/// The steps of Build-Theme.ps1 that are C#:
///
///   ThemeManiaBuilder &lt;step&gt; &lt;theme's build folder&gt;       firefox, vscode or notepadpp
///
/// Each reads palette.json in the build folder (written by the info step) and writes its own folder beside it. The other
/// steps are still Python, in engine\; PLAN.md says what moves next.
/// </summary>
public static class Program
{
    public static IReadOnlyDictionary<string, Func<Palette, IStep>> Steps { get; } = new Dictionary<string, Func<Palette, IStep>>
    {
        ["firefox"] = p => new FirefoxTheme(p),
        ["vscode"] = p => new VsCodeTheme(p),
        ["notepadpp"] = p => new NotepadTheme(p),
    };

    public static int Main(string[] args)
    {
        if (args.Length != 2 || !Steps.TryGetValue(args[0], out var step))
        {
            Console.Error.WriteLine($"usage: ThemeManiaBuilder {string.Join("|", Steps.Keys)} <build folder of the theme>");
            return 2;
        }
        try
        {
            string build = Path.GetFullPath(args[1]);
            step(Palette.Load(Path.Combine(build, "palette.json"))).Build(build, Console.WriteLine);
            return 0;
        }
        catch (Exception e)
        {
            Console.WriteLine($"{args[0]}: {e.Message}");            // standard output: the last lines of it are what a build shows
            Console.Error.WriteLine(e);
            return 1;
        }
    }
}
