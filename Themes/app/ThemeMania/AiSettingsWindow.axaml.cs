using System.Globalization;
using System.Text.Json.Nodes;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Mania.Common.Suite;

namespace ThemeMania;

/// <summary>
/// Settings > AI Engine: which AI the theme creator uses. It follows the "AI Engine" tab of Retro Mania, and the two share
/// their engine, models and keys. Theme Mania has one engine for everything, so the picture model and quality are shown only
/// when it is one that makes pictures.
///
/// Nothing is saved until the window closes (OK, Escape or the X all save). Keys are shown masked and never written to a log.
/// </summary>
public partial class AiSettingsWindow : ManiaWindow
{
    private const string OllamaPage = "https://ollama.com/download";
    private static readonly string[] Qualities = ["low", "medium", "high", "xhigh", "max", "auto"];

    private readonly IEngine _engine;
    private readonly Pc _pc;
    private readonly Dialogs _dialogs;
    private readonly Dictionary<string, JsonObject> _services = [];            // each service as hello describes it
    private readonly Dictionary<string, Dictionary<string, string>> _fields = [], _was = [];
    private readonly Dictionary<string, IReadOnlyList<string>> _found = [];     // the models a service listed
    private readonly Dictionary<string, string> _notes = [];                    // what is said of a known model
    private IReadOnlyList<string> _ollama = [], _claude = [], _painters = [];
    private string _defaultOllama = "", _chosenBefore = "", _qualityBefore = "";
    private string? _shown;
    private bool _busy, _saved;

    public AiSettingsWindow(IEngine engine, Pc pc, Dialogs dialogs)
    {
        (_engine, _pc, _dialogs) = (engine, pc, dialogs);
        InitializeComponent();
        QualityBox.ItemsSource = Qualities;
        UsageHead.Text = "AI USE IN " + DateTime.Now.ToString("MMMM yyyy", CultureInfo.InvariantCulture).ToUpperInvariant();
        IsEnabled = false;                                    // until it is filled, a moment later
        Opened += (_, _) => Fill().Watch();
    }

    private static string Text(JsonNode? node) => node?.GetValue<string>() ?? "";

    private void Skills_Click(object? sender, RoutedEventArgs e) => new AiSkillsWindow(_engine, SharedFolder.Default).ShowDialog(this).Watch();

    private async Task Fill()
    {
        try
        {
            var hello = (await _engine.Ask("hello"))!.AsObject();
            var settings = (await _engine.Ask("ai_settings"))!.AsObject();
            IReadOnlyList<string> Models(string name)
            {
                foreach (var pair in hello[name]!.AsArray()) _notes[Text(pair![0])] = Text(pair[1]);
                return hello[name]!.AsArray().Select(pair => Text(pair![0])).ToList();
            }
            (_ollama, _claude) = (Models("ollama_models"), Models("claude_models"));
            _painters = hello["image_services"]!.AsArray().Select(Text).ToList();
            _defaultOllama = Text(hello["default_ollama_model"]);
            foreach (var (service, node) in settings["services"]!.AsObject())
            {
                _fields[service] = node!.AsObject().ToDictionary(f => f.Key, f => Text(f.Value));
                _was[service] = new Dictionary<string, string>(_fields[service]);
            }
            _chosenBefore = Text(settings["engine"]);
            _qualityBefore = Text(settings["image_quality"]);
            QualityBox.SelectedItem = Qualities.Contains(_qualityBefore) ? _qualityBefore : "auto";
            foreach (var provider in hello["providers"]!.AsArray().OfType<JsonObject>())
            {
                var id = Text(provider["id"]);
                _services[id] = provider;
                var button = new RadioButton { Content = Text(provider["choice"]), GroupName = "engine", Tag = id, IsChecked = id == _chosenBefore };
                button.IsCheckedChanged += (_, _) => { if (button.IsChecked == true) ShowCard(id); };
                Engines.Children.Add(button);
            }
        }
        catch (Exception e) when (e is EngineException or OperationCanceledException)
        {
            _saved = true;                                    // nothing was read, so there is nothing to save
            IsEnabled = true;
            Status.Say(e is EngineException known ? known.Words : e.Message, "Warn");
            return;
        }
        IsEnabled = true;
        ShowCard(_chosenBefore);
        Engines.Children.OfType<RadioButton>().FirstOrDefault(b => b.IsChecked == true)?.Focus();
        await ShowUsage();
    }

    private async Task ShowUsage()
    {
        try
        {
            var lines = (await _engine.Ask("ai_usage"))!.AsArray().Select(Text).ToList();
            UsageText.Text = lines.Count > 0 ? string.Join("\n", lines) : "The AI hasn't been used yet this month.";
        }
        catch (Exception e) when (e is EngineException or OperationCanceledException) { Log.Write("usage: " + e.Message); }
    }

