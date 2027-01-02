using ThemeMania.Builder.Library;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using Avalonia.Threading;
using Mania.Common.Suite;
using Mania.Common.Updates;

namespace ThemeMania;

public partial class App : Application
{
    public override void Initialize()
    {
        AvaloniaXamlLoader.Load(this);
        Look.WearPlain(this);
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop) Start(desktop, desktop.Args ?? []);
        base.OnFrameworkInitializationCompleted();
    }

    private static async void Start(IClassicDesktopStyleApplicationLifetime desktop, string[] args)
    {
        var dialogs = new Dialogs();
        Dispatcher.UIThread.UnhandledException += (_, problem) =>
        {
            problem.Handled = true;
            Log.Write(problem.Exception);
            var words = $"Something went wrong:\n\n{problem.Exception.Message}\n\nDetails are in ThemeMania.log in {Paths.LogFolder}.";
            if (desktop.MainWindow is { IsVisible: true } window) _ = dialogs.Tell(window, words, warning: true);
        };

        bool inTray = args.Contains(Autostart.Argument);
        SplashWindow? splash = null;
        try
        {
            var release = Release.Load(Paths.FindLibrary());
            // THEME_MANIA_UPDATE_URL names a folder or an address holding a Velopack release feed instead of GitHub, to try an
            // update without publishing it.
            var updates = new ProgramUpdates(
                new GitHubUpdates("https://github.com/" + release.Repository, feed: Environment.GetEnvironmentVariable("THEME_MANIA_UPDATE_URL")),
                new UpdateSettings(SharedFolder.Default, "theme-mania"));
            bool check = Paths.Installed && !args.Contains("--no-update");
            if (!inTray)
            {
                splash = new SplashWindow(release.Version);
                splash.Show();
                if (await splash.LookForUpdate(check && updates.WantedAtStart ? updates : null))
                {
                    desktop.Shutdown();                      // Velopack puts the new version in place and opens it again
                    return;
                }
            }
            await Task.Run(() => FillLibrary(splash == null ? null : splash.ShowLibraryProgress));
            if (Paths.FindLibrary() is not { } library) throw new FileNotFoundException("Setup-Theme.ps1 was not found: Theme Mania's library is missing. Install Theme Mania again.");

            var engine = new Engine(library);
            desktop.Exit += (_, _) => engine.Dispose();
            engine.KeepOllama();
            _ = Task.Run(() =>
            {
                if (Paths.Installed) Autostart.Refresh();
                // The other Mania programs can see that Theme Mania is here, and read its themes.
                if (Paths.Installed) new ManiaSuite(SharedFolder.Default).Register("theme-mania", "Theme Mania", release.Version, Environment.ProcessPath ?? "");
            });
            var window = new MainWindow(library, release, new AppSettings(), engine, new Pc(library), dialogs);
            desktop.MainWindow = null;                       // it is shown by StartUp, or not at all in the notification area
            window.Quit = () => desktop.Shutdown();
            window.Updates = updates;
            window.StartUp(inTray, args);
            if (!inTray) desktop.MainWindow = window;
            if (check) updates.Watch(startedHidden: inTray);
        }
        catch (Exception e)
        {
            Log.Write(e);
            var message = new MessageWindow("Theme Mania", e.Message, true, null) { WindowStartupLocation = WindowStartupLocation.CenterScreen };
            message.Closed += (_, _) => desktop.Shutdown(1);
            message.Show();
        }
        finally { splash?.Close(); }
    }

    /// <summary>The installed program after an install or an update: copies the library files it ships over the library.</summary>
    public static void FillLibrary(Action<int, int>? progress)
    {
        if (!Paths.Installed || !Directory.Exists(Paths.Shipped)) return;
        string library = Paths.InstalledLibrary(), version = Release.Load(null).Version;
        if (!Library.NeedsSync(library, version)) return;
        var failed = Library.Sync(Paths.Shipped, library, version, progress);
        if (failed.Count > 0) Log.Write($"library: {failed.Count} file(s) were in use and are tried again next time: {string.Join(", ", failed.Take(5))}");
    }
}
