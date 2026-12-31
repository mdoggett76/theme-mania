using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Input.Platform;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Markup.Xaml.MarkupExtensions;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;

namespace ThemeMania;

public static class Ui
{
    public static void UseResource(this StyledElement element, AvaloniaProperty property, string key) =>
        element[!property] = new DynamicResourceExtension(key);

    /// <summary>Lets a task run on by itself. If it fails, that is reported like any other error rather than lost.</summary>
    public static async void Watch(this Task task)
    {
        try { await task; }
        catch (OperationCanceledException) { }
    }

    /// <summary>Puts words in a line of text, in the colour named: "Muted", "Ink", "Good", "Warn" or "Bad".</summary>
    public static void Say(this TextBlock line, string words, string colour = "Muted")
    {
        line.Text = words;
        line.UseResource(TextBlock.ForegroundProperty, colour);
        line.IsVisible = words.Length > 0;
    }

    public static TextBlock Text(string words, string classes = "", string? colour = null)
    {
        var block = new TextBlock { Text = words, TextWrapping = TextWrapping.Wrap };
        foreach (var name in classes.Split(' ', StringSplitOptions.RemoveEmptyEntries)) block.Classes.Add(name);
        if (colour != null) block.UseResource(TextBlock.ForegroundProperty, colour);
        return block;
    }

    /// <summary>A button that copies words, and the line beside it that says so.</summary>
    public static Button CopyButton(string label, Func<string> words, out TextBlock said)
    {
        var line = Text("", "hint");
        (line.VerticalAlignment, line.IsVisible) = (VerticalAlignment.Center, false);
        var button = new Button { Content = label };
        button.Click += async (_, _) =>
        {
            if (TopLevel.GetTopLevel(button)?.Clipboard is not { } clipboard) return;
            await clipboard.SetTextAsync(words());
            line.Say("Copied.", "Good");
        };
        said = line;
        return button;
    }

    /// <summary>A picture from a file, read whole so that the file is not held; null when it can't be read.</summary>
    public static Bitmap? Picture(string? path)
    {
        if (path == null) return null;
        try
        {
            using var file = File.OpenRead(path);
            return new Bitmap(file);
        }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException or InvalidOperationException) { return null; }
    }

    /// <summary>A picture no larger than it is shown: the backdrops are 2560 pixels across.</summary>
    public static Bitmap? Picture(string? path, int width)
    {
        if (path == null) return null;
        try
        {
            using var file = File.OpenRead(path);
            return Bitmap.DecodeToWidth(file, width);
        }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException or InvalidOperationException) { return null; }
    }
}

/// <summary>A window whose title bar follows the theme. Escape closes all but the main one.</summary>
public class ManiaWindow : Window
{
    public ManiaWindow()
    {
        Opened += (_, _) =>
        {
            Look.TitleBar(this);
            FitScreen();
        };
        KeyDown += (_, e) =>
        {
            if (e.Key != Key.Escape || Owner == null || e.Handled) return;
            e.Handled = true;
            Close();
        };
    }

    protected override Type StyleKeyOverride => typeof(Window);

    /// <summary>A screen too low for the window gets a lower window.</summary>
    private void FitScreen()
    {
        if (Screens.ScreenFromWindow(this) is not { } screen || SizeToContent != SizeToContent.Manual) return;
        double width = screen.WorkingArea.Width / screen.Scaling - 20, height = screen.WorkingArea.Height / screen.Scaling - 50;
        if (width < 300 || height < 300 || (Width <= width && Height <= height)) return;
        (MinWidth, MinHeight) = (Math.Min(MinWidth, width), Math.Min(MinHeight, height));
        (Width, Height) = (Math.Min(Width, width), Math.Min(Height, height));
        Position = new PixelPoint(screen.WorkingArea.X + (int)((width + 20 - Width) / 2 * screen.Scaling), screen.WorkingArea.Y + 10);
    }
}

/// <summary>Messages, questions and the choosing of files. The tests stand in for it.</summary>
public class Dialogs
{
    /// <summary>A message with an OK button.</summary>
    public virtual Task Tell(Window owner, string text, bool warning = false) => new MessageWindow("Theme Mania", text, warning, null).ShowDialog(owner);

    /// <summary>A yes or no question. Closing it is a no.</summary>
    public virtual async Task<bool> Ask(Window owner, string title, string text, bool safeIsNo = false) =>
        await new MessageWindow(title, text, safeIsNo, safeIsNo ? "No" : "Yes").ShowDialog<bool?>(owner) == true;

    public virtual async Task<string?> Open(Window owner, string title, string kind, IEnumerable<string> endings)
    {
        var files = await owner.StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = title, FileTypeFilter = [new FilePickerFileType(kind) { Patterns = endings.Select(e => "*" + e).ToList() }, FilePickerFileTypes.All],
        });
        return files.Count > 0 ? files[0].TryGetLocalPath() : null;
    }

    public virtual async Task<string?> Save(Window owner, string title, string name, string kind, string ending)
    {
        var file = await owner.StorageProvider.SaveFilePickerAsync(new FilePickerSaveOptions
        {
            Title = title, SuggestedFileName = name, DefaultExtension = ending.TrimStart('.'), ShowOverwritePrompt = true,
            FileTypeChoices = [new FilePickerFileType(kind) { Patterns = ["*" + ending] }],
        });
        return file?.TryGetLocalPath();
    }
}

/// <summary>A message or a question in the app's own look.</summary>
public sealed class MessageWindow : ManiaWindow
{
    /// <param name="standard">For a question, the answer Enter gives ("Yes" or "No"); null for a message.</param>
    public MessageWindow(string title, string text, bool warning, string? standard)
    {
        Title = title;
        SizeToContent = SizeToContent.WidthAndHeight;
        (MinWidth, MaxWidth, MaxHeight) = (340, 600, 720);
        (CanResize, ShowInTaskbar) = (false, false);
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var sign = new TextBlock { Text = warning ? "▲" : standard != null ? "?" : "i", FontSize = 24, FontWeight = FontWeight.Bold, Width = 40 };
        sign.UseResource(TextBlock.ForegroundProperty, warning ? "Warn" : "Accent");
        DockPanel.SetDock(sign, Dock.Left);
        var words = new SelectableTextBlock { Text = text, TextWrapping = TextWrapping.Wrap, LineHeight = 19, Margin = new Thickness(0, 5, 0, 0) };
        words.UseResource(SelectableTextBlock.SelectionBrushProperty, "SelectionBg");
        var top = new DockPanel { Margin = new Thickness(24, 20), Children = { sign, new ScrollViewer { Content = words } } };

        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Spacing = 8 };
        foreach (var label in standard == null ? ["OK"] : new[] { "Yes", "No" })
        {
            bool usual = standard == null || label == standard;
            var button = new Button { Content = label, MinWidth = 84, IsDefault = usual, IsCancel = label != "Yes" };
            if (usual)
            {
                button.Classes.Add("primary");
                Opened += (_, _) => button.Focus(NavigationMethod.Tab);
            }
            button.Click += (_, _) => Close(label == "Yes");
            row.Children.Add(button);
        }
        var bar = new Border { Child = row, Padding = new Thickness(20, 12), BorderThickness = new Thickness(0, 1, 0, 0) };
        bar.UseResource(Border.BackgroundProperty, "Surface");
        bar.UseResource(Border.BorderBrushProperty, "Line");
        DockPanel.SetDock(bar, Dock.Bottom);
        Content = new DockPanel { Children = { bar, top } };
    }
}
