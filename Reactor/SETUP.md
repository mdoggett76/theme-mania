# Reinstalling Reactor after a reset

Everything Reactor needs is in this project folder (`D:\Projects\Theme Mania\Reactor`).
**Keep a copy of the whole folder somewhere safe** (OneDrive, a USB drive, another disk). A Windows reset may
keep drive D:, but don't rely on it.

## 1. Install the apps

Install the ones you use. The script skips anything that isn't installed.

| App | Notes |
|---|---|
| Stardock WindowBlinds 11 | the window skin |
| Stardock DeskScapes | the animated backdrop |
| Stardock CursorFX | the cursor |
| Stardock Fences | set up by hand (step 4) |
| Stardock Start11 | nothing to set for Reactor |
| Python 3 + Pillow | needed for the Terminal, Steam and LaunchBox parts: `winget install Python.Python.3.12`, then `python -m pip install pillow` |
| Steam | start it once and sign in |
| Millennium (Steam add-on) | run `downloads\millennium\MillenniumInstaller-Windows.exe`, then start Steam once |
| LaunchBox / Big Box | restore your LaunchBox folder or reinstall it to `D:\LaunchBox`. Start LaunchBox once and Big Box once, then quit both. The LaunchBox theme is built from **ApexCarpio**, so install that theme too (LaunchBox > Tools > Download > Themes) |
| Windows Terminal | open it once so it creates its settings |

## 2. Run the setup script

Close Steam, LaunchBox and Big Box first (LaunchBox: menu > Quit LaunchBox, or right-click its tray icon > Exit).
Open PowerShell and preview what will happen. A preview changes nothing:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Reactor\Setup-Reactor.ps1" -DryRun
```

Then run it for real. It asks for administrator rights, which the folder and drive icons need:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Reactor\Setup-Reactor.ps1"
```

What it does:

- **WindowBlinds:** copies in the skin and turns off WindowBlinds' own accent colour, so the flyout and Start menu stay dark grey.
- **Windows accent:** sets the Reactor greens.
- **DeskScapes and CursorFX:** copies in the backdrop and the cursor.
- **Icons:** applies the Reactor icons and the recoloured app icons, including taskbar pins. Explorer restarts during this.
- **Sounds:** installs the Reactor sound scheme.
- **Windows Terminal:** adds the Reactor scheme and theme, and keeps your profiles.
- **Steam:** builds the Millennium theme for your Steam version and selects it.
- **LaunchBox and Big Box:** builds the themes and selects them, sets the dialog colours and the startup and pause screens, and installs the Big Box startup video.

It is safe to run again. Parts that are already applied are skipped. Every file it replaces is copied first to
`backups\setup_<date-time>\`, where the log is saved too.

To redo just some parts, for example after installing more apps or after a Steam or LaunchBox update:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Reactor\Setup-Reactor.ps1" -Only Steam,LaunchBox
```

The parts are WindowBlinds, Accent, DeskScapes, CursorFX, Icons, Sounds, Terminal, Steam and LaunchBox.
If LaunchBox or Steam is installed somewhere else, add `-LaunchBox "E:\LaunchBox"` or `-Steam "E:\Steam"`.

## 3. Finish in each app

The script prints these at the end as well.

1. **WindowBlinds:** select **Reactor** and click **Apply style to desktop**.
2. **DeskScapes:** choose **Reactor Backdrop** and apply it.
3. **CursorFX:** select **Reactor** and click **Apply**.
4. **Edge:** go to `edge://extensions`, turn on **Developer mode**, click **Load unpacked**, and choose
   `D:\Projects\Theme Mania\Reactor\build\edge_theme`. Keep that folder, because Edge reads the theme from it.

## 4. Fences (by hand)

In Fences settings > **Personalization**:

- Background colour: dark green (Custom color)
- Title bar shading: Dark
- Corners: Round 8px
- Outline: on
- Title font colour: 64, 255, 160

Then in **Chameleon > Options**, untick **Groups and their icons**.

Two fences have their own colours. Select each one in the Personalization group list:

| Fence | Hue | Title colour |
|---|---|---|
| Development | amber | 255, 184, 0 |
| Utilities | crimson red | 255, 69, 96 |

## Undoing things

`backups\2026-12-10_before_cursor_icons\RESTORE.md` explains how to undo each part.
