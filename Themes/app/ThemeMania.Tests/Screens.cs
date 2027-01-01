using ThemeMania.Builder.Library;
using ThemeMania.Builder.Setup;
using System.Text.Json;
using System.Text.Json.Nodes;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Interactivity;
using Avalonia.Media.Imaging;
using Avalonia.Threading;

namespace ThemeMania.Tests;

/// <summary>Runs the app's windows without a display, one test at a time, on one interface thread.</summary>
public sealed class Screens : IDisposable
{
    private readonly HeadlessUnitTestSession _session = HeadlessUnitTestSession.StartNew(typeof(Screens));

    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>()
        .UseSkia()
        .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false });

    /// <summary>Runs a test on the interface thread. An error raised in an event handler fails it too.</summary>
    public async Task Run(Func<Task> test)
    {
        var problems = new List<Exception>();
        await _session.Dispatch(async () =>
        {
            void Failed(object? sender, DispatcherUnhandledExceptionEventArgs e)
            {
                e.Handled = true;
                problems.Add(e.Exception);
            }
            Dispatcher.UIThread.UnhandledException += Failed;
            try { await test(); }
            finally { Dispatcher.UIThread.UnhandledException -= Failed; }
            return true;
        }, CancellationToken.None);
        if (problems.Count > 0) throw new AggregateException(problems);
    }

    /// <summary>Lets the window lay itself out and draws it. THEME_MANIA_SHOTS names a folder to keep the picture in.</summary>
    public static async Task Draw(Window window, string name)
    {
        for (int i = 0; i < 4; i++)
        {
            Dispatcher.UIThread.RunJobs();
            AvaloniaHeadlessPlatform.ForceRenderTimerTick();
            await Task.Delay(20);
        }
        using var frame = window.CaptureRenderedFrame();
        Assert.NotNull(frame);
        if (Environment.GetEnvironmentVariable("THEME_MANIA_SHOTS") is not { Length: > 0 } folder) return;
        Directory.CreateDirectory(folder);
        frame.Save(Path.Combine(folder, name + ".png"), new PngBitmapEncoderOptions());
    }

    /// <summary>Waits for something that takes a moment. Fails when it takes ten seconds.</summary>
    public static async Task Until(Func<bool> done, string what = "")
    {
        for (int i = 0; i < 500; i++)
        {
            if (done()) return;
            await Task.Delay(20);
        }
        Assert.Fail("It did not happen in ten seconds. " + what);
    }

    public static T Find<T>(Window window, string name) where T : Control => window.FindControl<T>(name)!;

    public static void Press(Window window, string name) => Press(Find<Button>(window, name));

    public static void Press(Button button)
    {
        Assert.True(button.IsEffectivelyEnabled, $"{button.Name} ({button.Content}) is disabled");
        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
    }

    public static void Tick(CheckBox box, bool on = true)
    {
        box.IsChecked = on;
        box.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
    }

    public void Dispose() => _session.Dispose();
}

[CollectionDefinition("Screens")]
public class ScreensCollection : ICollectionFixture<Screens>;

/// <summary>An engine that answers from a table and remembers what it was asked.</summary>
public sealed class FakeEngine : IEngine
{
    public List<(string Call, JsonObject Args)> Asked { get; } = [];
    public Dictionary<string, Func<JsonObject, Action<string, JsonObject>?, CancellationToken, Task<JsonNode?>>> Answers { get; } = [];

    public FakeEngine()
    {
        Say("refresh_catalogue", null);
        Say("lights_there", false);
        Say("ffmpeg", new { path = "ffmpeg", download = 0 });
        Say("ai_usage", new[] { "Claude: 3 requests" });
        Say("small_picture", null);
        Say("backdrop_still", null);
        Say("picture_size", new[] { 3840, 2160 });
        Say("delete_theme", null);
        Say("wallpaper_prompt", "A calm sea. A wide 16:9 desktop wallpaper.");
        Say("creator", new
        {
            library = Path.GetTempPath(), default_seeds = Seeds, picture_types = new[] { ".png", ".jpg" }, video_types = new[] { ".mp4" },
            effects = new[] { "drift", "rain", "snow", "embers", "fog", "clouds", "twinkle", "shimmer" },
        });
        Say("hello", new
        {
            providers = new object[]
            {
                new { id = "claude", name = "Claude", key_page = "https://x.example/keys", needs_key = true, choice = "Claude (Anthropic)", hint = "A hint about Claude." },
                new { id = "ollama", name = "Ollama", key_page = "", needs_key = false, choice = "Ollama, on this PC", hint = "A hint about Ollama." },
                new { id = "openai", name = "OpenAI", key_page = "https://x.example/keys", needs_key = true, choice = "OpenAI", hint = "A hint about OpenAI." },
                new { id = "custom", name = "Another service", key_page = "", needs_key = false, choice = "Another service", hint = "A hint about others." },
            },
            image_services = new[] { "openai" }, default_ollama_model = "qwen3:8b",
            ollama_models = new[] { new[] { "qwen3:8b", "Recommended." } }, claude_models = new[] { new[] { "claude-opus-5-6", "Recommended. The newest." } },
        });
        Say("ai_settings", new
        {
            engine = "claude", image_quality = "high",
            services = new Dictionary<string, object>
            {
                ["claude"] = new { key = "sk-1", model = "claude-opus-5-6", address = "", image_model = "" },
                ["ollama"] = new { key = "", model = "qwen3:8b", address = "", image_model = "" },
                ["openai"] = new { key = "", model = "", address = "", image_model = "painter-1" },
                ["custom"] = new { key = "", model = "", address = "", image_model = "" },
            },
        });
        Say("save_ai_settings", null);
        Say("ai_state", new { engine = "claude", ready = true, name = "Claude", why = "", can_paint = false });
        On("expand", args => new { seeds = args["seeds"], corrected = args["seeds"], palette = Palette, notes = new[] { "The text was made lighter." } });
        On("check_name", args => args["name"]!.GetValue<string>().Trim() is { Length: > 1 } name ? new { name, slug = "my-" + name.ToLowerInvariant().Replace(' ', '-') }
            : throw new EngineException("theme", "Give the theme a name of 2 to 40 characters."));
    }

