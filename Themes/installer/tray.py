"""The notification-area ("system tray") icon, made with the Windows API through ctypes: no extra package.

    icon = TrayIcon(icon_file, "Theme Mania", menu=fn, on_command=fn, on_open=fn).start()
    icon.balloon("Theme Mania", "Glacial has been applied.")     a toast from the icon
    icon.set_tip("Theme Mania: Glacial")                         the words shown when the pointer rests on it
    icon.stop()

The icon belongs to a hidden window that has its own thread and message loop, so it keeps answering while the Tk
thread is busy. `menu()` is called on that thread each time the menu is opened and returns the items:

    [("Glacial", "theme:glacial", True, True), None, ("Open Theme Mania", "open", False, True), ...]
      label       key              ticked enabled  (None is a dividing line)

Choosing an item calls on_command(key); clicking the icon calls on_open(). Both are called ON THE TRAY THREAD:
they must not touch Tk, only hand the work over (app_features.py puts it on a queue the Tk thread reads).

When Explorer restarts (which applying a theme does) every icon is lost; Windows then sends "TaskbarCreated" and
the icon is put back. A second copy of the app finds this window by its class name and asks it to show the main
window instead of starting again (signal_running). Both messages are let through from programs that are not
running as administrator, since Theme Mania usually is.

Also here: screen_is_busy(), which asks Windows whether a full-screen application or a presentation has the screen.
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading

WINDOW_CLASS = "ThemeManiaTray"
SHOW_MESSAGE = "ThemeManiaShowWindow"

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WM_DESTROY, WM_CLOSE, WM_NULL, WM_CONTEXTMENU = 0x0002, 0x0010, 0x0000, 0x007B
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_USER, WM_APP = 0x0202, 0x0203, 0x0205, 0x0400, 0x8000
WM_TRAY = WM_APP + 1
NIN_BALLOONUSERCLICK = WM_USER + 5
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x01, 0x02, 0x04, 0x10
NIIF_INFO, NIIF_WARNING = 0x01, 0x02
MF_STRING, MF_GRAYED, MF_CHECKED, MF_SEPARATOR, MF_BYPOSITION = 0x0000, 0x0001, 0x0008, 0x0800, 0x0400
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x0002, 0x0080, 0x0100
IMAGE_ICON, LR_LOADFROMFILE, SM_CXSMICON, SM_CYSMICON, IDI_APPLICATION = 1, 0x0010, 49, 50, 32512
MSGFLT_ALLOW = 1


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD),
                ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256), ("uVersion", wt.UINT),
                ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD), ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]


def _api(dll, name, restype, *argtypes):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = restype, argtypes
    return fn


DefWindowProcW = _api(user32, "DefWindowProcW", LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
RegisterClassW = _api(user32, "RegisterClassW", wt.ATOM, ctypes.POINTER(WNDCLASSW))
CreateWindowExW = _api(user32, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
DestroyWindow = _api(user32, "DestroyWindow", wt.BOOL, wt.HWND)
GetMessageW = _api(user32, "GetMessageW", ctypes.c_int, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
TranslateMessage = _api(user32, "TranslateMessage", wt.BOOL, ctypes.POINTER(wt.MSG))
DispatchMessageW = _api(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(wt.MSG))
PostMessageW = _api(user32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
PostQuitMessage = _api(user32, "PostQuitMessage", None, ctypes.c_int)
RegisterWindowMessageW = _api(user32, "RegisterWindowMessageW", wt.UINT, wt.LPCWSTR)
ChangeWindowMessageFilterEx = _api(user32, "ChangeWindowMessageFilterEx", wt.BOOL, wt.HWND, wt.UINT, wt.DWORD, wt.LPVOID)
FindWindowW = _api(user32, "FindWindowW", wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
GetWindowThreadProcessId = _api(user32, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
AllowSetForegroundWindow = _api(user32, "AllowSetForegroundWindow", wt.BOOL, wt.DWORD)
SetForegroundWindow = _api(user32, "SetForegroundWindow", wt.BOOL, wt.HWND)
GetCursorPos = _api(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
GetSystemMetrics = _api(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
LoadImageW = _api(user32, "LoadImageW", wt.HANDLE, wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT)
LoadIconW = _api(user32, "LoadIconW", wt.HICON, wt.HINSTANCE, wt.LPVOID)
DestroyIcon = _api(user32, "DestroyIcon", wt.BOOL, wt.HICON)
CreatePopupMenu = _api(user32, "CreatePopupMenu", wt.HMENU)
AppendMenuW = _api(user32, "AppendMenuW", wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
DestroyMenu = _api(user32, "DestroyMenu", wt.BOOL, wt.HMENU)
TrackPopupMenu = _api(user32, "TrackPopupMenu", ctypes.c_int, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                      wt.HWND, wt.LPVOID)
GetMenuItemCount = _api(user32, "GetMenuItemCount", ctypes.c_int, wt.HMENU)
GetMenuStringW = _api(user32, "GetMenuStringW", ctypes.c_int, wt.HMENU, wt.UINT, wt.LPWSTR, ctypes.c_int, wt.UINT)
GetMenuState = _api(user32, "GetMenuState", wt.UINT, wt.HMENU, wt.UINT, wt.UINT)
GetModuleHandleW = _api(kernel32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
Shell_NotifyIconW = _api(shell32, "Shell_NotifyIconW", wt.BOOL, wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
ExtractIconExW = _api(shell32, "ExtractIconExW", wt.UINT, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.HICON),
                      ctypes.POINTER(wt.HICON), wt.UINT)
SHQueryUserNotificationState = _api(shell32, "SHQueryUserNotificationState", ctypes.c_long, ctypes.POINTER(ctypes.c_int))

_icons = {}                          # window handle -> TrayIcon
_classes = {}                        # class name -> its WNDCLASSW (kept so the window procedure stays alive)


def _wndproc(hwnd, msg, wparam, lparam):
    icon = _icons.get(hwnd)
    if icon is not None:
        try:
            if icon._handle(msg, wparam, lparam):
                return 0
        except Exception:  # noqa: BLE001  (an error must not escape into Windows)
            import traceback
            traceback.print_exc()
    return DefWindowProcW(hwnd, msg, wparam, lparam)


_proc = WNDPROC(_wndproc)


def load_icon(path=None):
    """The small icon from an .ico file or an .exe; Windows' plain program icon when there is neither."""
    cx, cy = GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON)
    if path and os.path.exists(path):
        if path.lower().endswith(".ico"):
            h = LoadImageW(None, path, IMAGE_ICON, cx, cy, LR_LOADFROMFILE)
            if h:
                return h, True
        else:
            small = wt.HICON()
            if ExtractIconExW(path, 0, None, ctypes.byref(small), 1) and small.value:
                return small.value, True
    return LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION)), False


