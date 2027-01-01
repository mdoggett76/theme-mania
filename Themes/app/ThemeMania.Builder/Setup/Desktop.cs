using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Text.Json;
using System.Text.Json.Nodes;
using Microsoft.Win32;

namespace ThemeMania.Builder.Setup;

/// <summary>
/// The few things the LockScreen and Screensaver parts ask of Windows: three text values under HKCU\Control Panel\Desktop,
/// the policy that can override them, the main screen's size, a short (no spaces) form of a path, and telling Windows the
/// values changed.
/// </summary>
public interface IDesktop
{
    string? Get(string name);
    string? Policy(string name);
    void Set(string name, string value);
    void Delete(string name);
    (int Width, int Height) Screen { get; }
    string ShortPath(string path);

    /// <summary>Tells the running Windows session (the registry alone is only read at sign-in).</summary>
    void Notify(bool active, int? wait);
}

[SupportedOSPlatform("windows")]
public sealed partial class WindowsDesktop : IDesktop
{
    private const string Key = @"Control Panel\Desktop", PolicyKey = @"Software\Policies\Microsoft\Windows\Control Panel\Desktop";

    private static string? Read(string key, string name)
    {
        using var k = Registry.CurrentUser.OpenSubKey(key);
        return k?.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames)?.ToString();
    }

    public string? Get(string name) => Read(Key, name);
    public string? Policy(string name) => Read(PolicyKey, name);

    public void Set(string name, string value)
    {
        using var k = Registry.CurrentUser.CreateSubKey(Key);
        k.SetValue(name, value, RegistryValueKind.String);
    }

    public void Delete(string name)
    {
        using var k = Registry.CurrentUser.OpenSubKey(Key, writable: true);
        k?.DeleteValue(name, throwOnMissingValue: false);
    }

    public (int Width, int Height) Screen
    {
        get
        {
            SetProcessDPIAware();
            return (GetSystemMetrics(0), GetSystemMetrics(1));
        }
    }

    public string ShortPath(string path)
    {
        var buffer = new char[1024];
        int length = GetShortPathName(path, buffer, buffer.Length);
        return length > 0 && length < buffer.Length ? new string(buffer, 0, length) : path;
    }

    public void Notify(bool active, int? wait)
    {
        SystemParametersInfo(0x0011, active ? 1 : 0, 0, 0x02);                 // SPI_SETSCREENSAVEACTIVE, send change
        if (wait is > 0 and var seconds) SystemParametersInfo(0x000F, seconds, 0, 0x02);      // SPI_SETSCREENSAVETIMEOUT
    }

    [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int index);
    [DllImport("user32.dll", EntryPoint = "SystemParametersInfoW")] private static extern bool SystemParametersInfo(int action, int number, nint data, int how);
    [DllImport("kernel32.dll", EntryPoint = "GetShortPathNameW", CharSet = CharSet.Unicode)] private static extern int GetShortPathName(string path, [Out] char[] buffer, int length);
}

/// <summary>A stand-in for tests, kept in a JSON file: {"values": {...}, "policy": {...}, "screen": [w, h], "short": true, "calls": [...]}.</summary>
public sealed class FileDesktop(string path) : IDesktop
{
    private JsonObject Load() => File.Exists(path) ? JsonNode.Parse(File.ReadAllText(path))!.AsObject() : [];
    private string? Value(string part, string name) => (Load()[part] as JsonObject)?[name]?.GetValue<string>();

    private void Change(JsonArray call, Action<JsonObject>? change = null)
    {
        var all = Load();
        change?.Invoke((JsonObject)(all["values"] ??= new JsonObject()));
        ((JsonArray)(all["calls"] ??= new JsonArray())).Add((JsonNode)call);
        File.WriteAllText(path, all.ToJsonString());
    }

    public string? Get(string name) => Value("values", name);
    public string? Policy(string name) => Value("policy", name);
    public void Set(string name, string value) => Change(["set", name, value], v => v[name] = value);
    public void Delete(string name) => Change(["delete", name], v => v.Remove(name));
    public (int Width, int Height) Screen => Load()["screen"] is JsonArray s ? (s[0]!.GetValue<int>(), s[1]!.GetValue<int>()) : (2560, 1440);
    public string ShortPath(string path) => Load()["short"]?.GetValueKind() == JsonValueKind.True ? path.Replace(' ', '~') : path;
    public void Notify(bool active, int? wait) => Change(["notify", active, wait]);
}
