using System.Runtime.InteropServices;

namespace ThemeMania;

/// <summary>A line of the icon's menu; null in the list is a dividing line.</summary>
public sealed record TrayItem(string Label, string Key, bool Ticked = false, bool Enabled = true);

public interface ITrayIcon : IDisposable
{
    void SetTip(string tip);

    /// <summary>A notification from the icon. Windows may keep it back (Do not disturb, a full-screen game).</summary>
    void Notify(string title, string text, bool warning = false);
}

/// <summary>
/// Theme Mania's icon in the notification area. Avalonia's own cannot show a notification, so this talks to Windows directly.
///
/// The icon belongs to a hidden window with its own thread and message loop, so it keeps answering while the interface is busy.
/// `menu` is called on that thread each time the menu is opened; `chosen` and `opened` are called there too, and must only hand
/// the work over. When Explorer restarts (which applying a theme does) every icon is lost; Windows then sends "TaskbarCreated"
/// and the icon is put back. A second copy of the app finds this window by its class name and asks it to show the main window
/// instead of starting again. Both messages are let through from programs that are not running as administrator, since Theme
/// Mania usually is. The class and message names are those of the versions before 3.0, so either finds the other.
/// </summary>
public sealed class TrayIcon : ITrayIcon
{
    private const string WindowClass = "ThemeManiaTray", ShowMessage = "ThemeManiaShowWindow";
    private const uint Callback = 0x8001;                                                  // WM_APP + 1
    private const uint HasMessage = 1, HasIcon = 2, HasTip = 4, HasInfo = 16;
    private const uint Add = 0, Modify = 1, Delete = 2;

    private readonly Func<IReadOnlyList<TrayItem?>> _menu;
    private readonly Action<string> _chosen;
    private readonly Action _opened;
    private readonly WndProc _procedure;                                                   // kept, or it would be collected while Windows holds it
    private readonly ManualResetEventSlim _ready = new();
    private readonly Thread _thread;
    private readonly uint _taskbarCreated = RegisterWindowMessage("TaskbarCreated"), _show = RegisterWindowMessage(ShowMessage);
    private IntPtr _window, _icon;
    private string _tip;
    private bool _added;

    private TrayIcon(string tip, Func<IReadOnlyList<TrayItem?>> menu, Action<string> chosen, Action opened)
    {
        (_tip, _menu, _chosen, _opened) = (tip, menu, chosen, opened);
        _procedure = Handle;
        _thread = new Thread(Run) { IsBackground = true, Name = "tray" };
        _thread.SetApartmentState(ApartmentState.STA);
        _thread.Start();
    }

    /// <summary>Shows the icon; null when Windows does not take it.</summary>
    public static TrayIcon? Show(string tip, Func<IReadOnlyList<TrayItem?>> menu, Action<string> chosen, Action opened)
    {
        var icon = new TrayIcon(tip, menu, chosen, opened);
        icon._ready.Wait(5000);
        if (icon._added) return icon;
        Log.Write("the notification-area icon could not be shown");
        icon.Dispose();
        return null;
    }

    private void Run()
    {
        var module = GetModuleHandle(null);
        var definition = new WNDCLASS { lpfnWndProc = Marshal.GetFunctionPointerForDelegate(_procedure), hInstance = module, lpszClassName = WindowClass };
        try
        {
            if (RegisterClass(ref definition) == 0) return;
            _window = CreateWindowEx(0, WindowClass, "Theme Mania", 0, 0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, module, IntPtr.Zero);
            if (_window == IntPtr.Zero) return;
            foreach (var message in new[] { _taskbarCreated, _show }) ChangeWindowMessageFilterEx(_window, message, 1, IntPtr.Zero);
            bool own = ExtractIconEx(Environment.ProcessPath ?? "", 0, IntPtr.Zero, out _icon, 1) > 0 && _icon != IntPtr.Zero;
            if (!own) _icon = LoadIcon(IntPtr.Zero, 32512);                                // Windows' plain program icon
            AddIcon();
            _ready.Set();
            while (GetMessage(out MSG message, IntPtr.Zero, 0, 0) > 0)
            {
                TranslateMessage(ref message);
                DispatchMessage(ref message);
            }
            if (own) DestroyIcon(_icon);
        }
        finally
        {
            _window = IntPtr.Zero;
            UnregisterClass(WindowClass, module);
            _ready.Set();
        }
    }

