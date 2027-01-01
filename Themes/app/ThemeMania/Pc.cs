using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using ThemeMania.Builder.Setup;

namespace ThemeMania;

/// <summary>One line of "Apps on this PC", as Setup-Theme.ps1 -Check gives it.</summary>
/// <param name="PromptBlocked">Windows Terminal only: where PowerShell's execution policy would leave the coloured prompt line out.</param>
public sealed record PartRow(string Part, string Label, bool Installed, bool Ready, string Note, string PromptBlocked = "");

/// <summary>
/// Everything Theme Mania does to, or asks of, this PC, apart from the engine's work. The tests use one that touches nothing.
/// The changes themselves are made by Setup-Theme.ps1, the same script used by hand, so the two can't drift apart.
/// </summary>
public class Pc(string library)
{
    /// <summary>The order the list shows the parts in: how Windows looks first, then the programs. Others follow, in the script's order.</summary>
    private static readonly string[] Order =
    [
        "WindowBlinds", "Accent", "DeskScapes", "LockScreen", "Screensaver", "CursorFX", "Icons", "Fences", "Sounds", "Terminal",
        "Edge", "Chrome", "Firefox", "Opus", "VSCode", "NotepadPP", "Steam",
    ];

    // -------------------------------------------------- Setup-Theme.ps1
    private ProcessStartInfo Setup(IEnumerable<string> args)
    {
        var start = new ProcessStartInfo("powershell.exe")
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = library,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
        };
        foreach (var arg in new[] { "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", Path.Combine(library, "Setup-Theme.ps1") }.Concat(args))
            start.ArgumentList.Add(arg);
        if (Engine.Packaged is { } python)
        {
            start.Environment["THEME_PYTHON"] = python;                                        // so the PC needs no Python of its own
            start.Environment["THEME_BUILDER"] = Path.Combine(Paths.Program, "ThemeManiaBuilder.exe");
        }
        return start;
    }

    /// <summary>Which parts are installed and ready for a theme. Changes nothing.</summary>
    public virtual async Task<IReadOnlyList<PartRow>> Check(string slug)
    {
        var extra = (Environment.GetEnvironmentVariable("THEME_CHECK_ARGS") ?? "").Split(' ', StringSplitOptions.RemoveEmptyEntries);   // testing
        var start = Setup(["-Theme", slug, "-Check", .. extra]);
        var printed = await Task.Run(async () =>
        {
            using var process = Process.Start(start)!;
            process.StandardInput.Close();
            var output = process.StandardOutput.ReadToEndAsync();
            var errors = process.StandardError.ReadToEndAsync();
            using var limit = new CancellationTokenSource(TimeSpan.FromMinutes(3));
            try { await process.WaitForExitAsync(limit.Token); }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                throw new TimeoutException("it took more than three minutes");
            }
            var text = await output;
            return text.Contains('{') ? text : throw new InvalidDataException((await errors).Trim() is { Length: > 0 } said ? said : "the check gave no answer");
        });
        return ReadCheck(printed);
    }

    public static IReadOnlyList<PartRow> ReadCheck(string printed)
    {
        var parts = JsonNode.Parse(printed[printed.IndexOf('{')..])!["parts"]!;
        static bool Yes(JsonNode? n) => n is JsonValue v && v.TryGetValue(out bool b) && b;
        // PowerShell writes a list of one as the thing itself
        return (parts as JsonArray)?.OfType<JsonObject>().Select(Row)
            .OrderBy(r => Array.IndexOf(Order, r.Part) is >= 0 and var place ? place : Order.Length).ToList() ?? [Row(parts.AsObject())];

        static PartRow Row(JsonObject p) => new(p["part"]!.GetValue<string>(), p["label"]?.ToString() ?? p["part"]!.ToString(), Yes(p["installed"]),
            Yes(p["ready"]), p["note"]?.ToString() ?? "", p["promptBlocked"]?.ToString() ?? "");
    }

    /// <summary>Runs the setup for these parts, handing over each line it prints. Returns its exit code (0: it worked).</summary>
    public virtual async Task<int> Apply(string slug, IReadOnlyList<string> parts, bool mainScreenOnly, int? screensaverDelay, bool closeApps, Action<string> line)
    {
        var start = Setup(ApplyArguments(slug, parts, mainScreenOnly, screensaverDelay, closeApps));
        start.StandardOutputEncoding = start.StandardErrorEncoding = Encoding.UTF8;
        var home = SynchronizationContext.Current;
        void Hand(object _, DataReceivedEventArgs e)
        {
            if (e.Data is not { } text) return;
            if (home != null) home.Post(_ => line(text), null);
            else line(text);
        }
        using var process = new Process { StartInfo = start };
        process.OutputDataReceived += Hand;
        process.ErrorDataReceived += Hand;
        await Task.Run(process.Start);
        process.StandardInput.Close();
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        await process.WaitForExitAsync();
        return process.ExitCode;
    }

    public static IReadOnlyList<string> ApplyArguments(string slug, IReadOnlyList<string> parts, bool mainScreenOnly, int? screensaverDelay, bool closeApps)
    {
        List<string> args = ["-Theme", slug, "-NoElevate", "-Only", string.Join(',', parts)];
        if (mainScreenOnly) args.AddRange(["-Monitors", "primary"]);
        if (screensaverDelay is { } minutes && parts.Contains("Screensaver"))
            args.AddRange(["-ScreensaverDelay", minutes == 0 ? "never" : minutes.ToString(CultureInfo.InvariantCulture)]);
        if (closeApps) args.Add("-CloseApps");
        return args;
    }

    // -------------------------------------------------- what is open
    private static readonly (string Part, string Process, string Name)[] MustClose =
        [("Steam", "steam", "Steam"), ("Edge", "msedge", "Edge")];

    /// <summary>The programs that are open and must close for these parts to be themed.</summary>
    public virtual IReadOnlyList<string> OpenPrograms(IReadOnlyCollection<string> parts) =>
        MustClose.Where(m => parts.Contains(m.Part) && IsOpen(m.Process)).Select(m => m.Name).ToList();

    private static bool IsOpen(string name)
    {
        var found = Process.GetProcessesByName(name);
        try
        {
            // A background service of the same name (in the Services session) is not an open app.
            return found.Any(p => { try { return p.SessionId != 0; } catch (Exception e) when (e is InvalidOperationException or Win32Exception) { return false; } });
        }
        finally { foreach (var p in found) p.Dispose(); }
    }

    /// <summary>A full-screen application, a full-screen game or a presentation has the screen.</summary>
    public virtual bool ScreenIsBusy => OperatingSystem.IsWindows() && SHQueryUserNotificationState(out int state) == 0 && state is (2 or 3 or 4);

    public virtual int ScreenCount => OperatingSystem.IsWindows() ? GetSystemMetrics(80 /* SM_CMONITORS */) : 1;

    // -------------------------------------------------- the screensaver
    /// <summary>When the screensaver starts, as Windows has it now.</summary>
    public virtual ScreensaverDelay ScreensaverDelay => OperatingSystem.IsWindows() ? DesktopParts.Delay(new WindowsDesktop()) : new(false, null, false, false);

    /// <summary>Changes it at once. Zero is never.</summary>
    public virtual void SetScreensaverDelay(int minutes)
    {
        if (OperatingSystem.IsWindows()) DesktopParts.SetDelay(new WindowsDesktop(), minutes);
    }

    // -------------------------------------------------- administrator rights
    /// <summary>Folder and drive icons need administrator rights.</summary>
    public virtual bool IsAdmin => Administrator;

    public static bool Administrator { get; } =
        OperatingSystem.IsWindows() && new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);

    /// <summary>Starts another copy with administrator rights (Windows asks the user). False when the user says no.</summary>
    public virtual bool RestartAsAdmin(IEnumerable<string> args)
    {
        var start = new ProcessStartInfo(Environment.ProcessPath!) { UseShellExecute = true, Verb = "runas" };
        foreach (var arg in args) start.ArgumentList.Add(arg);
        try
        {
            Process.Start(start)?.Dispose();
            return true;
        }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException) { return false; }
    }

    // -------------------------------------------------- start with Windows
    public virtual bool StartsWithWindows => Autostart.IsEnabled;

    /// <summary>Makes or removes the Startup shortcut. Throws an IOException that says why when it cannot.</summary>
    public virtual Task StartWithWindows(bool on) => Task.Run(() => Autostart.Set(on));

    // -------------------------------------------------- the notification area
    public virtual ITrayIcon? ShowTrayIcon(string tip, Func<IReadOnlyList<TrayItem?>> menu, Action<string> chosen, Action opened) =>
        OperatingSystem.IsWindows() ? TrayIcon.Show(tip, menu, chosen, opened) : null;

    public virtual void OpenPage(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var page) || page.Scheme is not ("https" or "http")) return;
        try { Process.Start(new ProcessStartInfo(page.AbsoluteUri) { UseShellExecute = true })?.Dispose(); }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException) { Log.Write($"{url}: {e.Message}"); }
    }

    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int which);
    [DllImport("shell32.dll")] private static extern int SHQueryUserNotificationState(out int state);
}

