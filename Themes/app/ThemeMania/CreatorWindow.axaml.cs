using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Threading;

namespace ThemeMania;

/// <summary>
/// The theme creator: name, colours, backdrop, build. Closes with the slug of the theme it built, or with nothing.
///
/// The engine does the work (ThemeMania.Builder, its Creator folder); this is the window. This part has the steps, the name and the
/// colours; CreatorWindow.Backdrop.cs the backdrop and its preview; CreatorWindow.Build.cs the build and closing.
/// Until a theme is built nothing it wrote is kept: closing deletes a new theme that was never finished.
/// </summary>
public partial class CreatorWindow : ManiaWindow
{
    private const string SettingsPlace = "Settings > AI Engine";

    private static readonly (string Key, string Name, string What)[] SeedLabels =
    [
        ("surface", "Surface", "windows, menus and the taskbar"), ("primary", "Primary", "highlights and the Start button"),
        ("secondary", "Gradient end", "the other end of the gradient, and selections"), ("alert", "Close / alert", "the close button"),
        ("text", "Text", "the main text"),
    ];

    private static readonly (string Title, string Hint)[] Steps =
    [
        ("Name", "What the theme is called."),
        ("Colours", "Five colours make the whole theme. Choose them any of three ways; the preview shows the result."),
        ("Backdrop", "What plays on the desktop behind your windows."),
        ("Build", "Check the summary, then build the theme."),
    ];

    private static readonly string[] EffectOrder = ["drift", "rain", "snow", "embers", "fog", "clouds", "twinkle", "shimmer"];

    private readonly IEngine _engine;
    private readonly Pc _pc;
    private readonly Dialogs _dialogs;
    private readonly string _temp = Directory.CreateTempSubdirectory("tm_creator_").FullName;
    private readonly string _themesFolder;
    private readonly IReadOnlyList<string> _pictureTypes, _videoTypes, _effectNames;
    private readonly Dictionary<string, (Button Swatch, TextBlock Hex)> _swatches = [];
    private readonly string? _editing;            // the slug of the theme being changed
    private bool _fresh;                          // an imported theme: treated as new (removed again if never built)

    private int _step = -1;
    private JsonObject _seeds = [];               // as chosen: the preview shows the corrected ones
    private JsonObject _corrected = [];
    private JsonNode? _tags;
    private JsonObject? _aiResult;
    private bool _asking, _aiReady;
    private string _aiName = "the AI";
    private int _expanding;
    private bool _isClosed;

    private CreatorWindow(IEngine engine, Pc pc, Dialogs dialogs, JsonObject creator, string? edit, bool imported)
    {
        (_engine, _pc, _dialogs, _editing, _fresh) = (engine, pc, dialogs, edit, imported);
        IReadOnlyList<string> List(string name) => creator[name]!.AsArray().Select(n => n!.GetValue<string>()).ToList();
        (_pictureTypes, _videoTypes, _effectNames) = (List("picture_types"), List("video_types"), List("effects").OrderBy(e => Array.IndexOf(EffectOrder, e) is >= 0 and var place ? place : 99).ToList());
        _themesFolder = Path.Combine(creator["library"]!.GetValue<string>(), "themes");
        InitializeComponent();
        if (edit != null && !imported) Title = "Change a theme";
        foreach (var (key, name, what) in SeedLabels) AddSwatch(key, name, what);
        foreach (var effect in _effectNames)
        {
            var tick = new CheckBox { Content = EffectLabel(effect), Tag = effect };
            tick.Click += (_, _) => MotionChanged();
            Effects.Children.Add(tick);
        }
    }