    private NOTIFYICONDATA Data(uint flags) => new()
    {
        cbSize = Marshal.SizeOf<NOTIFYICONDATA>(), hWnd = _window, uID = 1, uFlags = flags, uCallbackMessage = Callback, hIcon = _icon,
        szTip = Cut(_tip, 127), szInfo = "", szInfoTitle = "",
    };

    private static string Cut(string text, int length) => text.Length <= length ? text : text[..(length - 1)] + "…";

    private void AddIcon()
    {
        var data = Data(HasMessage | HasIcon | HasTip);
        _added = Shell_NotifyIcon(Add, ref data);
    }

    public void SetTip(string tip)
    {
        if (_window == IntPtr.Zero || tip == _tip) return;
        _tip = tip;
        var data = Data(HasTip);
        Shell_NotifyIcon(Modify, ref data);
    }

    public void Notify(string title, string text, bool warning = false)
    {
        if (_window == IntPtr.Zero) return;
        var data = Data(HasInfo);
        data.szInfoTitle = Cut(title, 63);
        data.szInfo = Cut(text, 255);
        data.dwInfoFlags = warning ? 2u : 1u;
        Shell_NotifyIcon(Modify, ref data);
    }

    private IntPtr Handle(IntPtr window, uint message, IntPtr w, IntPtr l)
    {
        try
        {
            if (message == Callback)
            {
                switch ((uint)(l.ToInt64() & 0xFFFF))
                {
                    case 0x0205 or 0x007B: ShowMenu(); break;                              // WM_RBUTTONUP, WM_CONTEXTMENU
                    case 0x0202 or 0x0405: _opened(); break;                               // WM_LBUTTONUP, the notification was clicked
                }
                return IntPtr.Zero;
            }
            if (message == _taskbarCreated) { AddIcon(); return IntPtr.Zero; }
            if (message == _show) { _opened(); return IntPtr.Zero; }
            if (message == 0x0010) { DestroyWindow(window); return IntPtr.Zero; }          // WM_CLOSE
            if (message == 0x0002)                                                         // WM_DESTROY
            {
                var data = Data(0);
                Shell_NotifyIcon(Delete, ref data);
                PostQuitMessage(0);
                return IntPtr.Zero;
            }
        }
        catch (Exception e) { Log.Write(e); }                                              // an error must not escape into Windows
        return DefWindowProc(window, message, w, l);
    }

    private void ShowMenu()
    {
        var items = _menu();
        var menu = CreatePopupMenu();
        try
        {
            for (int i = 0; i < items.Count; i++)
                if (items[i] is { } item)
                    AppendMenu(menu, (item.Ticked ? 0x0008u : 0) | (item.Enabled ? 0 : 0x0001u), i + 1, item.Label.Replace("&", "&&"));
                else AppendMenu(menu, 0x0800, 0, null);
            GetCursorPos(out POINT at);
            SetForegroundWindow(_window);                                                  // or it would not close when clicked away from
            int picked = TrackPopupMenu(menu, 0x0100 | 0x0080 | 0x0002, at.X, at.Y, 0, _window, IntPtr.Zero);
            PostMessage(_window, 0, IntPtr.Zero, IntPtr.Zero);
            if (picked > 0 && items[picked - 1] is { } choice) _chosen(choice.Key);
        }
        finally { DestroyMenu(menu); }
    }

    public void Dispose()
    {
        if (_window != IntPtr.Zero) PostMessage(_window, 0x0010, IntPtr.Zero, IntPtr.Zero);
        if (Thread.CurrentThread != _thread) _thread.Join(3000);
    }

