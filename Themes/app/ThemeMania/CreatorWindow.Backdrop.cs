using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Interactivity;
using Avalonia.Media.Imaging;
using Avalonia.Threading;

namespace ThemeMania;

public enum BackdropKind { Video, Picture, Motion, Ai }

/// <summary>The backdrop: a video, a picture, a picture with motion, or one the AI paints, with a preview of it.</summary>
public partial class CreatorWindow
{
    private const string NoFfmpeg = "Making the backdrop needs ffmpeg, a free video program, and it was not found on this PC. The theme cannot be built until it is here.";

    private static string EffectLabel(string effect) => effect switch
    {
        "drift" => "Slow drift", "clouds" => "Passing clouds", "twinkle" => "Twinkling lights", "shimmer" => "Shimmer (water or heat)",
        _ => char.ToUpperInvariant(effect[0]) + effect[1..],
    };

    private readonly DispatcherTimer _soon = new() { Interval = TimeSpan.FromMilliseconds(180) };
    private string _video = "", _picture = "", _painted = "", _videoFrame = "";
    private string _writtenPrompt = "";           // the description as written for the user, to know whether they changed it
    private bool _painting, _canPaint, _hasFfmpeg;
    private long _ffmpegDownload;
    private int _preview;                         // counts the previews asked for: only the last is shown
    private CancellationTokenSource? _playing;

    private BackdropKind Kind => VideoKind.IsChecked == true ? BackdropKind.Video : MotionKind.IsChecked == true ? BackdropKind.Motion
        : AiKind.IsChecked == true ? BackdropKind.Ai : BackdropKind.Picture;

    private bool HasMotion => Kind == BackdropKind.Motion || (Kind == BackdropKind.Ai && AiMotionCheck.IsChecked == true);

    private string CurrentPicture => Kind switch { BackdropKind.Ai => _painted, BackdropKind.Video => "", _ => _picture };

    private List<string> ChosenEffects => Effects.Children.OfType<CheckBox>().Where(c => c.IsChecked == true).Select(c => (string)c.Tag!).ToList();

    private int LoopSeconds => (int)Math.Clamp(SecondsBox.Value ?? 20, 4, 60);

    private double Strength => Math.Round(StrengthSlider.Value, 2);

    private void Choose(BackdropKind kind) =>
        (kind switch { BackdropKind.Video => VideoKind, BackdropKind.Motion => MotionKind, BackdropKind.Ai => AiKind, _ => PictureKind }).IsChecked = true;

    private void LoadBackdrop(JsonObject backdrop, string source)
    {
        if (backdrop["kind"]?.GetValue<string>() == "video")
        {
            Choose(BackdropKind.Video);
            _video = source;
            if (source.Length > 0) VideoNote.Say("The theme's own video", "Ink");
            return;
        }
        var effects = backdrop["effects"]!.AsArray().Select(e => e!.GetValue<string>()).ToList();
        Choose(effects.Count > 0 ? BackdropKind.Motion : BackdropKind.Picture);
        foreach (var tick in Effects.Children.OfType<CheckBox>()) tick.IsChecked = effects.Contains((string)tick.Tag!);
        if (backdrop["strength"] is JsonValue s && s.TryGetValue(out double strength)) StrengthSlider.Value = Math.Clamp(strength, 0.1, 1);
        if (backdrop["seconds"] is JsonValue t && t.TryGetValue(out double seconds)) SecondsBox.Value = (decimal)Math.Clamp(Math.Truncate(seconds), 4, 60);
        _picture = source;
        if (source.Length > 0) PictureNote.Say("The theme's own picture", "Ink");
    }

    private async Task EnterBackdrop()
    {
        KindChanged();
        await RefreshPainter();
        await RefreshFfmpeg();
        await WritePrompt(always: false);
        PreviewSoon();
    }

    // ====================================================================== the choices
    private void Kind_Changed(object? sender, RoutedEventArgs e)
    {
        if (_ready && (sender as RadioButton)?.IsChecked == true) KindChanged();
    }

