// Finds and presses "Apply style to desktop" in the WindowBlinds 11 configuration window (WB11Config.exe).
// WindowBlinds has no command or message that applies a skin, and the button is not a control of its own: it is
// drawn inside the style-details panel (an owner-drawn "Button" child window). So the panel is captured with
// PrintWindow, the button is found by its colour, and a click is posted to the panel at that spot (the real mouse
// is not moved). Loaded by apply_app_choices.ps1 with Add-Type.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text;

public static class WbApply
{
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, EnumProc f, IntPtr l);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    delegate bool EnumProc(IntPtr h, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }

    public static string Log = "";
    public static string SavePath = null;   // debugging: save the captured panel here

    static IntPtr MainWindow(int pid)
    {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            uint p; GetWindowThreadProcessId(h, out p);
            if (p == pid && IsWindowVisible(h)) {
                var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
                if (sb.ToString().StartsWith("WindowBlinds")) { found = h; return false; }
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }

    // the style-details panel: the widest "Button" child in the top third of the window
    static IntPtr Panel(IntPtr main)
    {
        RECT w; GetWindowRect(main, out w);
        IntPtr best = IntPtr.Zero; int bestW = 0;
        EnumChildWindows(main, (h, l) => {
            var sb = new StringBuilder(64); GetClassName(h, sb, 64);
            if (sb.ToString() != "Button" || !IsWindowVisible(h)) return true;
            RECT r; GetWindowRect(h, out r);
            int cw = r.R - r.L;
            if (r.T - w.T < (w.B - w.T) / 3 && cw > (w.R - w.L) / 2 && cw > bestW) { best = h; bestW = cw; }
            return true;
        }, IntPtr.Zero);
        return best;
    }

    static bool Grey(byte b, byte g, byte r)   // the slate grey-blue of the substyle box and the buttons (~120-140,137-150,150-190)
    {
        return r >= 95 && r <= 185 && g + 5 >= r && g - r <= 30 && b + 5 >= g && b - g <= 60;
    }

    // Returns the click point in panel client coordinates, or null. Bands of rows that hold a long grey run are found
    // top to bottom: the first is the substyle box, the second holds "Apply style to desktop" (its longest run) and
    // the narrower "Auto" button beside it.
    static Point? FindButton(IntPtr panel)
    {
        RECT c; GetClientRect(panel, out c);
        int W = c.R - c.L, H = c.B - c.T;
        if (W < 200 || H < 100) { Log = "panel too small"; return null; }
        using (var bmp = new Bitmap(W, H, PixelFormat.Format32bppArgb)) {
            using (var g = Graphics.FromImage(bmp)) {
                IntPtr hdc = g.GetHdc();
                PrintWindow(panel, hdc, 1 | 2);   // client area, full content
                g.ReleaseHdc(hdc);
            }
            if (SavePath != null) bmp.Save(SavePath);
            var data = bmp.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            var px = new byte[data.Stride * H];
            Marshal.Copy(data.Scan0, px, 0, px.Length);
            bmp.UnlockBits(data);
            int minRun = Math.Max(40, W / 12);
            var bands = new List<int[]>();   // y0, y1, x0, x1 (longest run of the band's middle row)
            int bandStart = -1; int[] mid = null;
            for (int y = 0; y <= H; y++) {
                int bestLen = 0, bestX = 0;
                if (y < H) {
                    int start = -1, last = -1;        // a run may jump gaps of up to 10 px (the lettering), not the gap between two buttons
                    for (int x = W / 2; x < W; x++) {   // the details sit in the right half of the panel
                        int i = y * data.Stride + x * 4;
                        if (!Grey(px[i], px[i + 1], px[i + 2])) continue;
                        if (start < 0 || x - last > 10) start = x;
                        last = x;
                        if (last - start + 1 > bestLen) { bestLen = last - start + 1; bestX = start; }
                    }
                }
                if (bestLen >= minRun) {
                    if (bandStart < 0) { bandStart = y; mid = null; }
                    if (mid == null || y - bandStart <= 6) mid = new[] { bestX, bestX + bestLen - 1 };
                } else if (bandStart >= 0) {
                    if (y - bandStart >= 12) bands.Add(new[] { bandStart, y - 1, mid[0], mid[1] });
                    bandStart = -1;
                }
            }
            var sb = new StringBuilder();
            foreach (var b in bands) sb.AppendFormat("[y {0}-{1} x {2}-{3}] ", b[0], b[1], b[2], b[3]);
            Log = "panel " + W + "x" + H + ", grey bands: " + sb;
            if (bands.Count < 2) return null;
            var a = bands[1];
            return new Point((a[2] + a[3]) / 2, (a[0] + a[1]) / 2);
        }
    }

    // press=false only reports where the button is. Returns true when the button was found (and pressed).
    public static bool Run(int pid, bool press)
    {
        IntPtr main = MainWindow(pid);
        if (main == IntPtr.Zero) { Log = "WindowBlinds window not found"; return false; }
        IntPtr panel = Panel(main);
        if (panel == IntPtr.Zero) { Log = "style panel not found"; return false; }
        Point? p = FindButton(panel);
        if (p == null) return false;
        Log += "-> button at " + p.Value.X + "," + p.Value.Y;
        if (!press) return true;
        IntPtr lp = (IntPtr)((p.Value.Y << 16) | (p.Value.X & 0xFFFF));
        PostMessage(panel, 0x0200, IntPtr.Zero, lp);          // mouse move (hover state)
        PostMessage(panel, 0x0201, (IntPtr)1, lp);            // left button down
        System.Threading.Thread.Sleep(80);
        PostMessage(panel, 0x0202, IntPtr.Zero, lp);          // left button up
        return true;
    }
}