    /// <summary>Makes the window, filled with a theme when one is to be changed.</summary>
    public static async Task<CreatorWindow> Open(IEngine engine, Pc pc, Dialogs dialogs, string? edit = null, bool imported = false, bool atBuild = false)
    {
        var creator = (await engine.Ask("creator"))!.AsObject();
        var theme = edit == null ? null : (await engine.Ask("load_theme", new { slug = edit }))!.AsObject();
        var window = new CreatorWindow(engine, pc, dialogs, creator, edit, imported);
        if (theme != null) window.Load(theme);
        await window.SetSeeds((theme?["seeds"] ?? creator["default_seeds"])!.AsObject());
        window._ready = true;
        window.Go(theme != null && atBuild ? 3 : 0);
        return window;
    }

    private bool _ready;

    private void Load(JsonObject theme)
    {
        NameBox.Text = theme["name"]?.GetValue<string>();
        DescriptionBox.Text = theme["description"]?.GetValue<string>();
        _tags = theme["tags"]?.DeepClone();
        LoadBackdrop(theme["backdrop"]!.AsObject(), theme["source"]!.GetValue<string>());
    }

    private string Words(TextBox box) => string.Join(' ', (box.Text ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));

    private string Description => Words(DescriptionBox);

    // ====================================================================== moving between the steps
    private async void Go(int step)
    {
        if (step != 2) StopPlaying();
        _step = step;
        Control[] pages = [NamePage, ColoursPage, BackdropPage, BuildPage];
        for (int i = 0; i < pages.Length; i++) pages[i].IsVisible = i == step;
        StepTitle.Text = $"Step {step + 1} of {Steps.Length}: {Steps[step].Title}";
        StepHint.Text = Steps[step].Hint;
        Status.Say("");
        BackButton.IsEnabled = step > 0 && !_building;
        NextButton.IsEnabled = true;
        NextButton.Content = "Next";
        switch (step)
        {
            case 0:
                NameBox.IsEnabled = _editing == null;
                if (_editing != null)
                    NameHint.Text = _fresh ? "An imported theme keeps its name." : "The name of a theme you have already made cannot be changed.";
                TextBox first = _editing != null ? DescriptionBox : NameBox;
                if (IsVisible) first.Focus();
                else Opened += (_, _) => first.Focus();
                break;
            case 1:
                await RefreshAi();
                break;
            case 2:
                await EnterBackdrop();
                break;
            case 3:
                EnterBuild();
                break;
        }
    }

    private void Back_Click(object? sender, RoutedEventArgs e)
    {
        if (_step > 0 && !_building) Go(_step - 1);
    }

    private async void Next_Click(object? sender, RoutedEventArgs e)
    {
        if (_building) return;
        if (_step == 3)
        {
            if (_built != null) Close();
            else await Build();
            return;
        }
        int step = _step;
        NextButton.IsEnabled = false;
        var problem = step switch { 0 => await CheckName(), 1 => _asking ? "Wait for the AI's answer first." : null, _ => await CheckBackdrop() };
        if (_isClosed || _step != step) return;
        NextButton.IsEnabled = true;
        if (problem != null) Status.Say(problem, "Warn");
        else Go(step + 1);
    }

    /// <summary>Tidies the name up. Returns what is wrong with it, or null.</summary>
    private async Task<string?> CheckName()
    {
        if (_editing != null) return null;
        try
        {
            var name = (await _engine.Ask("check_name", new { name = NameBox.Text ?? "", mine = _created }))!;
            NameBox.Text = name["name"]!.GetValue<string>();
            _slug = name["slug"]!.GetValue<string>();
            return null;
        }
        catch (EngineException e) { return e.Words; }
    }