    private void AiMotion_Click(object? sender, RoutedEventArgs e) => KindChanged();

    private void KindChanged()
    {
        var kind = Kind;
        VideoPart.IsVisible = kind == BackdropKind.Video;
        PicturePart.IsVisible = kind is BackdropKind.Picture or BackdropKind.Motion;
        AiPart.IsVisible = kind == BackdropKind.Ai;
        MotionPart.IsVisible = HasMotion;
        StopPlaying();
        Status.Say("");
        UseColoursNote.Say("");
        UseColoursButton.Content = kind == BackdropKind.Video ? "Use the video's colours" : "Use the picture's colours";
        UpdateButtons();
        PreviewSoon();
    }

    private void Strength_ValueChanged(object? sender, RangeBaseValueChangedEventArgs e) => MotionChanged();

    private void Seconds_ValueChanged(object? sender, NumericUpDownValueChangedEventArgs e) => MotionChanged();

    private void MotionChanged()
    {
        if (!_ready) return;
        Status.Say("");
        bool playing = _playing != null;
        if (playing) StopPlaying();
        UpdateButtons();
        if (playing && PlayButton.IsEnabled) Play().Watch();
        else PreviewSoon();
    }

    private void UpdateButtons()
    {
        PlayButton.IsEnabled = HasMotion && CurrentPicture.Length > 0 && ChosenEffects.Count > 0;
        UseColoursButton.IsEnabled = Kind == BackdropKind.Video ? _videoFrame.Length > 0 : CurrentPicture.Length > 0;
        PaintButton.Content = _painted.Length > 0 ? "Paint again" : "Paint it";
        PaintButton.IsEnabled = !_painting && _canPaint;
    }

    private async void Video_Click(object? sender, RoutedEventArgs e)
    {
        if (await _dialogs.Open(this, "Choose a video", "Videos", _videoTypes) is not { } path) return;
        if (!_videoTypes.Contains(Path.GetExtension(path).ToLowerInvariant()))
        {
            VideoNote.Say($"That is not a video file Theme Mania can use ({string.Join(", ", _videoTypes)}).", "Warn");
            return;
        }
        (_video, _videoFrame) = (path, "");
        Status.Say("");
        VideoNote.Say(Path.GetFileName(path), "Ink");
        UpdateButtons();
        PreviewSoon();
    }

    private async void Picture_Click(object? sender, RoutedEventArgs e)
    {
        if (await _dialogs.Open(this, "Choose a picture", "Pictures", _pictureTypes) is not { } path) return;
        if (!_pictureTypes.Contains(Path.GetExtension(path).ToLowerInvariant()))
        {
            PictureNote.Say($"That is not a picture file Theme Mania can use ({string.Join(", ", _pictureTypes)}).", "Warn");
            return;
        }
        Status.Say("");
        await SetPicture(path);
        UpdateButtons();
        PreviewSoon();
    }

    private async Task SetPicture(string path)
    {
        _picture = path;
        var words = Path.GetFileName(path);
        try
        {
            var size = (await _engine.Ask("picture_size", new { path }))!;
            int width = size[0]!.GetValue<int>(), height = size[1]!.GetValue<int>();
            words += $" ({width} × {height})";
            if (width < 2560 || height < 1440) words += ". It is smaller than 2560 × 1440, so it will be enlarged and may look a little soft.";
        }
        catch (EngineException e) { Log.Write("picture: " + e.Message); }
        if (_picture == path) PictureNote.Say(words, "Ink");
    }

