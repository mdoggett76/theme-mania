using System.Diagnostics;
using Avalonia.Controls;
using Avalonia.Media.Imaging;
using Avalonia.Threading;
using Mania.Common.Updates;

namespace ThemeMania;

/// <summary>
/// The start-up screen: the version, the look for a newer one, and filling the library after an update. With no internet,
/// GitHub down or anything else unexpected it says so briefly and the app opens as normal. "Skip this update" opens the app
/// straight away; a download that finishes later is put in place by Velopack the next time the app starts.
/// </summary>
public partial class SplashWindow : Window
{
    private const double RowHeight = 120, PixelsASecond = 28;

    private readonly Stopwatch _shown = Stopwatch.StartNew();
    private readonly DispatcherTimer _drift = new() { Interval = TimeSpan.FromMilliseconds(30) };
    private readonly List<(List<Image> Pictures, double Width, bool Left)> _strips = [];

    public SplashWindow(string version)
    {
        InitializeComponent();
        VersionText.Text = "Version " + version;
        StatusText.Text = "Starting…";
        AddRows(Paths.FindLibrary());
        _drift.Tick += (_, _) => Drift();
        if (_strips.Count > 0) _drift.Start();
        Closed += (_, _) => _drift.Stop();
    }

    private void AddRows(string? library)
    {
        for (int row = 0; library != null && row < 3; row++)
        {
            if (Ui.Picture(Path.Combine(library, "art", $"splash_row{row + 1}.jpg")) is not Bitmap strip) return;      // plain dark, then
            double width = strip.PixelSize.Width * RowHeight / strip.PixelSize.Height;
            var pictures = new List<Image>();
            for (int i = 0; i < 1 + Math.Ceiling(Width / width); i++)
            {
                var picture = new Image { Source = strip, Width = width, Height = RowHeight };
                Canvas.SetTop(picture, row * RowHeight);
                pictures.Add(picture);
                Rows.Children.Add(picture);
            }
            _strips.Add((pictures, width, row != 1));
        }
        Drift();
    }

    /// <summary>Each strip is drawn end to end and wraps, so the movement never jumps.</summary>
    private void Drift()
    {
        foreach (var (pictures, width, left) in _strips)
        {
            double moved = _shown.Elapsed.TotalSeconds * PixelsASecond % width, x = left ? -moved : moved - width;
            for (int i = 0; i < pictures.Count; i++) Canvas.SetLeft(pictures[i], x + i * width);
        }
    }

    /// <summary>Keeps the screen up long enough to read: at least 1.2 seconds from opening, and then a little more.</summary>
    private Task Hold(int extra) => Task.Delay(Math.Max(0, 1200 - (int)_shown.ElapsedMilliseconds) + extra);

    /// <summary>True when a newer version is being installed, and this one has to close.</summary>
    /// <param name="updater">Null when there is to be no look this time.</param>
    public async Task<bool> LookForUpdate(ProgramUpdates? updater)
    {
        if (updater == null)
        {
            await Hold(0);
            return false;
        }
        StatusText.Text = "Checking for updates…";
        string? version;
        try { version = await updater.FindAsync(TimeSpan.FromSeconds(20)); }
        catch (Exception e)
        {
            Log.Write("update: " + e.Message);
            StatusText.Text = "Couldn't reach the update server. Opening anyway…";
            await Hold(1600);
            return false;
        }
        if (version == null)
        {
            StatusText.Text = "You have the latest version.";
            await Hold(500);
            return false;
        }

        var skipped = new TaskCompletionSource();
        SkipButton.Click += (_, _) => skipped.TrySetResult();
        (SkipButton.Opacity, SkipButton.IsEnabled) = (1, true);
        StatusText.Text = $"Downloading version {version}…";
        (Bar.IsIndeterminate, Bar.Value) = (false, 0);
        var download = updater.DownloadAsync(percent => Dispatcher.UIThread.Post(() =>
        {
            if (skipped.Task.IsCompleted) return;
            Bar.Value = percent;
            StatusText.Text = $"Downloading version {version}…  {percent}%";
        }));
        bool finished = await Task.WhenAny(download, skipped.Task) == download;
        (SkipButton.Opacity, SkipButton.IsEnabled) = (0, false);
        if (!finished)
        {
            _ = download.ContinueWith(d => Log.Write("update: " + d.Exception!.InnerException!.Message), TaskContinuationOptions.OnlyOnFaulted);
            return false;
        }
        try
        {
            await download;
            Bar.Value = 100;
            StatusText.Text = $"Installing version {version}…\nTheme Mania will reopen when it's done.";
            await Task.Run(updater.ApplyAfterExit);
            await Task.Delay(600);
            return true;
        }
        catch (Exception e)
        {
            Log.Write("update: " + e.Message);
            StatusText.Text = "The update could not be installed. Opening anyway…";
            await Hold(1600);
            return false;
        }
    }

    /// <summary>Copying the shipped files into the library takes a few seconds the first time. Called from another thread.</summary>
    public void ShowLibraryProgress(int done, int total) => Dispatcher.UIThread.Post(() =>
    {
        StatusText.Text = "Getting the themes ready…";
        Bar.IsIndeterminate = false;
        Bar.Value = 100.0 * done / Math.Max(1, total);
    });
}
