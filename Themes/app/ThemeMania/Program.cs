using Avalonia;
using Avalonia.Controls;
using Velopack;

namespace ThemeMania;

/// <summary>
/// Theme Mania: pick a theme, see which apps on this PC can take it, tick the ones you want, Apply.
///
///   --tray        the Startup shortcut: start in the notification area, with no window
///   --no-admin    don't ask for administrator rights (folder and drive icons then stay as they are)
///   --no-update   don't look for a newer version
/// </summary>
public static class Program
{
    [STAThread]
    public static void Main(string[] args)
    {
        // Velopack starts the program with its own switches after an install, an update and before an uninstall: this
        // answers those and leaves. It has to come before anything else.
        VelopackApp.Build().OnBeforeUninstallFastCallback(_ =>
        {
            try { Autostart.Set(false); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            Library.Remove(Paths.InstalledLibrary());
        }).Run();

        Log.Open();
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Log.Write(e.ExceptionObject.ToString() ?? "");
        if (Environment.GetEnvironmentVariable("THEME_MANIA_TEST_EXIT") == "library")       // packaging tests: fill the library, say where it is
        {
            App.FillLibrary(null);
            Console.WriteLine($"library: {Paths.FindLibrary()}");
            return;
        }

        // A copy already in the notification area is asked to show its window.
        bool inTray = args.Contains(Autostart.Argument);
        if (inTray ? TrayIcon.IsRunning : TrayIcon.SignalRunning()) return;
        // Not at every sign-in: the copy in the notification area asks when its window is opened.
        if (!inTray && OperatingSystem.IsWindows() && !Pc.Administrator && !args.Contains("--no-admin"))
        {
            new Pc("").RestartAsAdmin(args);
            return;
        }
        BuildAvaloniaApp().StartWithClassicDesktopLifetime(args, ShutdownMode.OnExplicitShutdown);
    }

    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UsePlatformDetect().LogToTrace();
}
