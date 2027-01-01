using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32;

namespace ThemeMania.Builder.Lighting;

/// <summary>What is used of Logitech's LED SDK. The tests stand in for it.</summary>
public interface ILogitechSdk
{
    bool Take(string name);
    void Target(int devices);
    void SaveCurrent();
    bool Light(int red, int green, int blue);
    void LightKeys(byte[] picture);
    bool LightZone(int device, int zone, int red, int green, int blue);
    void Restore();
    void Shutdown();
}

/// <summary>
/// Logitech lighting, through the small DLL G HUB installs ("Legacy Logitech LED SDK Wrapper DLL"), which passes the calls on to G HUB.
/// The colours are sent again every ten seconds: that brings a mouse that woke up back into line, and is how a restarted G HUB is
/// noticed, as the calls then fail. The SDK is then shut down and taken afresh.
///
/// Logitech does not say whether the SDK is tied to the thread that took it, so every call is made on the Keeper's thread, and one
/// that hangs is left alone. The SDK serves one program at a time: the latest to take it has control.
///
/// Tested on the owner's PC (29 Dec 2026, G HUB 43.8.44, a Lightspeed mouse): the mouse changed only after "Windows Settings" was turned
/// off in G HUB under the device's LIGHTSYNC settings. Windows 11's Dynamic Lighting, while on for a device, takes its lights from G HUB.
/// </summary>
/// <param name="load">gives the SDK; the tests have their own</param>
/// <param name="hubRuns">whether G HUB's background program is running</param>
/// <param name="settle">milliseconds to wait after taking the lights: "do not call LogiLedSetLighting immediately after init"</param>
public sealed class Logitech(LightColours colours, Action<string> log, Func<ILogitechSdk>? load = null, Func<bool>? hubRuns = null, int settle = 500, Func<double>? clock = null)
    : Keeper("Logitech", colours, log, clock)
{
    private const int All = 7, PerKey = 4, Mouse = 3;               // kinds of device, by the SDK's header
    public const int Columns = 21, Rows = 6;

    /// <summary>
    /// Which colour goes to which zone of a mouse. Assumed: the header gives no zone numbers. The colour of the whole device is sent
    /// first and is the main accent, so a mouse with other zones is still lit in a colour of the theme.
    /// </summary>
    private static readonly (int Zone, bool Main)[] MouseZones = [(1, true), (0, false), (2, false)];

    private ILogitechSdk? _sdk;
    private bool _held;

    // ------------------------------------------------------------------ finding G HUB
    /// <summary>The DLL, as G HUB registered it or in G HUB's own folder; null when there is none. Only a full path is ever used.</summary>
    public static string? Find(string? registered, IEnumerable<string> usual) => new[] { registered }.Concat(usual)
        .FirstOrDefault(p => p is { Length: > 0 } && Path.IsPathFullyQualified(p) && p.EndsWith(".dll", StringComparison.OrdinalIgnoreCase) && File.Exists(p));

    public static string? Find() => Find(Registered(), new[] { "ProgramW6432", "ProgramFiles" }.Select(Environment.GetEnvironmentVariable).Append(@"C:\Program Files")
        .Where(folder => !string.IsNullOrEmpty(folder)).Select(folder => Path.Combine(folder!, "LGHUB", "sdks", "sdk_legacy_led_x64.dll")));

    private static string? Registered()
    {
        if (!OperatingSystem.IsWindows()) return null;
        try
        {
            using var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64);
            using var key = machine.OpenSubKey(@"SOFTWARE\Classes\CLSID\{a6519e67-7632-4375-afdf-caa889744403}\ServerBinary");
            return key?.GetValue(null) as string;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.SecurityException) { return null; }
    }

    private static bool HubRuns()
    {
        var found = Process.GetProcessesByName("lghub_agent");
        foreach (var process in found) process.Dispose();
        return found.Length > 0;
    }

    // ------------------------------------------------------------------ keeping
    /// <summary>0 to 255 as the SDK's percentage.</summary>
    public static int Percent(int part) => (int)Math.Round(part * 100 / 255.0, MidpointRounding.ToEven);

    /// <summary>A keyboard lit key by key: four bytes a key (blue, green, red, alpha).</summary>
    public static byte[] Keys(LightColours lit) => [.. lit.Keys(Columns, Rows).SelectMany(c => new[] { (byte)c.B, (byte)c.G, (byte)c.R, (byte)255 })];

    private ILogitechSdk Held(CancellationToken stop)
    {
        try { _sdk ??= load != null ? load() : new LogitechDll(Find() ?? throw new LightsAwayException("G HUB's lighting DLL was not found")); }
        catch (Exception e) when (e is not LightsAwayException) { throw new LightsAwayException($"G HUB's lighting DLL could not be loaded: {e.Message}"); }
        if (_held) return _sdk;
        if (!_sdk.Take("Theme Mania")) throw new LightsAwayException("G HUB did not let Theme Mania take the lights (LogiLedInitWithName failed)");
        _held = true;
        Log("G HUB accepted Theme Mania");
        stop.WaitHandle.WaitOne(settle);
        _sdk.Target(All);
        _sdk.SaveCurrent();
        return _sdk;
    }

    protected override void Send(LightColours lit, CancellationToken stop)
    {
        var sdk = Held(stop);
        sdk.Target(All);
        var (main, other) = (lit.Primary, lit.Secondary);
        if (!sdk.Light(Percent(main.R), Percent(main.G), Percent(main.B))) throw new LightsAwayException("G HUB stopped answering (LogiLedSetLighting failed)");
        sdk.Target(PerKey);
        sdk.LightKeys(Keys(lit));
        sdk.Target(All);
        foreach (var (zone, isMain) in MouseZones)               // a zone the mouse does not have is simply not lit
        {
            var c = isMain ? main : other;
            sdk.LightZone(Mouse, zone, Percent(c.R), Percent(c.G), Percent(c.B));
        }
    }

    protected override bool Failed(Exception problem)
    {
        try { Close(restore: false); }                           // start afresh next time
        catch (Exception e) { Log(e.Message); }
        try { return (hubRuns ?? HubRuns)(); }
        catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { return false; }
    }

    protected override void Release() => Close(restore: true);

    private void Close(bool restore)
    {
        if (!_held) return;
        _held = false;
        if (restore) _sdk!.Restore();
        _sdk!.Shutdown();
    }
}

