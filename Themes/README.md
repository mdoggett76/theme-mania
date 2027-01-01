# Theme library

One engine builds every desktop theme. Each theme sets colours, names and its own designed parts; the engine does
the rest. Reactor was the first theme. Aqua is next.

## Folders

| Folder | What's in it |
|---|---|
| `engine\` | What is not in the program: the Python tools for sounds and for backdrops rendered with Blender, and the install scripts (`apply_icons.ps1`, `install_sounds.ps1`, `set_accent.ps1` ...) |
| `themes\<theme>\theme.jsonc` | Everything theme-specific: name, palette, accent shades, app colours, startup-screen colours, Fences notes. It is JSON with comments |
| `themes\my-<name>\user_theme.json` | A theme made with the theme creator: its name, five colours and choice of backdrop. Every other colour is worked out from the five |
| `themes\<theme>\*.py` | The theme's own designed parts. Reactor has `backdrop.py` (animated backdrop) and `sounds.py` (sound scheme) |
| `app\` | The Theme Mania program (C#, Avalonia): `ThemeMania\`, the theme engine (the definitions and the catalogue made from them, the theme creator, moving backdrops made from a picture, previews, the window artwork and skin, the cursor, the icons, the themes of Edge, Chrome, Firefox, Steam, Directory Opus, VS Code, Notepad++ and Windows Terminal, the lock screen picture and the screensaver, and putting them in place): `ThemeMania.Builder\`, and the tests of both in `ThemeMania.Tests\` |
| `installer\` | The program's Python side (`engine_host.py` and the modules it uses), and the scripts that package and publish a release |
| `shared\` | Inputs for all themes: the SkinStudio template, the extracted app icons with `shortcuts.json`, and the Millennium installer |
| `build\<theme>\` | Everything `Build-Theme.ps1` makes. Rebuildable at any time |
| `backups\` | Copies made by `Setup-Theme.ps1` before it changes anything |

## Using it

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Build-Theme.ps1" -Theme reactor
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor -DryRun
powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor
```

- **Build-Theme** only writes into `build\<theme>\`. Add `-Render` to render the backdrop video again (slow).
- **Setup-Theme** installs a theme, or switches to it from another one. See `SETUP.md`.

## Switching themes

- Every theme installs side by side under its own name: WindowBlinds skin, CursorFX cursor, DeskScapes video, sound
  scheme, Terminal scheme, and Steam theme. Retro Mania and System Mania read every theme's
  colours from the catalogue the theme engine writes to `%LOCALAPPDATA%\Mania\themes.json` (their id for a theme is `tm-<slug>`), so a new theme
  needs no new version of them. The format is set out in the mania-common repository, in `docs/suite-contract.md`.
- Setup-Theme selects the new theme wherever a script can: accent, sounds, Terminal and Steam. It also makes it the Mania
  suite's theme, which Retro Mania and System Mania wear when their own theme setting says to follow Theme Mania.
- The rest is a click in each app, and the script lists those steps.
- Icons: all themes share one folder, `C:\Users\Public\Documents\Theme Icons`. Shortcuts and registry entries point
  there, so a switch only swaps the `.ico` files.
- Reactor was installed before this library, so its icons point at `Reactor Icons`. The first run of Setup-Theme
  moves them over once with `engine\repoint_icons.ps1`.

## Adding a theme

1. Copy `themes\reactor\theme.jsonc` to `themes\<new>\theme.jsonc` and change the name, palette and colours.
2. Give the theme its own `backdrop.py` and `sounds.py`. Without them the build has no backdrop or sounds, and
   Setup-Theme reports them missing.
3. Run `Build-Theme.ps1 -Theme <new>`. Check the previews in `build\<new>\`, then run Setup-Theme.

Fences colours follow the taskbar (rule for every theme since 16 Dec 2026). Every theme's taskbar has the same
gradient, `GREEN` at the left end to `GRAD_END` at the right end, and the engine (`FencesStyle` in
`ThemeMania.Builder`) colours the fences from it: left third of the screen = the left end colour, right third = the right
end colour, middle third = the colour halfway along. Each fence background is a dark tint of its colour, and a title
under 4:1 on its background is lifted towards white just enough to read. `FENCES` in theme.jsonc holds only the style
(outline, darken_titlebars, corner_radius).

Palette names are roles kept from Reactor:
- `GREEN` means the primary accent and the start of the theme's gradient.
- `RED` means the close/alert accent and the end of the gradient.

## Directory Opus

`app\ThemeMania.Builder\OpusTheme.cs` (Build-Theme step `opus`) writes `build\<theme>\opus\<Name>.dlt`, an Opus 13 Lister Theme with
colours only, so the user's fonts and layout stay. The colour setting names come from `app\ThemeMania.Builder\opus_template.json`:
greys become the theme's surfaces and text, the blue accent family becomes `GREEN`, and colours that carry meaning
(errors, compressed, encrypted, search) are kept. Setup's `Opus` part copies the file into Opus's Themes folder and
runs `dopusrt /cmd Prefs THEMENAME=<Name> THEMELOAD`, after backing up `prefs.oxc`. Opus has to be started from a
normal (non-Claude-app) shell for that command to reach it.

## The program

The window, tray icon, schedule and updates are C# (`app\ThemeMania`), and so is the theme engine, which the program uses
directly and the setup scripts run as `ThemeManiaBuilder.exe`. What is still Python is the AI, the device lighting and
downloads (`installer\engine_host.py`, a helper the program starts) and the sounds. The program and the helper exchange one line of JSON per message over the helper's
standard input and output. In a release the helper is `python\ThemeManiaEngine.exe`, so a PC needs neither Python nor .NET.

The code shared with the other Mania programs is the submodule `common`: run `git submodule update --init` after cloning.
Building needs the .NET 10 SDK; running from the repository also needs Python with Pillow and numpy.

```powershell
dotnet run --project app\ThemeMania               # the program, on this library
dotnet test app\ThemeMania.Tests                  # its tests: every window, with a stand-in PC and engine
python -I installer\test_engine_host.py           # the helper's tests (also the other test_*.py files, here and in engine)
python installer\make_package.py                  # a release: see the notes at the top of that file
python installer\frozen_selftest.py build\installer --no-build    # tests the packaged helper
```

## Checked

Reactor rebuilt through this engine is byte-for-byte identical to the installed Reactor (12 Dec 2026). That covers
the artwork, skin, cursor, icons, sounds, Edge, backdrop stills, Steam theme and
colours, startup and pause screens, Windows Terminal, and the accent bytes.

Building needs the .NET 10 SDK, ffmpeg for the videos, and Python 3 with Pillow and numpy
(`python -m pip install pillow numpy`) for the sounds and for backdrops rendered with Blender.