/// <summary>
/// Start with Windows: a shortcut to Theme Mania, with --tray, in the user's own Startup folder. Nothing is written to the
/// registry. THEME_MANIA_STARTUP names another folder (for tests).
/// </summary>
public static class Autostart
{
    public const string Argument = "--tray";

    public static string Folder => Environment.GetEnvironmentVariable("THEME_MANIA_STARTUP") is { Length: > 0 } named
        ? named : Environment.GetFolderPath(Environment.SpecialFolder.Startup);

    public static string Shortcut => Path.Combine(Folder, "Theme Mania.lnk");

    public static bool IsEnabled => File.Exists(Shortcut);

    public static void Set(bool on)
    {
        if (!on)
        {
            File.Delete(Shortcut);
            return;
        }
        Directory.CreateDirectory(Folder);
        string exe = Environment.ProcessPath!;
        ((IPersistFile)Fill(new ShellLink(), exe)).Save(Shortcut, true);
        if (!IsEnabled) throw new IOException("the shortcut was not made");
    }

    private static object Fill(object link, string exe)
    {
        var shell = (IShellLink)link;
        shell.SetPath(exe);
        shell.SetArguments(Argument);
        shell.SetWorkingDirectory(Path.GetDirectoryName(exe)!);
        shell.SetDescription("Theme Mania");
        shell.SetIconLocation(exe, 0);
        shell.SetShowCmd(7);                               // minimised: no window flashes up
        return link;
    }