    // ====================================================================== the five colours
    private void AddSwatch(string key, string name, string what)
    {
        var swatch = new Button { Width = 52, Height = 26, Padding = default, BorderThickness = new Thickness(1), Classes = { "swatch" } };
        AutomationProperties.SetName(swatch, $"{name} colour");
        ToolTip.SetTip(swatch, "Choose another colour");
        swatch.Click += async (_, _) =>
        {
            if (await PickColour($"{name} colour", Color.Parse(_seeds[key]!.GetValue<string>())) is not { } colour) return;
            var seeds = _seeds.DeepClone().AsObject();
            seeds[key] = $"#{colour.R:x2}{colour.G:x2}{colour.B:x2}";
            await SetSeeds(seeds);
        };
        var hex = new TextBlock { Width = 76, FontFamily = new FontFamily("Cascadia Mono, Consolas, monospace"), FontSize = 12, VerticalAlignment = VerticalAlignment.Center };
        var words = Ui.Text($"{name}: {what}");
        words.VerticalAlignment = VerticalAlignment.Center;
        DockPanel.SetDock(swatch, Dock.Left);
        DockPanel.SetDock(hex, Dock.Left);
        Swatches.Children.Add(new DockPanel { HorizontalSpacing = 10, Children = { swatch, hex, words } });
        _swatches[key] = (swatch, hex);
    }

    /// <summary>Asks for a colour (the tests answer in its place).</summary>
    public Func<string, Color, Task<Color?>>? AskColour { get; set; }

    private Task<Color?> PickColour(string title, Color now) => AskColour != null ? AskColour(title, now) : new ColourWindow(title, now).ShowDialog<Color?>(this);

    /// <summary>Takes new colours: the swatches show them as chosen, the preview as the engine corrected them.</summary>
    private async Task SetSeeds(JsonObject seeds)
    {
        int mine = ++_expanding;
        var got = (await _engine.Ask("expand", new JsonObject { ["seeds"] = seeds.DeepClone() }))!.AsObject();
        if (mine != _expanding) return;
        _seeds = got["seeds"]!.DeepClone().AsObject();
        _corrected = got["corrected"]!.DeepClone().AsObject();
        foreach (var (key, (swatch, hex)) in _swatches)
        {
            hex.Text = _seeds[key]!.GetValue<string>();
            swatch.Background = new SolidColorBrush(Color.Parse(hex.Text));
        }
        Mock.Show(new Palette(got["palette"]!.AsObject()));
        await ShowMockBackdrop();
        var notes = got["notes"]!.AsArray().Select(n => "• " + n!.GetValue<string>()).ToList();
        NotesHead.Text = notes.Count > 0 ? "Corrected so that everything is readable" : "Nothing needed correcting";
        Notes.Text = notes.Count > 0 ? string.Join("\n", notes) : "Every text and button in this theme is easy to read as it is.";
    }

    /// <summary>The chosen picture (or the video's frame) behind the drawn desktop.</summary>
    private async Task ShowMockBackdrop()
    {
        var picture = Kind == BackdropKind.Video ? _videoFrame : CurrentPicture;
        if (picture == _mockFrom) return;
        _mockFrom = picture;
        if (picture.Length == 0)
        {
            Mock.ShowBackdrop(null);
            return;
        }
        var small = Path.Combine(_temp, "mock.png");
        try { await _engine.Ask("small_picture", new { path = picture, size = new[] { 940, 608 }, @out = small }); }
        catch (Exception e) when (e is EngineException or OperationCanceledException) { small = null; }
        if (_mockFrom == picture) Mock.ShowBackdrop(Ui.Picture(small));
    }

    private string _mockFrom = "";

    private async void FromPicture_Click(object? sender, RoutedEventArgs e)
    {
        if (await _dialogs.Open(this, "Choose a picture", "Pictures", _pictureTypes) is not { } path) return;
        FromPictureNote.Say("Looking at the picture…");
        try
        {
            var seeds = (await _engine.Ask("seeds_from_picture", new { path }))!.AsObject();
            _tags = seeds["tags"]?.DeepClone() ?? _tags;
            var also = "";
            if (_picture.Length == 0 && _pictureTypes.Contains(Path.GetExtension(path).ToLowerInvariant()))
            {
                await SetPicture(path);
                also = " It is also set as the backdrop picture; you can change that on the next step.";
            }
            await SetSeeds(seeds);
            FromPictureNote.Say($"Colours taken from {Path.GetFileName(path)}.{also}", "Good");
        }
        catch (EngineException problem) { FromPictureNote.Say(problem.Words, "Warn"); }
    }