    // ====================================================================== a picture painted by the AI
    /// <summary>It is offered only when the chosen engine is OpenAI or Google Gemini.</summary>
    private async Task RefreshPainter()
    {
        try
        {
            var state = (await _engine.Ask("ai_state"))!;
            _canPaint = state["can_paint"]!.GetValue<bool>();
            if (_canPaint)
            {
                var painter = state["painter"]!.GetValue<string>();
                CostNote.Text = $"Painted by {painter} ({state["image_model"]!.GetValue<string>()}), asked for {state["image_size"]!.GetValue<string>().Replace("x", " × ")}. " +
                                $"Each picture, and each Paint again, is paid for from your account with {painter}.";
                _aiName = painter;
            }
        }
        catch (EngineException e)
        {
            Log.Write("painter: " + e.Message);
            _canPaint = false;
        }
        AiKind.IsEnabled = _canPaint;
        PainterNote.IsVisible = !_canPaint;
        if (!_canPaint && Kind == BackdropKind.Ai)                // the engine was changed: a picture already painted is kept
        {
            bool moving = AiMotionCheck.IsChecked == true && _painted.Length > 0;
            if (_painted.Length > 0) await SetPicture(_painted);
            Choose(moving ? BackdropKind.Motion : BackdropKind.Picture);
        }
        UpdateButtons();
    }

    /// <summary>Writes what to paint from the theme's description and colours, unless the user has typed their own.</summary>
    private async Task WritePrompt(bool always)
    {
        var now = PromptBox.Text?.Trim() ?? "";
        if (!always && now.Length > 0 && now != _writtenPrompt) return;
        try
        {
            _writtenPrompt = (await _engine.Ask("wallpaper_prompt", new JsonObject
                { ["description"] = Description, ["seeds"] = _seeds.DeepClone(), ["name"] = NameBox.Text ?? "" }))!.GetValue<string>();
            PromptBox.Text = _writtenPrompt;
        }
        catch (EngineException e) { PaintStatus.Say(e.Words, "Warn"); }
    }

    private void Reprompt_Click(object? sender, RoutedEventArgs e) => WritePrompt(always: true).Watch();

    private async void Paint_Click(object? sender, RoutedEventArgs e)
    {
        if (_painting || !_canPaint) return;
        var prompt = Words(PromptBox);
        if (prompt.Length == 0)
        {
            PaintStatus.Say("Say what to paint first.", "Warn");
            return;
        }
        _painting = true;
        StopPlaying();
        UpdateButtons();
        PaintBar.IsVisible = true;
        PaintStatus.Say($"{_aiName} is painting. This usually takes between half a minute and two minutes…");
        try
        {
            var got = (await _engine.Ask("paint", new { prompt, name = NameBox.Text ?? "" }))!;
            _painted = got["path"]!.GetValue<string>();
            PaintStatus.Say($"Painted at {got["width"]} × {got["height"]}." +
                (got["enlarged"]!.GetValue<bool>() ? " That is smaller than the backdrop, so it was enlarged to 2560 × 1440 and may look a little soft." : "") +
                " Not right? Change the words and press Paint again. It is used like a picture of your own, with or without motion.", "Good");
            Status.Say("");
        }
        catch (EngineException problem) { PaintStatus.Say(problem.Words, "Warn"); }
        _painting = false;
        PaintBar.IsVisible = false;
        UpdateButtons();
        PreviewSoon();
    }

    // ====================================================================== ffmpeg
    private async Task RefreshFfmpeg()
    {
        try
        {
            var state = (await _engine.Ask("ffmpeg"))!;
            _hasFfmpeg = !string.IsNullOrEmpty(state["path"]?.GetValue<string>());
            _ffmpegDownload = state["download"]!.GetValue<long>();
        }
        catch (EngineException e) { Log.Write("ffmpeg: " + e.Message); }
        FfmpegPart.IsVisible = !_hasFfmpeg;
        FfmpegNote.Text = NoFfmpeg + (_ffmpegDownload > 0 ? " Theme Mania can download it for you."
            : " Install it yourself (for example, type “winget install ffmpeg” in a PowerShell window), then press Check again.");
        FfmpegButton.Content = _ffmpegDownload > 0 ? $"Download ffmpeg ({_ffmpegDownload / 1e6:0} MB)" : "Check again";
    }