/// <summary>The DLL itself. The signatures are those of Logitech's header (LogitechLEDLib.h, SDK 9.00).</summary>
public sealed class LogitechDll : ILogitechSdk
{
    [UnmanagedFunctionPointer(CallingConvention.Cdecl, CharSet = CharSet.Ansi)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool Named([MarshalAs(UnmanagedType.LPStr)] string name);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool Plain();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool One(int devices);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool Three(int red, int green, int blue);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool Five(int device, int zone, int red, int green, int blue);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] [return: MarshalAs(UnmanagedType.I1)] private delegate bool Bytes([In] byte[] bytes);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate void Nothing();

    private readonly Named _take;
    private readonly One _target;
    private readonly Plain _save, _restore;
    private readonly Three _light;
    private readonly Bytes _keys;
    private readonly Five _zone;
    private readonly Nothing _shutdown;

    public LogitechDll(string path)
    {
        nint library = NativeLibrary.Load(path);                 // never freed: G HUB's own threads may still be in it
        T Of<T>(string name) where T : Delegate => Marshal.GetDelegateForFunctionPointer<T>(NativeLibrary.GetExport(library, name));
        (_take, _target, _save, _restore) = (Of<Named>("LogiLedInitWithName"), Of<One>("LogiLedSetTargetDevice"), Of<Plain>("LogiLedSaveCurrentLighting"), Of<Plain>("LogiLedRestoreLighting"));
        (_light, _keys, _zone) = (Of<Three>("LogiLedSetLighting"), Of<Bytes>("LogiLedSetLightingFromBitmap"), Of<Five>("LogiLedSetLightingForTargetZone"));
        _shutdown = Of<Nothing>("LogiLedShutdown");
    }

    public bool Take(string name) => _take(name);
    public void Target(int devices) => _target(devices);
    public void SaveCurrent() => _save();
    public bool Light(int red, int green, int blue) => _light(red, green, blue);
    public void LightKeys(byte[] picture) => _keys(picture);
    public bool LightZone(int device, int zone, int red, int green, int blue) => _zone(device, zone, red, green, blue);
    public void Restore() => _restore();
    public void Shutdown() => _shutdown();
}