    // -------------------------------------------------- the chosen engine's card
    private void Collect()
    {
        if (_shown == null) return;
        var f = _fields[_shown];
        f["key"] = KeyBox.Text?.Trim() ?? "";
        f["model"] = ModelBox.Text?.Trim() ?? "";
        f["address"] = AddressBox.Text?.Trim() ?? "";
        if (_painters.Contains(_shown)) f["image_model"] = ImageModelBox.Text?.Trim() ?? "";
    }

    private void ShowCard(string service)
    {
        if (service == _shown || !_services.TryGetValue(service, out var provider)) return;
        Collect();
        _shown = service;
        var f = _fields[service];
        string name = Text(provider["name"]), hint = Text(provider["hint"]);
        bool ollama = service == "ollama", custom = service == "custom", paints = _painters.Contains(service);
        CardTitle.Text = custom ? "ANOTHER SERVICE" : name.ToUpperInvariant();
        HintTop.Say(ollama ? "" : hint);
        HintBottom.Say(ollama ? hint : "");
        AddressLabel.IsVisible = AddressBox.IsVisible = custom;
        KeyLabel.IsVisible = KeyBox.IsVisible = !ollama;
        KeyButton.IsVisible = !ollama && Text(provider["key_page"]).Length > 0;
        FindButton.IsVisible = !ollama;
        (AddressBox.Text, KeyBox.Text, ModelBox.Text) = (f["address"], f["key"], f["model"]);
        CheckButton.Content = ollama ? "Check again" : "Check login details";
        OllamaButton.IsVisible = ollama;
        PictureBox.IsVisible = paints;
        ImageModelBox.Text = f["image_model"];
        QualityLabel.IsVisible = QualityBox.IsVisible = service == "openai";
        PictureNote.Text = paints
            ? $"Paints the wallpaper in the theme creator. Each picture is paid for from your account with {name}." + (service == "openai" ? " Higher quality costs more and takes longer." : "")
            : custom ? "Theme Mania asks only OpenAI and Google Gemini for pictures, so with another service the theme creator will not offer to paint a wallpaper."
            : $"{name} writes text only, so the theme creator will not offer to paint a wallpaper. Choose OpenAI or Google Gemini to have that.";
        Status.Say("");
        ShowModelNote();
        if (!ollama) return;
        if (_busy) Status.Say("Press Check again to look for Ollama on this PC.");
        else CheckOllama().Watch();
    }

    private void Model_TextChanged(object? sender, TextChangedEventArgs e) => ShowModelNote();

    private void ShowModelNote() => ModelNote.Say(_shown is "ollama" or "claude" ? _notes.GetValueOrDefault(ModelBox.Text?.Trim() ?? "", "") : "");

    /// <summary>The models to pick from: the ones known by heart, then what the service listed.</summary>
    private IReadOnlyList<string> Models()
    {
        var found = _found.GetValueOrDefault(_shown!, []);
        return _shown == "ollama" ? [.. _ollama, .. found.Where(m => !_ollama.Contains(m) && !_ollama.Contains(m.EndsWith(":latest") ? m[..^7] : m))]
            : found.Count == 0 && _shown == "claude" ? _claude : found;
    }

    private void Models_Click(object? sender, RoutedEventArgs e)
    {
        if (_shown == null) return;
        if (Models() is not { Count: > 0 } models)
        {
            Status.Say("Press Find models first: the service then says which it has. You can also type a model's name.");
            return;
        }
        var list = new ListBox { ItemsSource = models, MaxHeight = 320, Width = ModelBox.Bounds.Width, SelectedItem = ModelBox.Text?.Trim(), SelectionMode = SelectionMode.Single };
        var flyout = new Flyout { Content = list, Placement = PlacementMode.BottomEdgeAlignedLeft };
        list.SelectionChanged += (_, _) =>
        {
            if (list.SelectedItem is not string model) return;
            ModelBox.Text = model;
            flyout.Hide();
        };
        flyout.ShowAt(ModelBox);
        list.Focus();
    }

    private void Key_Click(object? sender, RoutedEventArgs e)
    {
        if (_shown != null) _pc.OpenPage(Text(_services[_shown]["key_page"]));
    }

    private void Ollama_Click(object? sender, RoutedEventArgs e) => _pc.OpenPage(OllamaPage);

    // -------------------------------------------------- talking to the services
    /// <summary>Shows some words, asks the engine, then hands over the answer. A failure shows its plain message.</summary>
    private async Task Ask(string waiting, string call, Action<JsonNode?> done, Action<EngineException>? failed = null)
    {
        if (_busy || _shown is not { } service) return;
        Collect();
        _busy = true;
        CheckButton.IsEnabled = FindButton.IsEnabled = false;
        Status.Say(waiting);
        try
        {
            var answer = await _engine.Ask(call, new { service, fields = _fields[service] });
            if (_shown == service) done(answer);                    // the user may have chosen another engine meanwhile
        }
        catch (EngineException e)
        {
            if (_shown == service && failed != null) failed(e);
            else if (_shown == service) Status.Say(e.Words, "Warn");
        }
        catch (OperationCanceledException) { }
        _busy = false;
        CheckButton.IsEnabled = FindButton.IsEnabled = true;
        await ShowUsage();
    }