    public static readonly Dictionary<string, string> Seeds = new()
        { ["surface"] = "#101820", ["primary"] = "#3fb6e0", ["secondary"] = "#7c5cff", ["alert"] = "#e5484d", ["text"] = "#eef6fb" };

    public static JsonObject Palette
    {
        get
        {
            var p = new JsonObject { ["TINT_EDGE"] = 34 };
            void Add(string names, int r, int g, int b) { foreach (var n in names.Split(' ')) p[n] = new JsonArray(r, g, b); }
            Add("BG_0 PREVIEW_BG", 15, 28, 38);
            Add("BG_1 BG_2", 21, 38, 51);
            Add("BG_3 BG_4 SKIN_SELECTION", 40, 66, 84);
            Add("GREEN", 63, 182, 224);
            Add("GREEN_HI", 143, 220, 245);
            Add("GRAD_END", 124, 92, 255);
            Add("TEXT TITLE_TEXT TEXT_ON_RED", 238, 246, 251);
            Add("TEXT_2", 143, 169, 186);
            Add("LINE LINE_DIM", 50, 78, 95);
            Add("RED", 229, 72, 77);
            Add("TEXT_ON_GREEN", 10, 20, 28);
            return p;
        }
    }

    public void Say(string call, object? answer) => On(call, _ => answer);

    public void On(string call, Func<JsonObject, object?> answer) => Answers[call] = (args, _, _) => Task.FromResult(JsonSerializer.SerializeToNode(answer(args)));

    public void Refuse(string call, string message, string kind = "theme") => On(call, _ => throw new EngineException(kind, message));

    public JsonObject Last(string call) => Asked.Last(a => a.Call == call).Args;

    public bool Was(string call) => Asked.Any(a => a.Call == call);

    public async Task<JsonNode?> Ask(string call, object? args = null, Action<string, JsonObject>? happened = null, CancellationToken cancel = default)
    {
        var given = JsonSerializer.SerializeToNode(args ?? new { })!.AsObject();
        Asked.Add((call, given));
        await Task.Yield();                                       // as the real one: never at once
        cancel.ThrowIfCancellationRequested();
        return Answers.TryGetValue(call, out var answer) ? await answer(given, happened, cancel) : throw new EngineException("other", "no answer to " + call);
    }
}

public sealed class FakeTray : ITrayIcon
{
    public List<string> Said { get; } = [];
    public string Tip = "";
    public bool Gone;

    public void SetTip(string tip) => Tip = tip;
    public void Notify(string title, string text, bool warning = false) => Said.Add(text);
    public void Dispose() => Gone = true;
}

/// <summary>A PC that nothing is done to.</summary>
public sealed class FakePc() : Pc("")
{
    public IReadOnlyList<PartRow> Rows =
    [
        new("WindowBlinds", "Window frames", true, true, ""), new("DeskScapes", "Moving backdrop", true, true, "opens at sign-in"),
        new("Icons", "Folder and drive icons", true, true, ""), new("Terminal", "Windows Terminal", true, true, "", "Windows PowerShell"),
        new("Steam", "Steam", true, false, "start Steam once first"), new("Chrome", "Google Chrome", false, false, ""),
    ];
    public string Printed = "===== Summary =====\nWindowBlinds   done   \n\nNothing to do by hand.";
    public int Code;
    public IReadOnlyList<string> Open = [];
    public bool Busy, Admin = true, Autostarts;
    public int Screens = 1;
    public List<(string Slug, string Parts, bool MainOnly, bool Close)> Applied { get; } = [];
    public List<int?> Delays { get; } = [];
    public ScreensaverDelay Delay = new(false, null, false, false);
    public List<string> Pages { get; } = [];
    public FakeTray? Tray;
    public TaskCompletionSource? Hold;