class TrayIcon:
    def __init__(self, icon_file, tip, menu, on_command, on_open=None, window_class=WINDOW_CLASS):
        self.icon_file, self.tip = icon_file, tip
        self.menu, self.on_command, self.on_open = menu, on_command, on_open
        self.window_class = window_class
        self.hwnd = None
        self.added = False                               # Windows accepted the icon
        self.error = None
        self._ready = threading.Event()
        self._thread = None
        self._hicon, self._own_icon = None, False
        self._taskbar_created = RegisterWindowMessageW("TaskbarCreated")
        self._show = RegisterWindowMessageW(SHOW_MESSAGE)
        self._notify = Shell_NotifyIconW                 # the tests stand in for this to read what would be sent

    # -------------------------------------------------- starting and stopping
    def start(self, timeout=5.0):
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return self

    def stop(self, timeout=3.0):
        if self.hwnd:
            PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout)

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive() and self.hwnd)

    def _run(self):
        try:
            hinst = GetModuleHandleW(None)
            if self.window_class not in _classes:
                wc = WNDCLASSW()
                wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = _proc, hinst, self.window_class
                if not RegisterClassW(ctypes.byref(wc)):
                    raise ctypes.WinError(ctypes.get_last_error())
                _classes[self.window_class] = wc
            hwnd = CreateWindowExW(0, self.window_class, "Theme Mania", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self.hwnd = hwnd
            _icons[hwnd] = self
            for m in (self._taskbar_created, self._show):
                ChangeWindowMessageFilterEx(hwnd, m, MSGFLT_ALLOW, None)
            self._hicon, self._own_icon = load_icon(self.icon_file)
            self._add()
        except Exception as e:  # noqa: BLE001
            self.error = e
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            TranslateMessage(ctypes.byref(msg))
            DispatchMessageW(ctypes.byref(msg))
        _icons.pop(hwnd, None)
        if self._own_icon and self._hicon:
            DestroyIcon(self._hicon)
        self.hwnd = None

    # -------------------------------------------------- the icon
    def _data(self, flags=0):
        d = NOTIFYICONDATAW()
        d.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        d.hWnd, d.uID, d.uFlags = self.hwnd, 1, flags
        return d

    def _add(self):
        d = self._data(NIF_MESSAGE | NIF_ICON | NIF_TIP)
        d.uCallbackMessage, d.hIcon, d.szTip = WM_TRAY, self._hicon, self.tip[:127]
        self.added = bool(self._notify(NIM_ADD, ctypes.byref(d)))
        return self.added

    def set_tip(self, tip):
        self.tip = tip
        if not self.hwnd:
            return False
        d = self._data(NIF_TIP)
        d.szTip = tip[:127]
        return bool(self._notify(NIM_MODIFY, ctypes.byref(d)))

    def balloon(self, title, text, warning=False):
        """A toast from the icon. Windows may keep it back (Do not disturb, a full-screen game): the words on the
        icon (set_tip) are the record that stays."""
        if not self.hwnd:
            return False
        d = self._data(NIF_INFO)
        d.szInfoTitle, d.szInfo = title[:63], text[:255]
        d.dwInfoFlags = NIIF_WARNING if warning else NIIF_INFO
        return bool(self._notify(NIM_MODIFY, ctypes.byref(d)))

    # -------------------------------------------------- messages (on the tray thread)
    def _handle(self, msg, wparam, lparam):
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self.show_menu()
            elif event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, NIN_BALLOONUSERCLICK) and self.on_open:
                self.on_open()
            return True
        if msg == self._taskbar_created:                 # Explorer has restarted: the icon has to be put back
            self._add()
            return True
        if msg == self._show:                            # a second copy of the app was started
            if self.on_open:
                self.on_open()
            return True
        if msg == WM_CLOSE:
            DestroyWindow(self.hwnd)
            return True
        if msg == WM_DESTROY:
            self._notify(NIM_DELETE, ctypes.byref(self._data()))
            self.added = False
            PostQuitMessage(0)
            return True
        return False

    # -------------------------------------------------- the menu
    def build_menu(self):
        """The popup menu as Windows has it, and which key each of its ids stands for. DestroyMenu it afterwards."""
        hmenu = CreatePopupMenu()
        keys = {}
        for n, item in enumerate(self.menu() or []):
            if item is None:
                AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                continue
            label, key, ticked, enabled = item
            keys[1000 + n] = key
            AppendMenuW(hmenu, MF_STRING | (MF_CHECKED if ticked else 0) | (0 if enabled else MF_GRAYED), 1000 + n,
                        label.replace("&", "&&"))
        return hmenu, keys

    def show_menu(self):
        hmenu, keys = self.build_menu()
        try:
            at = wt.POINT()
            GetCursorPos(ctypes.byref(at))
            SetForegroundWindow(self.hwnd)               # or the menu would not close when clicked away from
            chosen = TrackPopupMenu(hmenu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD, at.x, at.y, 0, self.hwnd, None)
            PostMessageW(self.hwnd, WM_NULL, 0, 0)
        finally:
            DestroyMenu(hmenu)
        if chosen in keys:
            self.on_command(keys[chosen])


