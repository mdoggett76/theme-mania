// ThemeMania.scr - one screensaver for every Theme Mania theme: it plays the applied theme's backdrop video.
//
// Built by app\ThemeMania.Builder (ScreensaverStep.cs) with the C# compiler that ships with Windows (.NET Framework 4, csc.exe):
//     csc /target:winexe /platform:anycpu /out:ThemeMania.scr ThemeMania.cs
// A .scr is an ordinary program that Windows starts with one of these:
//     /s            run full screen (what Windows does when the PC has been idle)
//     /p <hwnd>     draw inside the small preview monitor of the Screen Saver Settings window (picture only)
//     /c            settings (there are none: a short message)
// and, for testing only (never used by Windows):
//     /w [seconds]  a small window in the corner of the main screen for a few seconds (default 5), then exit:
//                   one window for each connected screen, side by side, each showing what that screen would show.
//                   It does not take the focus and does not close on mouse or keyboard.
//     /ini <file>   read this settings file instead of screensaver.ini beside the program
//     /shot <png>   with /w: save a picture of the window shortly before it closes
//     /log <file>   with /w: write what the player reported (state, position) once a second, and why it closed
//     /input        with /w: also close on mouse movement, a key or a click, exactly as /s does (to test that)
//
// What to play comes from screensaver.ini beside the program (written by the Screensaver part of Setup-Theme.ps1,
// by ThemeManiaBuilder.exe), so one program serves every theme:
//     Theme=Aqua
//     Video=D:\...\Aqua Backdrop.mp4       the looping backdrop video (optional)
//     Picture=D:\...\lockscreen_2560x1440.jpg   shown until the video starts, and alone if there is no video
//     Background=03141F                    colour behind the picture (RRGGBB)
//     Monitors=all                         all = the video on every screen; primary = the video on the main
//                                          screen and the plain background colour on the others
// The video is played without sound by the Windows Media Player component that is part of Windows, set to repeat.
// If that component is missing (Windows "N" editions without the Media Feature Pack) the picture is shown instead.
// It closes on any key, a mouse click, or when the mouse moves more than a few pixels.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("Theme Mania screensaver")]
[assembly: AssemblyDescription("Plays the backdrop video of the Theme Mania theme that is applied")]
[assembly: AssemblyProduct("Theme Mania")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace ThemeManiaSaver
{
    enum Mode { Full, Preview, Config, Window }

    class Settings
    {
        public string Theme = "";
        public string Video = "";
        public string Picture = "";
        public Color Background = Color.Black;
        public bool AllMonitors = true;

        public static Settings Load(string file)
        {
            Settings s = new Settings();
            if (file == null || !File.Exists(file)) return s;
            foreach (string raw in File.ReadAllLines(file, Encoding.UTF8))
            {
                string line = raw.Trim();
                int eq = line.IndexOf('=');
                if (eq <= 0 || line.StartsWith(";") || line.StartsWith("#") || line.StartsWith("[")) continue;
                string key = line.Substring(0, eq).Trim().ToLowerInvariant();
                string value = line.Substring(eq + 1).Trim();
                if (key == "theme") s.Theme = value;
                else if (key == "video") s.Video = value;
                else if (key == "picture") s.Picture = value;
                else if (key == "monitors") s.AllMonitors = value.ToLowerInvariant() != "primary";
                else if (key == "background")
                {
                    try
                    {
                        int rgb = Convert.ToInt32(value.TrimStart('#'), 16);
                        s.Background = Color.FromArgb((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255);
                    }
                    catch (Exception) { }
                }
            }
            return s;
        }
    }

    // The Windows Media Player component, hosted without any extra library: the program talks to it late-bound.
    class WmpHost : AxHost
    {
        public WmpHost() : base("6bf52a52-394a-11d3-b153-00c04f79faa6") { }
        public object Player { get { return GetOcx(); } }
    }

    static class Native
    {
        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int Left, Top, Right, Bottom; }
        [StructLayout(LayoutKind.Sequential)]
        public struct LASTINPUTINFO { public uint cbSize; public uint dwTime; }

        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] public static extern IntPtr SetParent(IntPtr child, IntPtr parent);
        [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hwnd, out RECT rect);
        [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hwnd);
        [DllImport("user32.dll")] public static extern bool GetLastInputInfo(ref LASTINPUTINFO info);
        [DllImport("user32.dll", EntryPoint = "GetWindowLong")] public static extern int GetWindowLong(IntPtr hwnd, int index);
        [DllImport("user32.dll", EntryPoint = "SetWindowLong")] public static extern int SetWindowLong(IntPtr hwnd, int index, int value);

        public static uint LastInput()
        {
            LASTINPUTINFO i = new LASTINPUTINFO();
            i.cbSize = (uint)Marshal.SizeOf(typeof(LASTINPUTINFO));
            return GetLastInputInfo(ref i) ? i.dwTime : 0;
        }
    }

    class SaverForm : Form
    {
        readonly Mode mode;
        readonly Settings settings;
        readonly bool wantVideo;
        Image picture;
        WmpHost host;
        dynamic player;
        public string PlayerError = "";

        public SaverForm(Rectangle bounds, Mode mode, Settings settings, bool wantVideo)
        {
            this.mode = mode;
            this.settings = settings;
            this.wantVideo = wantVideo;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Bounds = bounds;
            BackColor = settings.Background;
            ShowInTaskbar = false;
            TopMost = mode != Mode.Preview;
            Text = "Theme Mania screensaver";
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            KeyPreview = true;
            if (wantVideo || mode == Mode.Preview) LoadPicture();
        }

        // the test window must not take the focus from whatever its owner is doing
        protected override bool ShowWithoutActivation { get { return mode == Mode.Window; } }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                if (mode == Mode.Window) cp.ExStyle |= 0x08000000 | 0x00000080;      // WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW
                return cp;
            }
        }

        void LoadPicture()
        {
            try
            {
                if (settings.Picture != "" && File.Exists(settings.Picture))
                    picture = Image.FromStream(new MemoryStream(File.ReadAllBytes(settings.Picture)));   // the file is not kept open
            }
            catch (Exception) { picture = null; }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(settings.Background);
            if (picture == null) return;
            // fill the screen, keeping the picture's shape (the overhang is cut off equally on both sides)
            double scale = Math.Max((double)ClientSize.Width / picture.Width, (double)ClientSize.Height / picture.Height);
            int w = (int)Math.Ceiling(picture.Width * scale), h = (int)Math.Ceiling(picture.Height * scale);
            e.Graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBilinear;
            e.Graphics.DrawImage(picture, (ClientSize.Width - w) / 2, (ClientSize.Height - h) / 2, w, h);
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (wantVideo && mode != Mode.Preview && settings.Video != "" && File.Exists(settings.Video)) StartVideo();
        }

        void StartVideo()
        {
            try
            {
                host = new WmpHost();
                ((System.ComponentModel.ISupportInitialize)host).BeginInit();
                host.Bounds = new Rectangle(0, 0, 1, 1);         // out of the way until the first frame is showing
                host.TabStop = false;
                Controls.Add(host);
                ((System.ComponentModel.ISupportInitialize)host).EndInit();
                host.Enabled = false;                            // a disabled control passes mouse and keys to this window
                player = host.Player;
                player.uiMode = "none";
                player.stretchToFit = true;
                player.enableContextMenu = false;
                player.enabled = false;
                player.settings.autoStart = true;
                player.settings.mute = true;
                player.settings.volume = 0;
                player.settings.setMode("loop", true);
                player.URL = settings.Video;
            }
            catch (Exception ex)
            {
                PlayerError = ex.GetType().Name + ": " + ex.Message;
                player = null;
                if (host != null) { try { Controls.Remove(host); host.Dispose(); } catch (Exception) { } host = null; }
            }
        }

        // 3 = playing (Windows Media Player's own numbering); 0 when there is no player
        public int PlayState { get { try { return player == null ? 0 : (int)player.playState; } catch (Exception) { return -1; } } }
        public double Position { get { try { return player == null ? 0 : (double)player.controls.currentPosition; } catch (Exception) { return -1; } } }
        public double Duration { get { try { return player == null ? 0 : (double)player.currentMedia.duration; } catch (Exception) { return -1; } } }

        int ticks;
        public void Tick()                                       // ten times a second
        {
            if (player == null) return;
            ticks++;
            int state = PlayState;
            bool covering = host.Width > 1;
            // show the video once it is really running (or after 4 seconds whatever it says), the picture until then
            if (!covering && ((state == 3 && Position > 0.05) || ticks > 40)) host.Bounds = ClientRectangle;
            // repeat is on, but should the player stop anyway (1 = stopped, 8 = ended), start it again
            if ((state == 1 || state == 8) && ticks % 10 == 0) { try { player.controls.play(); } catch (Exception) { } }
        }

        public void StopVideo()
        {
            try { if (player != null) player.controls.stop(); } catch (Exception) { }
            try { if (host != null) host.Dispose(); } catch (Exception) { }
            player = null; host = null;
        }
    }

    static class Program
    {
        static List<SaverForm> forms = new List<SaverForm>();
        static Point startMouse;
        static Point lastMouse;
        static uint lastInput;
        static DateTime started;

        [STAThread]
        static int Main(string[] args)
        {
            Mode mode = Mode.Config;
            IntPtr previewParent = IntPtr.Zero;
            double seconds = 5;
            string ini = null, shot = null, log = null;
            bool closeOnInput = false;
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i].Trim().ToLowerInvariant();
                string value = null;
                int colon = a.IndexOf(':');
                if (a.Length > 2 && colon == 2) { value = a.Substring(3); a = a.Substring(0, 2); }
                if (a == "/ini" || a == "-ini") { if (i + 1 < args.Length) ini = args[++i]; }
                else if (a == "/shot" || a == "-shot") { if (i + 1 < args.Length) shot = args[++i]; }
                else if (a == "/log" || a == "-log") { if (i + 1 < args.Length) log = args[++i]; }
                else if (a == "/input" || a == "-input") closeOnInput = true;
                else if (a == "/s" || a == "-s") mode = Mode.Full;
                else if (a == "/c" || a == "-c") mode = Mode.Config;
                else if (a == "/p" || a == "-p" || a == "/l" || a == "-l")
                {
                    mode = Mode.Preview;
                    if (value == null && i + 1 < args.Length) value = args[++i];
                    long h;
                    if (value != null && long.TryParse(value, out h)) previewParent = new IntPtr(h);
                }
                else if (a == "/w" || a == "-w")
                {
                    mode = Mode.Window;
                    double n;
                    if (value == null && i + 1 < args.Length && double.TryParse(args[i + 1], out n)) value = args[++i];
                    if (value != null && double.TryParse(value, out n)) seconds = Math.Max(1, Math.Min(60, n));
                }
            }
            try { Native.SetProcessDPIAware(); } catch (Exception) { }
            Application.EnableVisualStyles();
            if (ini == null) ini = Path.Combine(Path.GetDirectoryName(Application.ExecutablePath), "screensaver.ini");
            Settings settings = Settings.Load(ini);

            if (mode == Mode.Config)
            {
                string what = settings.Theme != "" ? "It is set to the " + settings.Theme + " theme." : "No theme has been applied to it yet.";
                MessageBox.Show("This screensaver plays the animated backdrop of your Theme Mania theme, without sound.\n\n" + what +
                                "\n\nThere is nothing to set here: apply a theme's Screensaver item in Theme Mania to change it.",
                                "Theme Mania screensaver", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return 0;
            }
            if (mode == Mode.Preview)
            {
                if (previewParent == IntPtr.Zero || !Native.IsWindow(previewParent)) return 1;
                Native.RECT rc;
                Native.GetClientRect(previewParent, out rc);
                SaverForm f = new SaverForm(new Rectangle(0, 0, rc.Right - rc.Left, rc.Bottom - rc.Top), mode, settings, false);
                Native.SetParent(f.Handle, previewParent);
                Native.SetWindowLong(f.Handle, -16, Native.GetWindowLong(f.Handle, -16) | 0x40000000);   // WS_CHILD: closes with the settings window
                f.Location = new Point(0, 0);
                Timer watch = new Timer();
                watch.Interval = 500;
                watch.Tick += delegate { if (!Native.IsWindow(previewParent)) Application.Exit(); };
                watch.Start();
                Application.Run(f);
                return 0;
            }

            started = DateTime.Now;
            if (mode == Mode.Window)
            {
                Rectangle area = Screen.PrimaryScreen.WorkingArea;
                // one small window per connected screen, side by side on the main screen, each treated as its screen would be
                Screen[] all = Screen.AllScreens;
                for (int k = 0; k < all.Length && k < 3; k++)
                {
                    Rectangle r = new Rectangle(area.Right - (640 + 12) * (k + 1) - 12, area.Bottom - 360 - 24, 640, 360);
                    forms.Add(new SaverForm(r, mode, settings, settings.AllMonitors || all[k].Primary));
                }
            }
            else
            {
                foreach (Screen sc in Screen.AllScreens)
                    forms.Add(new SaverForm(sc.Bounds, mode, settings, settings.AllMonitors || sc.Primary));
                Cursor.Hide();
            }
            foreach (SaverForm f in forms)
            {
                if (mode == Mode.Full || closeOnInput)
                {
                    f.KeyDown += delegate { Quit("a key"); };
                    f.MouseDown += delegate { Quit("a mouse click"); };
                    f.MouseWheel += delegate { Quit("the mouse wheel"); };
                }
                f.FormClosed += delegate { Quit("its window closed"); };
                f.Show();
            }
            startMouse = lastMouse = Cursor.Position;
            lastInput = Native.LastInput();

            StringBuilder logText = new StringBuilder();
            bool shotDone = false;
            Timer timer = new Timer();
            timer.Interval = 100;
            int beats = 0;
            timer.Tick += delegate
            {
                beats++;
                foreach (SaverForm f in forms) f.Tick();
                double run = (DateTime.Now - started).TotalSeconds;
                if (mode == Mode.Full || closeOnInput)
                {
                    // Leave on mouse movement of more than a few pixels, or on any key or click. Keys and clicks are also
                    // seen here (not only by the windows' own events) in case the video player has the keyboard: Windows'
                    // "last input" time moved on while the mouse stayed exactly where it was.
                    Point now = Cursor.Position;
                    uint input = Native.LastInput();
                    bool moved = Math.Abs(now.X - startMouse.X) > 8 || Math.Abs(now.Y - startMouse.Y) > 8;
                    bool keyed = input != lastInput && now == lastMouse && run > 0.5;
                    lastMouse = now; lastInput = input;
                    if (moved) Quit("the mouse moved");
                    else if (keyed) Quit("a key or a click (seen through Windows' last-input time)");
                }
                if (mode == Mode.Window)
                {
                    SaverForm f = forms[0];
                    if (beats % 10 == 0)
                        for (int k = 0; k < forms.Count; k++)
                            logText.AppendFormat("{0:0.0}s  window {5}  state={1}  position={2:0.00}  duration={3:0.00}  {4}\r\n", run, forms[k].PlayState, forms[k].Position, forms[k].Duration, forms[k].PlayerError, k + 1);
                    if (shot != null && !shotDone && run >= seconds - 1.2)
                    {
                        shotDone = true;
                        try
                        {
                            Rectangle allForms = f.Bounds;
                            foreach (SaverForm other in forms) allForms = Rectangle.Union(allForms, other.Bounds);
                            using (Bitmap b = new Bitmap(allForms.Width, allForms.Height))
                            {
                                using (Graphics g = Graphics.FromImage(b)) g.CopyFromScreen(allForms.Location, Point.Empty, allForms.Size);
                                b.Save(shot, ImageFormat.Png);
                            }
                        }
                        catch (Exception ex) { logText.AppendLine("screenshot failed: " + ex.Message); }
                    }
                    if (run >= seconds) Quit("its time was up");
                }
            };
            timer.Start();
            Application.Run();
            if (log != null)
            {
                try
                {
                    File.WriteAllText(log, "theme=" + settings.Theme + "\r\nvideo=" + settings.Video + "\r\npicture=" + settings.Picture +
                                      "\r\nscreens=" + Screen.AllScreens.Length + "\r\n" + logText +
                                      string.Format("closed after {0:0.0}s because: {1}\r\n", (DateTime.Now - started).TotalSeconds, quitReason), Encoding.UTF8);
                }
                catch (Exception) { }
            }
            return 0;
        }

        static bool quitting;
        static string quitReason = "";
        static void Quit(string why)
        {
            if (quitting) return;
            quitting = true;
            quitReason = why;
            foreach (SaverForm f in forms) f.StopVideo();
            Cursor.Show();
            Application.ExitThread();
        }
    }
}
