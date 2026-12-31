using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Layout;

namespace ThemeMania;

/// <summary>What an Apply ended with, in plain words, and any steps left to do by hand in a box they can be copied from.</summary>
public sealed class ResultWindow : ManiaWindow
{
    /// <param name="missed">Files that could not be downloaded.</param>
    /// <param name="labels">The names the main window's list gives the parts, so that this uses the same words.</param>
    public ResultWindow(string theme, bool ok, RunResult result, IReadOnlyList<string> missed, IReadOnlyDictionary<string, string> labels)
    {
        Title = "Theme Mania";
        (Width, MinWidth, MaxHeight, SizeToContent) = (700, 560, 860, SizeToContent.Height);
        (CanResize, ShowInTaskbar, WindowStartupLocation) = (false, false, WindowStartupLocation.CenterOwner);
        string Name(string part) => labels.GetValueOrDefault(part, part);
        string Said(IReadOnlyList<string> parts) => string.Join(", ", parts.Select(Name));

        var (words, good) = result.Headline(theme, ok, missed);
        var body = new StackPanel { Spacing = 8, Margin = new Thickness(24, 18, 24, 0) };
        void Heading(string text)
        {
            var heading = Ui.Text(text, "head");
            heading.Margin = new Thickness(0, 8, 0, 0);
            body.Children.Add(heading);
        }
        body.Children.Add(Ui.Text(words, "title", good ? null : "Warn"));
        if (result.Failed.Count > 0) body.Children.Add(Ui.Text($"Did not work: {Said(result.Failed)}.", colour: "Warn"));
        if (missed.Count > 0)
            body.Children.Add(Ui.Text($"Could not download: {string.Join("; ", missed)}. Check the internet connection, then tick just those items and Apply again.", colour: "Warn"));
        if (result.Done.Count > 0) body.Children.Add(Ui.Text($"Done: {Said(result.Done)}."));
        if (result.Skipped.Count > 0) body.Children.Add(Ui.Text($"Left out: {Said(result.Skipped)}.", "dim"));
        if (result.PromptBlocked.Length > 0)                 // the same explanation the main window gives before an Apply
        {
            Heading("The coloured prompt line");
            body.Children.Add(PromptHelp.Explanation(result.PromptBlocked, afterApply: true));
        }

        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(24, 12, 24, 16) };
        if (result.Steps.Count > 0)
        {
            Heading("To finish by hand");
            var names = result.ByHand.Select(Name).ToList();
            var both = names.Count < 2 ? string.Concat(names) : $"{string.Join(", ", names.SkipLast(1))} and {names[^1]}";
            body.Children.Add(Ui.Text(names.Count == 0 ? "Nothing went wrong: these are the steps only you can do."
                : $"{both} only take{(names.Count == 1 ? "s" : "")} a theme from inside the program. Nothing went wrong: the files are ready, and these are the steps.", "dim"));
            var steps = new TextBox { Text = result.StepsText, IsReadOnly = true, AcceptsReturn = true, TextWrapping = Avalonia.Media.TextWrapping.Wrap, MaxHeight = 300 };
            AutomationProperties.SetName(steps, "To finish by hand");
            body.Children.Add(steps);
            var copy = Ui.CopyButton("Copy the steps", () => result.StepsText, out var copied);
            buttons.Children.Add(copied);
            buttons.Children.Add(copy);
        }
        body.Children.Add(Ui.Text("The full details are in the log in the main window.", "hint"));
        var close = new Button { Classes = { "primary" }, Content = "OK", MinWidth = 84, IsDefault = true };
        close.Click += (_, _) => Close();
        Opened += (_, _) => close.Focus();
        buttons.Children.Add(close);
        DockPanel.SetDock(buttons, Dock.Bottom);
        Content = new DockPanel { Children = { buttons, new ScrollViewer { Content = body } } };
    }
}
