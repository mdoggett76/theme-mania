using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Input.Platform;
using Avalonia.Layout;

namespace ThemeMania;

/// <summary>
/// The coloured PowerShell prompt line and the one Windows setting it needs: the explanation, in one place.
///
/// The Windows Terminal part of a theme also gives PowerShell a prompt line in the theme's colours. That line lives in
/// PowerShell's own start-up script (its "profile"), which Windows only runs when its "execution policy" allows scripts. Where
/// it does not, Setup-Theme.ps1 leaves the prompt line out, and its -Check says so beforehand.
///
/// THE APP NEVER CHANGES THE SETTING ITSELF: it shows the command, and the user runs it or does not.
/// </summary>
public static class PromptHelp
{
    public const string Command = "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned";
    public const string RowNote = "The coloured prompt line needs one setting: see how";

    /// <param name="blocked">Where the prompt line is left out: "Windows PowerShell", "PowerShell 7" or both.</param>
    public static Control Explanation(string blocked, bool afterApply = false)
    {
        var where = blocked.Length > 0 ? blocked : "PowerShell";
        var box = new TextBox { Text = Command, IsReadOnly = true, Classes = { "mono" } };
        AutomationProperties.SetName(box, "The command");
        var copy = Ui.CopyButton("Copy", () => Command, out var copied);
        copy.Classes.Add("small");
        DockPanel.SetDock(copy, Dock.Right);
        DockPanel.SetDock(copied, Dock.Right);
        return new StackPanel
        {
            Spacing = 8,
            Children =
            {
                Ui.Text(afterApply
                    ? $"The Windows Terminal colours were applied. The coloured prompt line was left out for {where}, because one Windows setting does not allow it yet. Nothing went wrong."
                    : $"The Windows Terminal colours work as they are. The theme can also give {where} a prompt line in its colours, and that part needs one Windows setting first. Without it only the prompt line is left out."),
                Ui.Text("The setting is PowerShell's “execution policy”. The prompt line lives in PowerShell's own start-up script, and Windows does not let PowerShell run any script, even your own, until you allow it. " +
                        "The value used here, RemoteSigned, allows scripts made on this PC and still refuses unsigned scripts downloaded from the internet. It applies to your Windows account only.", "dim"),
                Ui.Text("Theme Mania does not change this for you. To allow it, open PowerShell and run this once:", "dim"),
                new DockPanel { HorizontalSpacing = 8, Children = { copy, copied, box } },
                Ui.Text(afterApply ? "Then tick Windows Terminal and press Apply again."
                    : "Then come back here and press Refresh: the note on the Windows Terminal row goes away.", "dim"),
                Ui.Text("To undo it later, run the same command with Undefined in place of RemoteSigned.", "dim"),
            },
        };
    }
}

/// <summary>The small window behind "see how" in the main window.</summary>
public sealed class PromptHelpWindow : ManiaWindow
{
    public PromptHelpWindow(string blocked)
    {
        Title = "The coloured prompt line";
        (Width, MinWidth, MaxHeight, SizeToContent) = (640, 520, 760, SizeToContent.Height);
        (CanResize, ShowInTaskbar, WindowStartupLocation) = (false, false, WindowStartupLocation.CenterOwner);
        var close = new Button { Classes = { "primary" }, Content = "Close", MinWidth = 84, IsDefault = true, HorizontalAlignment = HorizontalAlignment.Right };
        close.Click += (_, _) => Close();
        Content = new StackPanel
        {
            Margin = new Thickness(24, 18), Spacing = 12, Children = { Ui.Text("The coloured prompt line", "title"), PromptHelp.Explanation(blocked), close },
        };
    }
}