    public override Task<IReadOnlyList<PartRow>> Check(string slug) => Task.FromResult(Rows);

    public override async Task<int> Apply(string slug, IReadOnlyList<string> parts, bool mainScreenOnly, int? screensaverDelay, bool closeApps, Action<string> line)
    {
        Delays.Add(screensaverDelay);
        Applied.Add((slug, string.Join(',', parts), mainScreenOnly, closeApps));
        foreach (var text in Printed.Split('\n')) line(text);
        if (Hold != null) await Hold.Task;
        return Code;
    }

    public override IReadOnlyList<string> OpenPrograms(IReadOnlyCollection<string> parts) => Open;
    public override bool ScreenIsBusy => Busy;
    public override int ScreenCount => Screens;
    public override ScreensaverDelay ScreensaverDelay => Delay;
    public override void SetScreensaverDelay(int minutes) => Delay = Delay with { Never = minutes == 0, Minutes = minutes > 0 ? minutes : Delay.Minutes };
    public override bool IsAdmin => Admin;
    public override bool RestartAsAdmin(IEnumerable<string> args) => false;
    public override bool StartsWithWindows => Autostarts;
    public override Task StartWithWindows(bool on) { Autostarts = on; return Task.CompletedTask; }
    public override ITrayIcon? ShowTrayIcon(string tip, Func<IReadOnlyList<TrayItem?>> menu, Action<string> chosen, Action opened) => Tray = new FakeTray { Tip = tip };
    public override void OpenPage(string url) => Pages.Add(url);
}

/// <summary>Answers the app's questions from a list, and remembers them.</summary>
public sealed class FakeDialogs : Dialogs
{
    public List<string> Told { get; } = [];
    public List<string> Questions { get; } = [];
    public bool Yes = true;
    public string? File;

    public override Task Tell(Window owner, string text, bool warning = false) { Told.Add(text); return Task.CompletedTask; }
    public override Task<bool> Ask(Window owner, string title, string text, bool safeIsNo = false) { Questions.Add(text); return Task.FromResult(Yes); }
    public override Task<string?> Open(Window owner, string title, string kind, IEnumerable<string> endings) => Task.FromResult(File);
    public override Task<string?> Save(Window owner, string title, string name, string kind, string ending) => Task.FromResult(File);
}

/// <summary>A library with a few built themes, in a folder of its own that goes when the test ends.</summary>
public sealed class TestLibrary : IDisposable
{
    public string Folder { get; } = Directory.CreateTempSubdirectory("tm_test_").FullName;
    public AppSettings Settings { get; }

    public TestLibrary()
    {
        Settings = new AppSettings(Path.Combine(Folder, "data", "settings.json"));
        File.WriteAllText(Path.Combine(Folder, "Setup-Theme.ps1"), "");
        Add("aurora", "Aurora", """,{"what":"Backdrop","title":"Lights","author":"A. Painter","url":"https://x.example/a"}""");
        Add("ember", "Ember");
        Add("my-storm", "Storm");
        Directory.CreateDirectory(Path.Combine(Folder, "themes", "my-storm"));
        File.WriteAllText(Path.Combine(Folder, "themes", "my-storm", "user_theme.json"), "{}");
        File.WriteAllText(Path.Combine(Folder, "theme_files.json"), """
            {"aurora":{"DeskScapes":[{"kind":"file","what":"backdrop","dest":"backdrop\\loop.mp4","size":52000000,"sha256":"x"}],
                       "Screensaver":[{"kind":"file","what":"backdrop","dest":"backdrop\\loop.mp4","size":52000000,"sha256":"x"}]}}
            """);
    }

    public void Add(string slug, string name, string credits = "")
    {
        var folder = Directory.CreateDirectory(Path.Combine(Folder, "build", slug)).FullName;
        File.WriteAllText(Path.Combine(folder, name + ".wba"), "");
        File.WriteAllText(Path.Combine(folder, "theme.json"), $$"""
            {"slug":"{{slug}}","name":"{{name}}","author":"Theme Mania","ui":{"bg":[15,28,38],"panel":[21,38,51]},
             "credits":{"note":"Made with pictures by other people.","licenceUrl":"https://x.example/by","items":[{{credits.TrimStart(',')}}] }
            }
            """);
    }

    public MainWindow Window(FakeEngine engine, FakePc pc, FakeDialogs? dialogs = null) =>
        new(Folder, Release.Load(null), Settings, engine, pc, dialogs ?? new FakeDialogs());

    public string Notes => File.Exists(Settings.LogPath) ? File.ReadAllText(Settings.LogPath) : "";

    public void Dispose() => Directory.Delete(Folder, recursive: true);
}
