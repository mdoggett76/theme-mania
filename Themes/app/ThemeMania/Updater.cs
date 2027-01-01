using ThemeMania.Builder.Library;
using Velopack;
using Velopack.Sources;

namespace ThemeMania;

/// <summary>
/// Keeps Theme Mania up to date from its GitHub releases, through Velopack, the tool that installed it.
/// THEME_MANIA_UPDATE_URL names a folder or an address holding a Velopack release feed instead, to try an update without
/// publishing it.
/// </summary>
public sealed class Updater(Release release)
{
    private UpdateManager? _manager;
    private UpdateInfo? _update;

    /// <summary>The newer version there is; null when there is none, or when Velopack did not install this copy.</summary>
    public async Task<string?> Look()
    {
        var test = Environment.GetEnvironmentVariable("THEME_MANIA_UPDATE_URL");
        _manager = string.IsNullOrEmpty(test)
            ? new UpdateManager(new GithubSource("https://github.com/" + release.Repository, null, prerelease: false))
            : new UpdateManager(test);
        if (!_manager.IsInstalled) return null;
        _update = await _manager.CheckForUpdatesAsync().WaitAsync(TimeSpan.FromSeconds(20));
        return _update?.TargetFullRelease.Version.ToString();
    }

    public Task Download(Action<int> percent) => _manager!.DownloadUpdatesAsync(_update!, percent);

    /// <summary>Hands the update to Velopack, which waits for this program to close, puts it in place and opens it again.</summary>
    public void Install() => _manager!.WaitExitThenApplyUpdates(_update!.TargetFullRelease, silent: false, restart: true);
}
