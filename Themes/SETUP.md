# Installing or switching a theme

Use this to install a theme, switch from one theme to another, or put a theme back after a Windows reset or on a new
laptop. Everything comes from this folder (`D:\Projects\Theme Mania\Themes`).
**Keep a copy of the whole folder somewhere safe** (OneDrive, a USB drive, another disk).

## 1. Install the apps (new laptop or after a reset)

Install the ones you use. The script skips anything that isn't installed.

| App | Notes |
|---|---|
| Stardock WindowBlinds 11, DeskScapes, CursorFX, Fences, Start11 | skin, backdrop, cursor, desktop fences, Start menu |
| Theme Mania, or the .NET 10 SDK | the theme engine: the app brings it; without the app it is made from this folder with `winget install Microsoft.DotNet.SDK.10` |
| Python 3 + Pillow + numpy | only needed to rebuild the sounds and backdrops: `winget install Python.Python.3.12`, then `python -m pip install pillow numpy` |
| ffmpeg | only needed to rebuild the videos: `winget install Gyan.FFmpeg` |
| Steam + Millennium | start Steam once and sign in. Then run `shared\downloads\millennium\MillenniumInstaller-Windows.exe` and start Steam once more |
| Windows Terminal | open it once so it creates its settings |
| Google Chrome, Mozilla Firefox, Visual Studio Code, Notepad++ | optional. Open each once first, so it has its settings. VS Code Insiders and VSCodium are themed too when present |

## 2. Build the theme (only if `build\<theme>\` is missing or the theme changed)

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Build-Theme.ps1" -Theme reactor
```

## 3. Run the setup

Close Steam first, or let the setup close and restart it.
Preview first; a preview changes nothing:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor -DryRun
```

Then run it for real. It asks for administrator rights, which the folder and drive icons need:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor
```

What it does:

- **WindowBlinds:** hands the skin package (`build\<theme>\<Name>.wba`) to WindowBlinds' own loader, which installs it. A skin folder copied in by hand is ignored by WindowBlinds. It also turns off WindowBlinds' own accent colour, so the flyout and Start menu stay dark grey.
- **Windows accent:** sets the theme's shades. It saves the old ones first.
- **DeskScapes and CursorFX:** copies in the backdrop and the cursor. The backdrop is set on every screen. Add
  `-Monitors primary` to change the main screen only (see "More than one screen" below).
- **Icons:** applies the icons the first time. On every run it makes this theme's icon files live and rebuilds the
  icon cache, and Explorer restarts. The first run on this PC also moves the old `Reactor Icons` folder to the
  shared `Theme Icons` folder.
- **Sounds:** installs the theme's sound scheme and makes it current.
- **Windows Terminal:** adds the theme's scheme and theme, and keeps your profiles.
  It also sets a PowerShell prompt line in the theme's colours: a small file `ThemeManiaPrompt.ps1` beside your
  PowerShell profile (in `Documents\WindowsPowerShell`), and one line in the profile that loads it. This is only done
  when PowerShell is allowed to load profiles; if it is not, the summary tells you the one command that allows it
  (`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).
- **Steam:** builds the Millennium theme for your Steam version and selects it.
- **Retro Mania and System Mania:** the setup does not change them. Set each to follow Theme Mania in its own theme
  setting, and it takes the theme whenever a run changes the window skin, the accent colours or the backdrop.
- **Chrome:** nothing is changed in Chrome. Google Chrome (version 137 and later) no longer accepts a theme from a
  script, so the part only checks whether the theme is loaded and, if not, lists the by-hand steps (step 4 below).