def read_menu(hmenu):
    """[(label, ticked, enabled) or None for a dividing line] as Windows holds the menu (for the tests)."""
    out = []
    for i in range(GetMenuItemCount(hmenu)):
        state = GetMenuState(hmenu, i, MF_BYPOSITION)
        if state & MF_SEPARATOR:
            out.append(None)
            continue
        buf = ctypes.create_unicode_buffer(256)
        GetMenuStringW(hmenu, i, buf, 256, MF_BYPOSITION)
        out.append((buf.value.replace("&&", "&"), bool(state & MF_CHECKED), not state & MF_GRAYED))
    return out


def is_running(window_class=WINDOW_CLASS):
    """Is a copy of the app already in the notification area?"""
    return bool(FindWindowW(window_class, None))


def signal_running(window_class=WINDOW_CLASS):
    """If a copy of the app is already in the notification area, ask it to show its window. True when asked."""
    hwnd = FindWindowW(window_class, None)
    if not hwnd:
        return False
    pid = wt.DWORD()
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    AllowSetForegroundWindow(pid.value)                  # so that it may come to the front
    return bool(PostMessageW(hwnd, RegisterWindowMessageW(SHOW_MESSAGE), 0, 0))


# what SHQueryUserNotificationState answers: 2 a full-screen application, 3 a full-screen game (Direct3D),
# 4 a presentation. (1 no one signed in or the screen saver, 5 normal, 6 the first hour of a new PC, 7 a Store app.)
BUSY_STATES = (2, 3, 4)


def notification_state():
    state = ctypes.c_int(0)
    if SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return 0
    return state.value


def screen_is_busy(state=None):
    """True while a full-screen application, a full-screen game or a presentation has the screen."""
    return (notification_state() if state is None else state) in BUSY_STATES