    /// <summary>Says what is still missing before the service can be asked. True when nothing is.</summary>
    private bool IsReady(bool needModel)
    {
        Collect();
        var f = _fields[_shown!];
        var missing = _shown == "custom" && f["address"].Length == 0 ? "Type the service's address first. It usually ends in /v1."
            : _services[_shown!]["needs_key"]!.GetValue<bool>() && f["key"].Length == 0 ? "Paste your API key first. Get a key… opens the page where you make one."
            : needModel && f["model"].Length == 0 && _shown != "claude" ? "Choose a model first: press Find models, then pick one from the Model box." : null;
        if (missing != null) Status.Say(missing, "Warn");
        return missing == null;
    }

    private void Find_Click(object? sender, RoutedEventArgs e)
    {
        if (_shown is not { } service || !IsReady(needModel: false)) return;
        _ = Ask("Asking for its models…", "ai_models", answer =>
        {
            var models = answer!.AsArray().Select(Text).ToList();
            _found[service] = models;
            if (models.Count == 1 && string.IsNullOrWhiteSpace(ModelBox.Text)) ModelBox.Text = models[0];
            Status.Say(models.Count == 0 ? "It listed no models, so there is nothing to choose from here. You can still type a model's name."
                : models.Count == 1 ? $"✓ One model found: {models[0]}."
                : string.Create(CultureInfo.InvariantCulture, $"✓ {models.Count:N0} models found. Pick one from the Model box."), models.Count == 0 ? "Warn" : "Good");
        });
    }

    private void Check_Click(object? sender, RoutedEventArgs e)
    {
        if (_shown == "ollama") CheckOllama().Watch();
        else if (_shown != null && IsReady(needModel: true)) Ask("Asking it for a test answer…", "ai_check", answer => Status.Say("✓ " + Text(answer), "Good")).Watch();
    }

    private Task CheckOllama() => Ask("Looking for Ollama on this PC…", "ai_models", answer =>
    {
        var have = answer!.AsArray().Select(Text).ToList();
        _found["ollama"] = have;
        var model = ModelBox.Text?.Trim() is { Length: > 0 } typed ? typed : _defaultOllama;
        if (have.Contains(model) || have.Contains(model + ":latest")) Status.Say($"✓ Ollama is running and has {model}.", "Good");
        else
            Status.Say($"Ollama is running but doesn't have {model} yet. To download it, use Retro Mania's Settings > AI Engine, or type \"ollama pull {model}\" in a " +
                       "PowerShell window if you installed Ollama yourself. Then press Check again.", "Warn");
    }, _ => Status.Say("Ollama isn't running on this PC. Start Ollama, then press Check again. If it isn't installed yet, press Get Ollama… for its download page, install it, " +
                       "and come back here. Retro Mania can also install it for all the Mania programs, in its Settings > AI Engine.", "Warn"));

    // -------------------------------------------------- saving, when the window closes
    private void Ok_Click(object? sender, RoutedEventArgs e) => Close();

    protected override void OnClosing(WindowClosingEventArgs e)
    {
        base.OnClosing(e);
        if (e.Cancel || _saved || _shown == null) return;
        e.Cancel = true;
        SaveAndClose().Watch();
    }

    private async Task SaveAndClose()
    {
        if (!IsEnabled) return;                                    // it is being saved
        IsEnabled = false;
        Collect();
        var changed = new JsonObject();
        foreach (var (service, fields) in _fields)
            foreach (var (name, value) in fields.Where(f => f.Value != _was[service][f.Key]))
                (changed[service] ??= new JsonObject())[name] = value;
        var engine = Engines.Children.OfType<RadioButton>().First(b => b.IsChecked == true).Tag as string;
        var quality = QualityBox.SelectedItem as string;
        try
        {
            var args = new JsonObject { ["services"] = changed };
            if (engine != _chosenBefore) args["engine"] = engine;
            if (_shown == "openai" && quality != _qualityBefore) args["image_quality"] = quality;
            if (changed.Count > 0 || args.Count > 1) await _engine.Ask("save_ai_settings", args);
        }
        catch (Exception e) when (e is EngineException or OperationCanceledException)
        {
            IsEnabled = true;
            await _dialogs.Tell(this, $"The AI settings could not be saved:\n\n{e.Message}", warning: true);
        }
        _saved = true;
        Close();
    }
}