    private async void Ffmpeg_Click(object? sender, RoutedEventArgs e)
    {
        FfmpegButton.IsEnabled = false;
        try
        {
            if (_ffmpegDownload > 0)
            {
                await _engine.Ask("get_ffmpeg", null, (_, p) =>
                    Status.Say($"Downloading ffmpeg… {p["done"]!.GetValue<double>() / 1e6:0} of {p["total"]!.GetValue<double>() / 1e6:0} MB"));
                await RefreshFfmpeg();
                Status.Say("ffmpeg has been downloaded.", "Good");
            }
            else
            {
                await RefreshFfmpeg();
                Status.Say(_hasFfmpeg ? "ffmpeg was found." : "ffmpeg still was not found.", _hasFfmpeg ? "Good" : "Warn");
            }
            if (_hasFfmpeg) PreviewSoon();
        }
        catch (EngineException problem)
        {
            Status.Say(problem.IsPlain ? problem.Message : $"ffmpeg could not be downloaded ({problem.Message}). Check the internet connection and try again.", "Warn");
        }
        FfmpegButton.IsEnabled = true;
    }

    // ====================================================================== the preview
    private void PreviewSoon()
    {
        _soon.Stop();
        _soon.Tick -= Preview_Tick;
        _soon.Tick += Preview_Tick;
        _soon.Start();
    }

    private void Preview_Tick(object? sender, EventArgs e)
    {
        _soon.Stop();
        UpdatePreview().Watch();
    }

    private void ShowShot(Bitmap? picture, string words, string note)
    {
        Shot.Source = picture;
        ShotWords.Text = words;
        ShotNote.Text = note;
    }

    /// <summary>Shows the backdrop as it stands: the picture, a still of it with the motion, or a frame of the video.</summary>
    private async Task UpdatePreview()
    {
        if (_isClosed || _playing != null) return;
        int mine = ++_preview;
        bool Stale() => mine != _preview || _isClosed || _playing != null;
        var file = Path.Combine(_temp, $"shot_{mine}.png");
        try
        {
            if (Kind == BackdropKind.Video)
            {
                if (_video.Length == 0) ShowShot(null, "Choose a video to see it here.", "");
                else if (!_hasFfmpeg) ShowShot(null, "The video will show here once ffmpeg is on this PC.", "");
                else
                {
                    var video = _video;
                    var info = await _engine.Ask("video_still", new { path = video, @out = file });
                    if (Stale()) return;
                    if (info == null)
                    {
                        ShowShot(null, "That video could not be read.", "");
                        return;
                    }
                    _videoFrame = file;
                    ShowShot(Ui.Picture(file), "", $"A frame of {Path.GetFileName(video)}: {info["width"]} × {info["height"]}, {info["seconds"]!.GetValue<double>():0} seconds.");
                    UpdateButtons();
                }
            }
            else if (CurrentPicture is not { Length: > 0 } picture) ShowShot(null, Kind == BackdropKind.Ai ? "Press Paint it to see the picture here." : "Choose a picture to see it here.", "");
            else
            {
                var effects = HasMotion ? ChosenEffects : [];
                bool wanted = HasMotion;
                await _engine.Ask("backdrop_still", new { path = picture, @out = file, effects, seconds = LoopSeconds, strength = Strength });
                if (Stale()) return;
                ShowShot(Ui.Picture(file), "", effects.Count > 0 ? $"A still of the picture with {EffectWords(effects)}. Press Play preview to see it move."
                    : wanted ? "Tick an effect to add motion." : "The picture as it will fill the desktop.");
            }
            await ShowMockBackdrop();
        }
        catch (EngineException e)
        {
            if (!Stale()) ShowShot(null, $"The preview could not be made ({e.Message}).", "");
        }
    }

    private static string EffectWords(IEnumerable<string> effects) => string.Join(", ", effects.Select(e => EffectLabel(e).ToLowerInvariant()));

    private void Play_Click(object? sender, RoutedEventArgs e)
    {
        if (_playing == null)
        {
            Play().Watch();
            return;
        }
        StopPlaying();
        PreviewSoon();
    }

