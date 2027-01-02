using Avalonia.Controls;
using Avalonia.Interactivity;

namespace ThemeMania;

/// <summary>The theme creator's buttons: making, editing, importing, exporting and deleting the user's own themes.</summary>
public partial class MainWindow
{
    private const string ThemeKind = "Theme Mania theme", ThemeEnding = ".tmtheme";

    private Task Tell(string text, bool warning = false) => _dialogs.Tell(this, text, warning);

    private async Task<bool> IsFree()
    {
        if (Applying == null) return true;
        await Tell("Wait until the theme has finished being applied.");
        return false;
    }

    /// <summary>Reads the built themes again and selects one (or the first).</summary>
    private void Reload(string? select = null)
    {
        var themes = ThemeInfo.Built(_library);
        if (themes.Count == 0) return;
        _themes = themes;
        ShowThemes(select);
        RefreshCatalogue().Watch();
    }

    /// <summary>Retro Mania and System Mania can wear the user's themes too, from a list the engine writes.</summary>
    private async Task RefreshCatalogue()
    {
        try { await _engine.Ask("refresh_catalogue"); }
        catch (Exception e) when (e is EngineException or OperationCanceledException) { Log.Write("suite: " + e.Message); }
    }

    private async void Settings_Click(object? sender, RoutedEventArgs e)
    {
        if (await new SettingsWindow(_engine, _pc, _dialogs, this).ShowDialog<bool?>(this) == true) RestartToUpdate();
    }

    private void Preview_Click(object? sender, RoutedEventArgs e) => Preview().Watch();

    private async Task Preview()
    {
        if (await new PreviewWindow(_engine, Selected, Applying == null).ShowDialog<bool?>(this) == true) await Apply();
    }

    private async void Create_Click(object? sender, RoutedEventArgs e)
    {
        if (await IsFree()) await Create(null);
    }

    private async void Edit_Click(object? sender, RoutedEventArgs e)
    {
        if (await IsFree() && Selected.Mine) await Create(Selected.Slug);
    }

    /// <summary>Opens the theme creator. Whatever is built there is selected afterwards.</summary>
    private async Task Create(string? edit, bool imported = false, bool atBuild = false)
    {
        CreatorWindow window;
        try { window = await CreatorWindow.Open(_engine, _pc, _dialogs, edit, imported, atBuild); }
        catch (EngineException e)
        {
            await Tell(e.Words, warning: true);
            return;
        }
        if (await window.ShowDialog<string?>(this) is { } built) Reload(built);
    }

    private async void Delete_Click(object? sender, RoutedEventArgs e)
    {
        var theme = Selected;
        if (!await IsFree() || !theme.Mine) return;
        if (!await _dialogs.Ask(this, "Delete this theme?",
                $"Delete {theme.Name}?\n\nThe theme and everything built for it are removed from Theme Mania, and this cannot be undone here (Export… first " +
                "to keep a copy).\n\nDeleting does not undo what is already applied to this PC. If this theme is in use, apply another theme afterwards.",
                safeIsNo: true)) return;
        try { await _engine.Ask("delete_theme", new { slug = theme.Slug }); }
        catch (EngineException problem) { await Tell($"{theme.Name} could not be deleted completely:\n\n{problem.Message}", warning: true); }
        Reload();
    }

    private async void Export_Click(object? sender, RoutedEventArgs e)
    {
        var theme = Selected;
        if (!theme.Mine || await _dialogs.Save(this, "Export this theme", theme.Name + ThemeEnding, ThemeKind, ThemeEnding) is not { } file) return;
        try { await _engine.Ask("export_theme", new { slug = theme.Slug, file }); }
        catch (EngineException problem)
        {
            await Tell($"{theme.Name} could not be exported:\n\n{problem.Message}", warning: true);
            return;
        }
        await Tell($"{theme.Name} was saved as:\n\n{file}\n\nThe file holds the theme's colours and its picture or video. Import… on another PC with Theme Mania brings it in.");
    }

    private async void Import_Click(object? sender, RoutedEventArgs e)
    {
        if (await IsFree() && await _dialogs.Open(this, "Import a theme", ThemeKind, [ThemeEnding]) is { } file) await Import(file);
    }

    public async Task Import(string file)
    {
        bool replace = false;
        while (true)
        {
            try
            {
                var slug = (await _engine.Ask("import_theme", new { file, replace }))!.GetValue<string>();
                // One that took the place of the user's own is kept whatever happens; a new one goes again if it is never built.
                await Create(slug, imported: !replace, atBuild: true);
                return;
            }
            catch (EngineException e) when (!replace && e.Message.Contains("already have a theme"))
            {
                if (!await _dialogs.Ask(this, "Theme Mania", $"{e.Message}\n\nReplace your theme with the one in the file?", safeIsNo: true)) return;
                replace = true;
            }
            catch (EngineException e)
            {
                await Tell(e.Words, warning: true);
                return;
            }
        }
    }
}
