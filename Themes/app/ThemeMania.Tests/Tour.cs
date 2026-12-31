using Avalonia.Controls;
using static ThemeMania.Tests.Screens;

namespace ThemeMania.Tests;

/// <summary>
/// Pictures of the windows with the real themes and the real engine, to look at after a change. It runs only when it is told
/// where things are: THEME_MANIA_TOUR, a library with built themes; THEME_MANIA_SHOTS, where the pictures go;
/// THEME_MANIA_ENGINE, engine_host.py when the library's own is not to be used.
/// </summary>
[Collection("Screens")]
public class Tour(Screens screens)
{
    [Fact]
    public Task The_windows_with_real_themes() => screens.Run(async () =>
    {
        if (Environment.GetEnvironmentVariable("THEME_MANIA_TOUR") is not { Length: > 0 } library) return;
        var folder = Directory.CreateTempSubdirectory("tm_tour_").FullName;
        Environment.SetEnvironmentVariable("THEME_MANIA_SETTINGS", Path.Combine(folder, "settings.json"));
        Environment.SetEnvironmentVariable("THEME_MANIA_LIBRARY", library);
        using var engine = new Engine(library);
        var pc = new FakePc { Screens = 2 };
        var dialogs = new FakeDialogs();
        var splash = new SplashWindow(Release.Load(library).Version);
        splash.Show();
        await Draw(splash, "tour-splash");
        splash.Close();
        var main = new MainWindow(library, Release.Load(library), new AppSettings(), engine, pc, dialogs);
        main.StartUp(false, []);
        await Until(() => Find<StackPanel>(main, "Rows").Children.Count > 0);
        await Draw(main, "tour-main");
        foreach (var slug in main.Menu().OfType<TrayItem>().Where(i => i.Key.StartsWith("theme:")).Select(i => i.Key[6..]).Where((_, i) => i % 5 == 1))
        {
            Find<ComboBox>(main, "ThemeBox").SelectedItem = Find<ComboBox>(main, "ThemeBox").Items.OfType<ThemeInfo>().First(t => t.Slug == slug);
            await Draw(main, "tour-main-" + slug);
            var preview = new PreviewWindow(engine, main.Selected, true);
            _ = preview.ShowDialog(main);
            await Until(() => Find<TextBlock>(preview, "Note").Text?.StartsWith("Looking") == false, "preview");
            await Draw(preview, "tour-preview-" + slug);
            preview.Close();
        }

        dialogs.File = main.Selected.Still!;
        var creator = await CreatorWindow.Open(engine, pc, dialogs);
        _ = creator.ShowDialog(main);
        Find<TextBox>(creator, "NameBox").Text = "Tour";
        Press(creator, "NextButton");
        await Until(() => Find<Grid>(creator, "ColoursPage").IsVisible);
        Press(creator, "FromPictureButton");
        await Until(() => Find<TextBlock>(creator, "FromPictureNote").Text?.StartsWith("Colours taken") == true);
        await Draw(creator, "tour-creator-colours");
        Press(creator, "NextButton");
        await Until(() => Find<Grid>(creator, "BackdropPage").IsVisible);
        Find<RadioButton>(creator, "MotionKind").IsChecked = true;
        Tick((CheckBox)Find<Avalonia.Controls.Primitives.UniformGrid>(creator, "Effects").Children[2]);
        await Until(() => Find<TextBlock>(creator, "ShotNote").Text?.StartsWith("A still of the picture with ") == true, "the backdrop preview");
        Press(creator, "PlayButton");
        await Task.Delay(1500);
        await Draw(creator, "tour-creator-backdrop");
        creator.Close();
        await Until(() => !creator.IsVisible);

        var ai = new AiSettingsWindow(engine, pc, dialogs);
        _ = ai.ShowDialog(main);
        await Until(() => Find<TextBlock>(ai, "UsageText").Text?.Length > 0);
        await Draw(ai, "tour-ai");
        ai.Close();
        await Until(() => !ai.IsVisible);
        main.Leave();
        Directory.Delete(folder, recursive: true);
    });
}