    // -------------------------------------------------- a second copy of the app
    /// <summary>Is a copy of the app already in the notification area?</summary>
    public static bool IsRunning => OperatingSystem.IsWindows() && FindWindow(WindowClass, null) != IntPtr.Zero;

    /// <summary>If a copy is already in the notification area, asks it to show its window. True when asked.</summary>
    public static bool SignalRunning()
    {
        if (!OperatingSystem.IsWindows() || FindWindow(WindowClass, null) is var window && window == IntPtr.Zero) return false;
        GetWindowThreadProcessId(window, out int process);
        AllowSetForegroundWindow(process);                                                 // so that it may come to the front
        return PostMessage(window, RegisterWindowMessage(ShowMessage), IntPtr.Zero, IntPtr.Zero);
    }

    // -------------------------------------------------- Windows
    private delegate IntPtr WndProc(IntPtr window, uint message, IntPtr w, IntPtr l);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct WNDCLASS
    {
        public uint style;
        public IntPtr lpfnWndProc;
        public int cbClsExtra, cbWndExtra;
        public IntPtr hInstance, hIcon, hCursor, hbrBackground;
        public string? lpszMenuName;
        public string lpszClassName;
    }

    [StructLayout(LayoutKind.Sequential)] private struct POINT { public int X, Y; }

    [StructLayout(LayoutKind.Sequential)]
    private struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam, lParam; public uint time; public POINT pt; }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct NOTIFYICONDATA
    {
        public int cbSize;
        public IntPtr hWnd;
        public uint uID, uFlags, uCallbackMessage;
        public IntPtr hIcon;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string szTip;
        public uint dwState, dwStateMask;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string szInfo;
        public uint uVersion;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string szInfoTitle;
        public uint dwInfoFlags;
        public Guid guidItem;
        public IntPtr hBalloonIcon;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern ushort RegisterClass(ref WNDCLASS definition);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern bool UnregisterClass(string name, IntPtr module);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr CreateWindowEx(uint extended, string name, string title, uint style, int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr module, IntPtr data);
    [DllImport("user32.dll")] private static extern bool DestroyWindow(IntPtr window);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr DefWindowProc(IntPtr window, uint message, IntPtr w, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetMessage(out MSG message, IntPtr window, uint first, uint last);
    [DllImport("user32.dll")] private static extern bool TranslateMessage(ref MSG message);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr DispatchMessage(ref MSG message);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern bool PostMessage(IntPtr window, uint message, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] private static extern void PostQuitMessage(int code);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern uint RegisterWindowMessage(string name);
    [DllImport("user32.dll")] private static extern bool ChangeWindowMessageFilterEx(IntPtr window, uint message, uint action, IntPtr status);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr FindWindow(string name, string? title);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr window, out int process);
    [DllImport("user32.dll")] private static extern bool AllowSetForegroundWindow(int process);
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] private static extern bool GetCursorPos(out POINT at);
    [DllImport("user32.dll")] private static extern IntPtr LoadIcon(IntPtr module, IntPtr name);
    [DllImport("user32.dll")] private static extern bool DestroyIcon(IntPtr icon);
    [DllImport("user32.dll")] private static extern IntPtr CreatePopupMenu();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern bool AppendMenu(IntPtr menu, uint flags, nint id, string? text);
    [DllImport("user32.dll")] private static extern int TrackPopupMenu(IntPtr menu, uint flags, int x, int y, int reserved, IntPtr window, IntPtr area);
    [DllImport("user32.dll")] private static extern bool DestroyMenu(IntPtr menu);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] private static extern IntPtr GetModuleHandle(string? name);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)] private static extern bool Shell_NotifyIcon(uint what, ref NOTIFYICONDATA data);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)] private static extern uint ExtractIconEx(string file, int index, IntPtr large, out IntPtr small, uint count);
}