    // ====================================================================== asking the AI
    /// <summary>Says who will answer, or why the AI can't be asked yet; for Ollama, looks whether it is running.</summary>
    private async Task RefreshAi()
    {
        var choose = $"Choose the AI in {SettingsPlace}.";
        try
        {
            var state = (await _engine.Ask("ai_state"))!;
            _aiName = state["name"]!.GetValue<string>();
            bool ready = state["ready"]!.GetValue<bool>();
            if (ready && state["engine"]!.GetValue<string>() == "ollama")
            {
                SetAi(false, "Looking for Ollama on this PC…");
                if ((await _engine.Ask("ollama_running"))!.GetValue<bool>()) SetAi(true, $"Will be answered by Ollama. {choose}");
                else SetAi(false, $"Ollama isn't running on this PC, so the AI cannot be asked. Start Ollama, or choose another AI in {SettingsPlace}.");
            }
            else SetAi(ready, ready ? $"Will be answered by {_aiName}. {choose}" : $"{state["why"]!.GetValue<string>()} {choose}");
        }
        catch (EngineException e) { SetAi(false, e.Words); }
    }

    private void SetAi(bool ready, string words)
    {
        _aiReady = ready;
        AiWho.Text = words;
        AiBox.IsEnabled = ready;
        AskButton.IsEnabled = ready && !_asking;
        AiHint.Text = _aiResult != null ? "Ask for a change, such as “a bit darker” or “warmer highlights”, or press Start again for a new idea."
            : "Say what the theme should look like, such as “a thunderstorm in dark blues with lightning-yellow highlights”, then press Ask.";
        AfreshButton.IsVisible = _aiResult != null;
    }

    private void Afresh_Click(object? sender, RoutedEventArgs e)
    {
        _aiResult = null;
        AiBox.Text = "";
        AiStatus.Say("");
        SetAi(_aiReady, AiWho.Text ?? "");
    }

    private async void Ask_Click(object? sender, RoutedEventArgs e)
    {
        if (_asking || !_aiReady) return;
        var request = Words(AiBox);
        if (request.Length == 0)
        {
            AiStatus.Say("Type what the theme should look like first.", "Warn");
            return;
        }
        JsonObject? previous = null;
        if (_aiResult != null)                    // a follow-up: only what is asked changes, from the colours as they are now
        {
            previous = _aiResult.DeepClone().AsObject();
            foreach (var (key, value) in _seeds) previous[key] = value!.DeepClone();
            if (Description.Length > 0) previous["description"] = Description;
        }
        _asking = true;
        AskButton.IsEnabled = false;
        AiStatus.Say($"Asking {_aiName}…");
        try
        {
            var result = (await _engine.Ask("seeds_from_ai", new JsonObject { ["request"] = request, ["previous"] = previous }))!.AsObject();
            _asking = false;
            _aiResult = result;
            _tags = result["tags"]?.DeepClone() ?? _tags;
            if (result["description"]?.GetValue<string>() is { Length: > 0 } description && (Description.Length == 0 || previous != null)) DescriptionBox.Text = description;
            await SetSeeds(result);
            var said = result["summary"]?.GetValue<string>() is { Length: > 0 } summary ? summary : "The colours have been chosen.";
            if (result["notes"] is JsonArray { Count: > 0 } notes) said += " " + string.Join(" ", notes.Select(n => n!.GetValue<string>()));
            AiStatus.Say(said, "Ink");
            AiBox.Text = "";
            SetAi(true, $"Answered by {_aiName}. Choose the AI in {SettingsPlace}.");
        }
        catch (EngineException problem)
        {
            _asking = false;
            AskButton.IsEnabled = _aiReady;
            AiStatus.Say(problem.Words, "Warn");
        }
    }

    private async void AiEngine_Click(object? sender, RoutedEventArgs e)
    {
        await new AiSettingsWindow(_engine, _pc, _dialogs).ShowDialog(this);
        await RefreshAi();
        await RefreshPainter();
    }
}
