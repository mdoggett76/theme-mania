<#
  Build-Theme.ps1 - build every file of a theme into build\<theme>\ . Changes nothing outside this folder.

      powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Build-Theme.ps1" -Theme reactor

  -Theme   a folder under themes\ (reactor, aqua, ...)
  -Render  also render the animated backdrop video (slow). Without it an existing video is kept; it is rendered
           anyway if there is none yet.
  -Only    run only some steps: info, backdrop, artwork, skin, cursor, icons, sounds, edge, opus,
           chrome, firefox, vscode, notepadpp, lockscreen, screensaver
           (the backdrop comes first: the skin's loading splash, the app themes and the lock screen picture use
           its still. The screensaver step also compiles the shared shared\screensaver\ThemeMania.scr when its
           source is newer, with the C# compiler that is part of Windows.)

  Needs the .NET 10 SDK (the engine is C#, in app\ThemeMania.Builder), ffmpeg for the videos, and Python 3 with
  Pillow and numpy (python -m pip install pillow numpy) for the sounds and for backdrops rendered with Blender.
  A theme made with the theme creator (my-...) gets its backdrop from its own picture or video, with no Blender.
  Then install with Setup-Theme.ps1.
#>
param([Parameter(Mandatory)][string]$Theme, [switch]$Render, [string[]]$Only)
$ErrorActionPreference = 'Stop'
$Lib = $PSScriptRoot
$slug = $Theme.ToLower()
function Test-Definition($folder) { (Test-Path (Join-Path $folder 'theme.jsonc')) -or (Test-Path (Join-Path $folder 'user_theme.json')) }
$mine = Test-Path (Join-Path $Lib "themes\$slug\user_theme.json")          # made with the theme creator
if (-not (Test-Definition (Join-Path $Lib "themes\$slug"))) {
  $ready = (Get-ChildItem (Join-Path $Lib 'themes') -Directory | Where-Object { Test-Definition $_.FullName }).Name
  $planned = (Get-ChildItem (Join-Path $Lib 'themes') -Directory | Where-Object { -not (Test-Definition $_.FullName) -and (Test-Path (Join-Path $_.FullName 'BRIEF.md')) }).Name
  throw "No theme '$Theme'. Themes: $($ready -join ', ')$(if ($planned) { ".  Planned (brief only, no palette yet): $($planned -join ', ')" })"
}
if ($Only) { $Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ }) }
$env:THEME = $slug
$out = Join-Path $Lib "build\$slug"
. (Join-Path $Lib 'engine\Builder.ps1')

function Script($name) {                       # the theme's own design module wins over the engine's
  $own = Join-Path $Lib "themes\$slug\$name"
  if (Test-Path $own) { return $own } else { return (Join-Path $Lib "engine\$name") }
}
function Step($id, $what, [scriptblock]$do) {
  if ($Only -and $Only -notcontains $id) { return }
  Write-Host "== $what" -ForegroundColor Green
  $t0 = Get-Date
  & $do
  if ($LASTEXITCODE) { throw "$what failed (exit $LASTEXITCODE)" }
  Write-Host ("   {0:N0}s" -f ((Get-Date) - $t0).TotalSeconds) -ForegroundColor DarkGray
}
function RunPy {                               # the Theme Mania app sets THEME_PYTHON to its own runner (no Python needed)
  if ($env:THEME_PYTHON) { & $env:THEME_PYTHON --run-script @args } else { & python @args }
}
function Show($lines) {                         # the last 2 lines, plus any WARNING lines (they must not be hidden)
  $tail = @($lines | Select-Object -Last 2)
  $lines | Where-Object { $_ -match '^WARNING' -and $tail -notcontains $_ } | ForEach-Object { Write-Host $_ -ForegroundColor Yellow }
  $tail | Out-Host
}
function Py { Show @(RunPy @args) }
function Cs($step) {
  $exe = Get-Builder
  Show @(& $exe $step $out @args)
}

Step info 'theme facts for the setup scripts' { Cs info }
Step backdrop 'animated backdrop' {
  if ($mine) { if ($Render) { Cs backdrop --render } else { Cs backdrop }; return }
  Cs info                                      # Python reads the theme's colours from palette.json, which this writes
  if ($LASTEXITCODE) { return }
  Py (Script 'backdrop.py') stills
  $video = Join-Path $out "backdrop\$((Get-Content (Join-Path $out 'theme.json') -Raw | ConvertFrom-Json).backdropFile)"
  if ($Render -or -not (Test-Path $video)) {
    if (-not $LASTEXITCODE) { Py (Script 'backdrop.py') check }
    if (-not $LASTEXITCODE) { RunPy (Script 'backdrop.py') render | Out-Host }
  } else { Write-Host "   keeping $video (use -Render to make it again)" }
}
Step artwork 'skin artwork (100/150/200%)' { Cs artwork }
Step skin 'WindowBlinds skin (staged, not installed)' { Cs skin }
Step cursor 'CursorFX cursor' { Cs cursor }
Step icons 'icons: system icons, app tiles, recoloured app icons' {
  # app tiles and recoloured app icons need this PC's shortcut icons; the packaged app has none until
  # Setup-Theme.ps1 collects them, and makes these two sets itself then
  Cs icons
}
Step sounds 'sound scheme' {
  Cs info
  $sounds = Script 'sounds.py'
  if ($mine -and -not $LASTEXITCODE) { $sounds = & (Get-Builder) sound-script $out; if ($LASTEXITCODE) { $sounds | Out-Host } }
  if ($LASTEXITCODE) { return }
  Py $sounds
}
Step edge 'Edge theme' { Cs edge }
Step opus 'Directory Opus theme' { Cs opus }
Step chrome 'Chrome theme' { Cs chrome }
Step firefox 'Firefox theme' { Cs firefox }
Step vscode 'VS Code colour theme' { Cs vscode }
Step notepadpp 'Notepad++ theme' { Cs notepadpp }
Step lockscreen 'lock screen picture' { Cs lockscreen }
Step screensaver 'screensaver' { Cs screensaver }
Write-Host "`nBuilt $Theme into $out" -ForegroundColor Cyan
Write-Host "Install it with:  Setup-Theme.ps1 -Theme $slug  (add -DryRun to preview)"