    /// <summary>The program the shortcut starts; null when there is none or it can't be read.</summary>
    public static string? Target
    {
        get
        {
            if (!OperatingSystem.IsWindows() || !IsEnabled) return null;
            try
            {
                var link = new ShellLink();
                ((IPersistFile)link).Load(Shortcut, 0);
                var path = new StringBuilder(1024);
                ((IShellLink)link).GetPath(path, path.Capacity, IntPtr.Zero, 0);
                return path.ToString();
            }
            catch (Exception e) when (e is COMException or IOException or InvalidCastException) { return null; }
        }
    }

    /// <summary>The shortcut names the program: points it at this copy if it names another (the program has moved).</summary>
    public static void Refresh()
    {
        try
        {
            if (Target is { } was && !was.Equals(Environment.ProcessPath, StringComparison.OrdinalIgnoreCase)) Set(true);
        }
        catch (Exception e) when (e is COMException or IOException or UnauthorizedAccessException) { Log.Write("Startup shortcut: " + e.Message); }
    }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    private class ShellLink;

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
    private interface IShellLink
    {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder file, int length, IntPtr findData, uint flags);
        void GetIDList(out IntPtr list);
        void SetIDList(IntPtr list);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder name, int length);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder folder, int length);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string folder);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder args, int length);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string args);
        void GetHotkey(out short key);
        void SetHotkey(short key);
        void GetShowCmd(out int show);
        void SetShowCmd(int show);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, out int index);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
        void Resolve(IntPtr window, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string file);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("0000010b-0000-0000-C000-000000000046")]
    private interface IPersistFile
    {
        void GetClassID(out Guid id);
        [PreserveSig] int IsDirty();
        void Load([MarshalAs(UnmanagedType.LPWStr)] string file, uint mode);
        void Save([MarshalAs(UnmanagedType.LPWStr)] string file, [MarshalAs(UnmanagedType.Bool)] bool remember);
        void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string file);
        void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string file);
    }
}
