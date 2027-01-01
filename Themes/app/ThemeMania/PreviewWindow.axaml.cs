using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media.Imaging;
using Avalonia.Threading;

namespace ThemeMania;

/// <summary>
/// Preview…: how a built theme looks, on a drawn desktop with its own backdrop (playing, when the video and ffmpeg are here),
/// Start button, icons and pointer. Nothing on the PC changes. Closes with true when "Apply this theme" was pressed.
/// </summary>
public partial class PreviewWindow : ManiaWindow
{
    /// <summary>How much of the backdrop plays, and how smoothly (as ThemePreview extracts it).</summary>
    private const int Seconds = 12, FramesASecond = 12;

    private readonly IEngine _engine;
    private readonly ThemeInfo _theme;
    private readonly CancellationTokenSource _closed = new();
    private readonly string _folder = Directory.CreateTempSubdirectory("tm_preview_").FullName;
    private readonly DispatcherTimer _play = new() { Interval = TimeSpan.FromSeconds(1.0 / FramesASecond) };
    private IReadOnlyList<string> _frames = [];
    private int _frame;

    public PreviewWindow(IEngine engine, ThemeInfo theme, bool canApply)
    {
        (_engine, _theme) = (engine, theme);
        InitializeComponent();
        Title = "Preview: " + theme.Name;
        NameText.Text = theme.Name;
        AuthorText.Text = theme.Author.Length > 0 ? "by " + theme.Author : "";
        Intro.Text = $"This is a picture of how {theme.Name} looks. Nothing on this PC changes unless you apply it.";
        Mock.WindowTitle = theme.Name;
        ApplyButton.IsEnabled = canApply;
        SetSize(832, 468);
        _play.Tick += (_, _) => NextFrame();
        Opened += (_, _) =>
        {
            // Two thirds of the size on a screen under 900 high.
            if (Screens.ScreenFromWindow(this) is { } screen && screen.Bounds.Height / screen.Scaling < 900) SetSize(704, 396);
            CloseButton.Focus();
            Load().Watch();
        };
        Closed += (_, _) =>
        {
            _play.Stop();
            _closed.Cancel();
            try { Directory.Delete(_folder, recursive: true); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        };
    }

    private void SetSize(double width, double height)
    {
        (Mock.Width, Mock.Height) = (width, height);
        Intro.MaxWidth = Note.MaxWidth = width;
    }

    private async Task Load()
    {
        JsonObject got;
        var size = new Size(Mock.Width * RenderScaling, Mock.Height * RenderScaling);
        try
        {
            got = (await _engine.Ask("preview", new { slug = _theme.Slug, sizes = MockSizes.For(size), @out = _folder }, cancel: _closed.Token))!.AsObject();
        }
        catch (OperationCanceledException) { return; }
        catch (EngineException e)
        {
            Note.Say($"The theme's files could not be read ({e.Message}).", "Warn");
            return;
        }
        if (_closed.IsCancellationRequested) return;

        var files = got["files"]!.AsObject();
        var parts = got["parts"]!.AsObject();
        Mock.Emblem = Ui.Picture(files["emblem"]?.GetValue<string>());
        Mock.Pointer = Ui.Picture(files["pointer"]?.GetValue<string>());
        Mock.TaskIcons = files["task"]!.AsArray().Select(f => Ui.Picture(f!.GetValue<string>())).OfType<Bitmap>().ToList();
        Mock.DeskIcons = files["desk"]!.AsArray().Select(d => (Picture: Ui.Picture(d![0]!.GetValue<string>()), Label: d[1]!.GetValue<string>()))
            .Where(d => d.Picture != null).Select(d => (d.Picture!, d.Label)).ToList();
        Mock.Show(new Palette(got["palette"]!.AsObject()));
        Mock.ShowBackdrop(Ui.Picture(files["backdrop"]?.GetValue<string>()));
        Strip(CursorStrip, NoCursors, files["cursor_strip"], "The picture of this theme's cursors is not on this PC.");
        Strip(IconStrip, NoIcons, files["icon_strip"], "This theme's icons are not on this PC.");

        var missing = parts["missing"]!.AsArray().Select(m => m!.GetValue<string>()).Where(m => m is not ("its cursors" or "its icons")).ToList();
        var also = missing.Count == 0 ? "" : $" Not shown, because the file is not on this PC: {string.Join(" and ", missing)} (a plain one stands in).";
        var video = parts["video"]?.GetValue<string>();
        bool ffmpeg = got["ffmpeg"]!.GetValue<bool>();
        if (string.IsNullOrEmpty(video) || !ffmpeg)
        {
            var megabytes = parts["video_mb"]?.ToString() is { Length: > 0 } mb && mb != "0" ? $"{mb} MB; " : "";
            Note.Text = (!string.IsNullOrEmpty(video)
                ? "The backdrop moves. Showing that here needs ffmpeg, a free video program that is not on this PC, so this is a still picture of it."
                : parts["still"] != null ? $"The backdrop video has not been downloaded yet ({megabytes}it downloads when the theme is applied), so this is a still picture of it."
                : $"The backdrop has not been downloaded yet ({megabytes}it downloads when the theme is applied), so the theme's colours stand in for it.") + also;
            return;
        }
        Note.Text = "Getting the backdrop ready to play…";
        try
        {
            var frames = await _engine.Ask("preview_frames", new { video, size = new[] { (int)size.Width, (int)size.Height } }, cancel: _closed.Token);
            if (_closed.IsCancellationRequested) return;
            _frames = frames!.AsArray().Select(f => f!.GetValue<string>()).ToList();
            Note.Text = $"The backdrop is playing: its first {Seconds} seconds, over and over." + also;
            _play.Start();
        }
        catch (OperationCanceledException) { }
        catch (EngineException e)
        {
            Log.Write("preview: " + e.Message);
            Note.Text = "The backdrop could not be played here, so this is a still picture of it." + also;
        }
    }

    private static void Strip(Image picture, TextBlock instead, JsonNode? file, string words)
    {
        picture.Source = Ui.Picture(file?.GetValue<string>());
        picture.IsVisible = picture.Source != null;
        instead.Say(picture.Source == null ? words : "");
    }

    private void NextFrame()
    {
        if (_frames.Count == 0 || Ui.Picture(_frames[_frame++ % _frames.Count]) is not { } picture) return;
        var before = Mock.Backdrop;
        Mock.ShowBackdrop(picture);
        Dispatcher.UIThread.Post(() => before?.Dispose(), DispatcherPriority.Background);       // once the new one has been drawn
    }

    private void Apply_Click(object? sender, RoutedEventArgs e) => Close(true);

    private void Close_Click(object? sender, RoutedEventArgs e) => Close(false);
}
