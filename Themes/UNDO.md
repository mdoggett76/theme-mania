# Undoing a theme

Every run of `Setup-Theme.ps1` copies what it is about to replace into
`backups\setup_<theme>_<date-time>\`, together with `setup_log.txt`.

Switching the apps (`engine\apply_app_choices.ps1`, which the setup also runs) saves WindowBlinds', DeskScapes',
CursorFX's and Fences' settings first, as `.reg` files. They go in the setup's backup folder, or in
`backups\apps_<theme>_<date-time>\` when the script is run on its own. To restore one, close the app and double-click
its `.reg` file. For Fences, restart Explorer afterwards.

## Quickest: switch back to the previous theme

Switching back covers every part the script sets: the accent, icons, sounds, Terminal, Steam, Retro Mania, System Mania, the
lock screen picture and the screensaver's video.

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor
```

The setup switches DeskScapes, CursorFX and Fences itself. It opens WindowBlinds with the theme selected, ready
for one click, and opens Edge's extensions page for the theme swap.

## Back to Windows' own look, part by part

| Part | How |
|---|---|
| Window skin | WindowBlinds > pick any other style, or turn WindowBlinds off |
| Windows accent | `engine\set_accent.ps1 -Restore -From "<setup backup folder>"` (the folder holds `accent_hkcu.reg` and `dwm_hkcu.reg`) |
| Backdrop / cursor | DeskScapes / CursorFX > pick another |
| Icons | For each part, run `engine\apply_icons.ps1 -Theme <theme> -Part <part> -Restore`. The parts are `user`, `navpane`, `shellitems`, `extra`, `extra2`, `extra3` and `extra4`. Run `admin` and `knownfolders` from an administrator window. Add `-RegistryOnly` for the parts whose state file name ends in `_registry`. Then run `engine\fix_taskbar_pins.ps1 -Theme <theme> -Restore`. The original values are in `C:\Users\Public\Documents\Theme Icons\state_*.json` |
| Sounds | `engine\install_sounds.ps1 -Theme <theme> -Restore` (switches to Windows Default; the theme's scheme stays selectable) |
| Windows Terminal | Copy `...LocalState_settings.json` from the setup backup folder back over Terminal's `settings.json`, or pick another colour scheme in Terminal's settings |
| PowerShell prompt line | Delete `ThemeManiaPrompt.ps1` in `Documents\WindowsPowerShell` (and `Documents\PowerShell` if you use PowerShell 7). The line in the profile beside it then does nothing; delete that line too if you like |
| Steam | Steam > Millennium > Themes > pick another (or the default). The previous `config.json` is in the backup folder |
| Retro Mania | Retro Mania > Themes > pick another. The theme it used before is noted in `retromania_theme.txt` in the backup folder |
| System Mania | System Mania > Theme > pick another. The theme it used before is noted in `systemmania_theme.txt` in the backup folder |
| Edge | `edge://extensions` > remove the theme, and remove "Theme Mania field colours" (only needed while a Theme Mania skin is applied) |
| Chrome | `chrome://extensions` > remove the theme and "Theme Mania field colours". The setup itself changes nothing in Chrome |
| Firefox | In the profile folder (`about:support` > Profile Folder > Open Folder), with Firefox closed: delete the line `@import url("theme-mania.css");` from `chrome\userChrome.css` and `@import url("theme-mania-content.css");` from `chrome\userContent.css`, and delete the block between `// >>> Theme Mania` and `// <<< Theme Mania` in `user.js`. Or copy `...user.js`, `...userChrome.css` and `...userContent.css` back from `backups\app_themes_<date-time>\` (files that did not exist before have no copy there: delete them). Firefox remembers the three preferences after the block is gone: in `about:config`, reset `browser.theme.toolbar-theme` and `ui.use_standins_for_native_colors` (and `toolkit.legacyUserProfileCustomizations.stylesheets` if you have no style sheets of your own) |
| VS Code | Pick another theme with Ctrl+K Ctrl+T, or copy `...settings.json` back from `backups\app_themes_<date-time>\`. To remove the extension: Extensions view > Theme Mania <Name> > Uninstall (or delete the `theme-mania.theme-mania-<theme>-1.0.0` folder in `%USERPROFILE%\.vscode\extensions` while VS Code is closed) |
| Lock screen picture | `powershell -ExecutionPolicy Bypass -File engine\set_lockscreen.ps1 -Restore -From "<setup backup folder>"` sets the picture that was showing before (`lockscreen_previous.jpg` in that folder; `lockscreen_previous.json` beside it says where it came from and whether Windows Spotlight was on). Or choose any picture in Settings > Personalisation > Lock screen. If Spotlight was on before, choose **Windows spotlight** there to have it back: the script cannot switch Spotlight on. If the backup folder has no `lockscreen_previous.jpg`, Windows did not hand the old picture out: choose one in Settings |
| Screensaver | `python -I engine\win_install.py screensaver --restore` puts back the screensaver that was set before (from `%LOCALAPPDATA%\ThemeMania\Screensaver\previous.json`; "none" if there was none) and its wait. Or: Settings > Personalisation > Lock screen > Screen saver > pick another, or (None). A wait of 10 minutes that the setup set because there was none stays; change it in the same window. The folder `%LOCALAPPDATA%\ThemeMania\Screensaver` (the program, `screensaver.ini`, `previous.json`) can then be deleted. `screensaver_previous.json` in the setup backup folder holds the same old values |
| Backdrop on one screen only (`-Monitors primary`) | DeskScapes' settings were saved first as `deskscapes.reg` and `deskscapes_videosample.reg` in the setup backup folder: close DeskScapes and double-click them. Or pick a backdrop for each screen in DeskScapes |
| Notepad++ | Close Notepad++ and copy `...Notepad++_config.xml` back from `backups\app_themes_<date-time>\`. Or, in Notepad++: Settings > Style Configurator > Select theme > pick another, and Settings > Preferences > Dark Mode for the window colours. The theme file `Theme Mania <Name>.xml` in `%APPDATA%\Notepad++\themes` can be deleted |

The themes themselves stay installed side by side, under their own names, until you delete them:
- the WindowBlinds skin folder
- the CursorFX file
- the backdrop video
- the sound scheme
- the Terminal scheme
- the Steam theme
- the VS Code extension and the Notepad++ theme file

The screensaver is one program for every theme (`%LOCALAPPDATA%\ThemeMania\Screensaver\ThemeMania.scr`); switching
theme only rewrites the `screensaver.ini` beside it.

## Moving the icons from "Reactor Icons" to "Theme Icons"

This is a one-time move done by `engine\repoint_icons.ps1`. It copies the old folder and points every recorded
shortcut, desktop.ini and registry value at the new one. The old folder `C:\Users\Public\Documents\Reactor Icons` is
left in place, so the move can be reversed by running:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\engine\repoint_icons.ps1" -From "C:\Users\Public\Documents\Theme Icons" -To "C:\Users\Public\Documents\Reactor Icons"
```

Run it from an administrator window. Delete the old folder only once you're happy.