- **Firefox:** Firefox refuses themes that Mozilla has not signed, so the colours go in as style rules in your
  Firefox profile: `chrome\theme-mania.css` and `chrome\theme-mania-content.css`, one `@import` line at the top of
  `userChrome.css` and `userContent.css` (made if missing; anything already in them is kept), and a marked block in
  `user.js` with three preferences: `toolkit.legacyUserProfileCustomizations.stylesheets` = true (Firefox ignores
  those style sheets without it), `browser.theme.toolbar-theme` = 0 (Firefox's own window uses its dark colours) and
  `ui.use_standins_for_native_colors` = true (web pages never borrow the skin's dark Windows colours). Firefox is
  never closed: the theme shows the next time you start it.
- **VS Code:** copies the colour theme extension to `%USERPROFILE%\.vscode\extensions\theme-mania.theme-mania-<theme>-1.0.0`,
  adds it to VS Code's extension list (`extensions.json`, only while VS Code is closed; an open VS Code adds it
  itself) and sets `"workbench.colorTheme": "Theme Mania <Name>"` in your `settings.json`. Only that one setting is
  changed; comments and everything else in the file stay as they are.
- **Notepad++:** copies `Theme Mania <Name>.xml` to `%APPDATA%\Notepad++\themes` and selects it in `config.xml`
  (the `stylerTheme` path, and dark mode on with the theme's window colours). `config.xml` is only changed while
  Notepad++ is closed, because Notepad++ writes that file again when it exits. If Notepad++ is open it is left
  alone, with all your documents: the theme file is copied and the summary tells you how to pick it.

- **Lock screen:** sets the theme's picture (`build\<theme>\lockscreen\lockscreen_2560x1440.jpg`, a frame of the
  backdrop) as your lock screen picture. It uses Windows' own per-user call, so it needs no administrator rights and
  works on every edition of Windows 10 and 11. The picture that was showing is saved first, as
  `lockscreen_previous.jpg` in the setup backup folder. If Windows Spotlight was showing its changing pictures
  there, the lock screen switches to Picture. The sign-in screen shows the same picture as long as **Show the lock
  screen background picture on the sign-in screen** is on (Settings > Personalisation > Lock screen); the setup only
  tells you how that switch stands, it never changes it. If a policy on the PC fixes the lock screen picture, the
  part leaves it alone and says so.
- **Screensaver:** makes "ThemeMania" the Windows screensaver. It plays the theme's backdrop video, without sound,
  and closes on any key, click or mouse movement. One small program serves every theme: `ThemeMania.scr` is copied to
  `%LOCALAPPDATA%\ThemeMania\Screensaver`, with a `screensaver.ini` beside it that names the theme's video, and
  Windows is pointed at it (`HKCU\Control Panel\Desktop`, value `SCRNSAVE.EXE`). The time before it
  starts is set at the bottom of Theme Mania's main window, in minutes, or **Never**; by hand, add
  `-ScreensaverDelay 20` or `-ScreensaverDelay never`. Until you choose, the wait Windows has is kept, and it becomes
  10 minutes when there is none. The screensaver that was set before is noted in `previous.json` beside
  the program and in the setup backup folder. Until the theme's backdrop video is on the PC, the screensaver shows
  the theme's picture instead. Windows turns the screen off after its own time (Settings > System > Power): if that
  is shorter than the screensaver's wait, you never see the screensaver.

It is safe to run again: parts already applied are skipped. Every file it replaces is copied first to
`backups\setup_<theme>_<date-time>\`, together with the log. The Chrome, Firefox, VS Code and Notepad++ parts copy
the files they change to `backups\app_themes_<date-time>\`.

Redo just some parts, for example after installing more apps or after a Steam update:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor -Only Steam,Terminal
```

The parts are WindowBlinds, Accent, DeskScapes, CursorFX, Fences, Icons, Sounds, Terminal, Steam, Edge,
Opus, Chrome, Firefox, VSCode, NotepadPP, LockScreen and Screensaver. If Steam is somewhere else, add
`-Steam "E:\Steam"`.

### More than one screen

`-Monitors all` (the default) puts the animated backdrop and the screensaver's video on every screen.
`-Monitors primary` uses the main screen only:

- **Screensaver:** the video plays on the main screen; the other screens show the theme's plain dark colour.
  (Each screen that plays the video runs its own player, so `primary` is also the lighter choice.)
- **DeskScapes:** only the main screen's backdrop is changed; the other screens keep what they show now.
  DeskScapes keeps one numbered place per screen in its settings, and Stardock does not document which number is
  which screen. The setup uses the main screen's position in Windows' own list of screens. This has not yet been
  tried for real. If the wrong screen changes, do it by hand in DeskScapes' own window: with more than one screen connected
  it lets you choose which screen a backdrop goes to. Pick the screen, pick the backdrop and apply it. (The exact
  place of that choice in the DeskScapes window has not been checked for this version.)

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor -Only DeskScapes,Screensaver -Monitors primary
```

## 4. Finish in each app

The setup switches DeskScapes, CursorFX and Fences over by itself (engine\apply_app_choices.ps1). Two apps need a
click or two, because they only accept a change through their own window. The setup opens both for you:

1. **WindowBlinds:** the theme is already selected. Click **Apply style to desktop**. If you skip this, it switches at
   your next sign-in.
2. **Edge:** remove the previous theme, turn on **Developer mode**, click **Load unpacked** and choose
   `build\<theme>\edge_theme`. Keep that folder, because Edge reads the theme from it.
   The script also loads a second add-on, `shared\browser_fields` ("Theme Mania field colours"). It keeps text you
   type into web page fields readable: the skin makes Windows' standard text light, and browsers borrow that colour
   on light pages. It is colours only and is the same for every theme, so it is loaded once. By hand: **Load
   unpacked** and choose `shared\browser_fields`. Chrome can load the same folder the same way.
3. **Chrome:** open `chrome://extensions`, turn on **Developer mode** (top right), click **Load unpacked** and
   choose `build\<theme>\chrome_theme`. Do the same once for `shared\browser_fields`. Keep both folders where they
   are and leave Developer mode on: Chrome switches unpacked add-ons off when it is turned off. When you change
   theme, remove the old theme's entry there and load the new folder.

Optional, by hand:

- **Firefox, the packaged theme:** `build\<theme>\firefox\theme-mania-<theme>.xpi` is the same theme as a Firefox
  add-on. It is not signed, so ordinary Firefox only takes it until it is next closed (`about:debugging` > This
  Firefox > Load Temporary Add-on). Firefox Developer Edition, Nightly and ESR can install it for good once
  `xpinstall.signatures.required` is set to false in `about:config`. The style rules above look best over Firefox's
  own **Dark** theme (menu > Add-ons and themes > Themes).
- **VS Code, the package:** `build\<theme>\vscode\theme-mania-<theme>-1.0.0.vsix` installs the same extension
  from the Extensions view (**...** > **Install from VSIX**), should VS Code not list the copied folder.

- **Lock screen, by hand:** Settings > Personalisation > Lock screen > Personalise your lock screen > **Picture** >
  Browse photos, and choose `build\<theme>\lockscreen\lockscreen_2560x1440.jpg`. Only needed when the setup says
  Windows would not take the picture, or when Spotlight is still showing afterwards.
- **Screensaver, by hand:** Settings > Personalisation > Lock screen > Screen saver shows "ThemeMania" as the chosen
  one once the setup has run; the wait can be set there or in Theme Mania, which shows what Windows has. DeskScapes also ships a screensaver of its own (`Deskscapes.scr` in its program
  folder, turned on from DeskScapes' own window), which the setup does not use.

If an app didn't switch, select the theme in it by hand. The script's summary lists how.

## Switching to another theme

Build it once, then run the setup with that theme's name. For example, to go back to Reactor:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor
```

Then do step 4 again for that theme. In Edge, remove the previous theme's entry and load the new one.

## Undoing things

See `UNDO.md`. In short:

- **Accent:** run `engine\set_accent.ps1 -Restore -From <setup backup folder>`.
- **Sounds:** run `engine\install_sounds.ps1 -Theme <theme> -Restore` to go back to Windows Default.
- **Icons:** run `engine\apply_icons.ps1 -Theme <theme> -Part <part> -Restore` for each part. The state files in
  `C:\Users\Public\Documents\Theme Icons` hold the original values.
- **Lock screen:** run `engine\set_lockscreen.ps1 -Restore -From <setup backup folder>`.
- **Screensaver:** run `& "$env:LOCALAPPDATA\ThemeManiaApp\current\ThemeManiaBuilder.exe" restore screensaver` in PowerShell.
- **Files:** the setup backup folder has every file the script replaced.
- **Reactor's original install:** `Reactor\backups\2026-12-10_before_cursor_icons\RESTORE.md`.