    private async Task Play()
    {
        using var stop = _playing = new CancellationTokenSource();
        PlayButton.Content = "Stop preview";
        ShotNote.Text = "Playing the loop at preview size. The finished backdrop is 2560 × 1440 and smoother.";
        try
        {
            await _engine.Ask("play_motion", new { path = CurrentPicture, effects = ChosenEffects, seconds = LoopSeconds, strength = Strength }, (_, frame) =>
            {
                if (_playing != stop) return;
                using var jpeg = new MemoryStream(Convert.FromBase64String(frame["jpeg"]!.GetValue<string>()));
                Shot.Source = new Bitmap(jpeg);
                ShotWords.Text = "";
            }, stop.Token);
        }
        catch (OperationCanceledException) { }
        catch (EngineException e)
        {
            if (_playing != stop) return;
            StopPlaying();
            ShowShot(null, $"The preview could not be played ({e.Message}).", "");
        }
    }

    private void StopPlaying()
    {
        if (_playing is not { } playing) return;
        _playing = null;
        playing.Cancel();
        PlayButton.Content = "Play preview";
    }

    private async void UseColours_Click(object? sender, RoutedEventArgs e)
    {
        bool video = Kind == BackdropKind.Video;
        var path = video ? _videoFrame : CurrentPicture;
        if (path.Length == 0) return;
        try
        {
            var seeds = (await _engine.Ask("seeds_from_picture", new { path }))!.AsObject();
            _tags = seeds["tags"]?.DeepClone() ?? _tags;
            await SetSeeds(seeds);
            UseColoursNote.Say($"The theme's colours now come from this {(video ? "video" : "picture")}. Press Back to see them, or to change them.", "Good");
        }
        catch (EngineException problem) { UseColoursNote.Say(problem.Words, "Warn"); }
    }

    // ====================================================================== the choice, for the engine and in words
    /// <summary>The backdrop as the engine takes it (UserThemes.Create), or what is missing.</summary>
    private (JsonObject? Backdrop, string Problem) Backdrop()
    {
        if (Kind == BackdropKind.Video)
            return _video.Length > 0 ? (new JsonObject { ["video"] = _video }, "") : (null, "Choose a video first, or pick another kind of backdrop.");
        var picture = CurrentPicture;
        if (picture.Length == 0) return (null, Kind == BackdropKind.Ai ? "Press Paint it first, or pick another kind of backdrop." : "Choose a picture first.");
        if (!File.Exists(picture)) return (null, $"The picture is no longer there: {picture}");
        if (!HasMotion) return (new JsonObject { ["picture"] = picture }, "");
        if (ChosenEffects.Count == 0)
            return (null, "Tick at least one kind of motion" + (Kind == BackdropKind.Ai ? ", or untick “Add gentle motion”." : ", or choose “My own picture”."));
        return (new JsonObject
        {
            ["picture"] = picture, ["effects"] = new JsonArray(ChosenEffects.Select(x => (JsonNode)x).ToArray()), ["seconds"] = LoopSeconds, ["strength"] = Strength,
        }, "");
    }

    private async Task<string?> CheckBackdrop()
    {
        if (_painting) return "Wait for the picture to be painted first.";
        if (Backdrop() is { Backdrop: null } wrong) return wrong.Problem;
        await RefreshFfmpeg();
        return _hasFfmpeg ? null : "ffmpeg is needed before the theme can be built: see the note above.";
    }

    private string DescribeBackdrop()
    {
        var (backdrop, problem) = Backdrop();
        if (backdrop == null) return problem;
        bool video = backdrop["video"] != null;
        var path = Path.GetFullPath((backdrop["video"] ?? backdrop["picture"])!.GetValue<string>());
        bool own = path.StartsWith(_themesFolder + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);
        if (video) return (own ? "The theme's own video" : $"Your video {Path.GetFileName(path)}") + ", fitted to 2560 × 1440 and looped.";
        var what = Kind == BackdropKind.Ai ? "The picture the AI painted" : own ? "The theme's own picture" : $"Your picture {Path.GetFileName(path)}";
        return HasMotion ? $"{what} with gentle motion ({EffectWords(ChosenEffects)}) in a {LoopSeconds} second loop." : what + ", still.";
    }
}
