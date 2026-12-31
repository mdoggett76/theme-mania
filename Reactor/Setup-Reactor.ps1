<#
  Setup-Reactor.ps1 - reapply the whole Reactor theme after a Windows reset or a new laptop.

  Install the apps first (see SETUP.md), then run from a normal PowerShell window:

      powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Reactor\Setup-Reactor.ps1" -DryRun
      powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Reactor\Setup-Reactor.ps1"

  -DryRun       show what would happen, change nothing
  -Only a,b     run only some parts: WindowBlinds, Accent, DeskScapes, CursorFX, Icons, Sounds, Terminal,
                Steam, LaunchBox
  -LaunchBox    LaunchBox folder (default D:\LaunchBox)
  -Steam        Steam folder (default: read from the registry, else D:\Steam)
  -NoElevate    don't ask for administrator rights (the folder/drive icon part will then fail)

  The script asks for administrator rights (needed for folder/drive icons). It is safe to run again: parts that
  are already applied are skipped, and every file it replaces is first copied to backups\setup_<date-time>.
  Parts whose app is not installed are skipped with a message. A summary and the remaining manual steps are
  printed at the end and saved to backups\setup_<date-time>\setup_log.txt.
#>
param(
  [switch]$DryRun,
  [switch]$NoElevate,
  [string[]]$Only,
  [string]$LaunchBox = 'D:\LaunchBox',
  [string]$Steam = ''
)
$ErrorActionPreference = 'Stop'
if ($Only) { $Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
$Proj = $PSScriptRoot
$Tools = Join-Path $Proj 'tools'
$Build = Join-Path $Proj 'build'
$AllParts = 'WindowBlinds', 'Accent', 'DeskScapes', 'CursorFX', 'Icons', 'Sounds', 'Terminal', 'Steam', 'LaunchBox'
foreach ($o in $Only) { if ($AllParts -notcontains $o) { throw "Unknown part '$o'. Parts: $($AllParts -join ', ')" } }

# ---------- elevation (not needed for a dry run) ----------
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $DryRun -and -not $NoElevate -and -not $isAdmin) {
  $argList = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-LaunchBox', "`"$LaunchBox`"")
  if ($Steam) { $argList += @('-Steam', "`"$Steam`"") }
  if ($Only) { $argList += @('-Only', ($Only -join ',')) }
  Write-Host 'Asking for administrator rights (needed for folder and drive icons)...'
  Start-Process powershell.exe -Verb RunAs -ArgumentList $argList
  return
}

$Stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
$BackupDir = Join-Path $Proj "backups\setup_$Stamp"
$Results = New-Object System.Collections.Generic.List[object]
$Manual = New-Object System.Collections.Generic.List[string]
if (-not $DryRun) { New-Item -ItemType Directory -Force $BackupDir | Out-Null }

function Say($text, $colour = 'Gray') { Write-Host $text -ForegroundColor $colour }
function Act($what, [scriptblock]$do) {
  if ($DryRun) { Say "    [dry run] would $what" 'DarkCyan'; return }
  Say "    $what"
  & $do
}
function Backup($path) {
  if ($DryRun -or -not (Test-Path $path)) { return }
  $name = ($path -replace '[:\\/]', '_').Trim('_')
  Copy-Item $path (Join-Path $BackupDir $name) -Recurse -Force
}
function Result($part, $status, $note) {
  if ($DryRun -and $status -eq 'done') { $status = 'would apply' }
  $Results.Add([pscustomobject]@{ Part = $part; Status = $status; Note = $note }) }
function Py {
  & python -I @args
  if ($LASTEXITCODE -ne 0) { throw "python $($args -join ' ') failed (exit $LASTEXITCODE)" }
}
function Want($part) { -not $Only -or ($Only -contains $part) }
function Running($names) { @(Get-Process -Name $names -ErrorAction SilentlyContinue) }
function Set-XmlValue($file, $name, $value) {      # edit one <Name>value</Name> in place, keep the rest as is
  $enc = New-Object System.Text.UTF8Encoding($false)
  $s = [IO.File]::ReadAllText($file)
  $new = [regex]::Replace($s, "<$name>[^<]*</$name>", "<$name>$value</$name>")
  if ($new -eq $s -and $s -notmatch "<$name>$([regex]::Escape($value))</$name>") { throw "$name not found in $file" }
  [IO.File]::WriteAllText($file, $new, $enc)
}
function Part($name, [scriptblock]$body) {
  if (-not (Want $name)) { return }
  Say "`n== $name" 'Green'
  try { & $body }
  catch { Say "    FAILED: $($_.Exception.Message)" 'Red'; Result $name 'FAILED' $_.Exception.Message }
}

Say "Reactor setup $(if ($DryRun) { '(DRY RUN - nothing will be changed)' })" 'Cyan'
Say "Project: $Proj"
if (-not $DryRun) { Say "Backups: $BackupDir" }

# ---------- prerequisites ----------
$havePython = $false
try { $v = & python -I -c "import PIL, sys; print(sys.version.split()[0], PIL.__version__)" 2>$null; if ($LASTEXITCODE -eq 0) { $havePython = $true; Say "Python $v (with Pillow)" } } catch { }
if (-not $havePython) {
  Say 'Python 3 with Pillow not found. Terminal, Steam and LaunchBox parts need it:' 'Yellow'
  Say '    winget install Python.Python.3.12   then   python -m pip install pillow' 'Yellow'
}
foreach ($p in 'Reactor', 'Reactor.CursorFX', 'sounds', 'icons', 'edge_theme', 'bigbox_startup\Startup.mp4') {
  if (-not (Test-Path (Join-Path $Build $p))) { Say "Missing build\$p - copy the whole Reactor project folder back first." 'Red' }
}

# ---------- WindowBlinds skin ----------
Part 'WindowBlinds' {
  $skins = 'C:\Users\Public\Documents\Stardock\WindowBlinds'
  if (-not (Test-Path $skins)) { Result 'WindowBlinds' 'skipped' 'WindowBlinds 11 not installed'; return }
  $dst = Join-Path $skins 'Reactor'
  Backup $dst
  Act "copy the Reactor skin into $dst" { robocopy (Join-Path $Build 'Reactor') $dst /E /NFL /NDL /NJH /NJS /NP | Out-Null }
  # The tray flyout / Start menu stay neutral dark grey: WindowBlinds must not push its own accent colour.
  $k = 'HKCU:\Software\Stardock\WindowBlinds\WB5.ini\WBLiteFX'
  Act 'turn off WindowBlinds "Apply Windows accent colour based on the current theme"' {
    if (-not (Test-Path $k)) { New-Item $k -Force | Out-Null }
    Set-ItemProperty $k -Name ApplyAccentColours -Value '0' -Type String
  }
  Result 'WindowBlinds' 'done' 'skin copied, accent option off'
  $Manual.Add('WindowBlinds: open WindowBlinds, select "Reactor" and click "Apply style to desktop".')
}

# ---------- Windows accent colour ----------
Part 'Accent' {
  Act 'set the Windows accent colours (tools\set_accent.ps1)' { & (Join-Path $Tools 'set_accent.ps1') | Out-Host }
  Result 'Accent' 'done' 'Reactor greens for switches, links and the Start menu'
}

# ---------- DeskScapes backdrop ----------
Part 'DeskScapes' {
  $docs = [Environment]::GetFolderPath('MyDocuments')
  $dreams = Join-Path $docs 'Stardock\Dreams'
  $video = Join-Path $Proj 'backdrop\Reactor Backdrop.mp4'
  if (-not (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Stardock\DeskScapes')) -and -not (Test-Path (Join-Path $env:ProgramFiles 'Stardock\DeskScapes')) -and -not (Test-Path $dreams)) {
    Result 'DeskScapes' 'skipped' 'DeskScapes not installed'; return
  }
  Act "copy the animated backdrop to $dreams" { New-Item -ItemType Directory -Force $dreams | Out-Null; Copy-Item $video $dreams -Force }
  Result 'DeskScapes' 'done' 'backdrop copied'
  $Manual.Add("DeskScapes: open DeskScapes, choose ""Reactor Backdrop"" (from $dreams) and apply it.")
}

# ---------- CursorFX ----------
Part 'CursorFX' {
  $themes = 'C:\Users\Public\Documents\Stardock\CursorFX\Themes'
  if (-not (Test-Path $themes)) { Result 'CursorFX' 'skipped' 'CursorFX not installed'; return }
  Act "copy the Reactor cursor into $themes" { Copy-Item (Join-Path $Build 'Reactor.CursorFX') $themes -Force }
  Result 'CursorFX' 'done' 'cursor theme copied'
  $Manual.Add('CursorFX: open CursorFX, select "Reactor" and click Apply.')
}

# ---------- Icons ----------
Part 'Icons' {
  $state = 'C:\Users\Public\Documents\Reactor Icons'
  $ai = Join-Path $Tools 'apply_icons.ps1'
  $done = @()
  foreach ($p in 'user', 'navpane', 'shellitems', 'admin', 'knownfolders') {
    if (Test-Path (Join-Path $state "state_$p.json")) { Say "    icons '$p' already applied - skipped"; continue }
    Act "apply icons: $p" { & $ai -Part $p | Select-Object -Last 2 | Out-Host }
    $done += $p
  }
  foreach ($p in 'extra', 'extra2', 'extra3', 'extra4') {
    if (Test-Path (Join-Path $state "state_${p}_registry.json")) { Say "    icons '$p' already applied - skipped"; continue }
    Act "apply icons: $p" { & $ai -Part $p -RegistryOnly | Select-Object -Last 2 | Out-Host }
    $done += $p
  }
  if (Test-Path (Join-Path $state 'state_taskbar_pins.json')) { Say '    taskbar pin icons already applied - skipped' }
  else { Act 'give taskbar pins their Reactor icons' { & (Join-Path $Tools 'fix_taskbar_pins.ps1') | Select-Object -Last 2 | Out-Host } }
  Act 'use the recoloured app icon style and rebuild the icon cache (Explorer restarts)' {
    & (Join-Path $Tools 'use_icon_style.ps1') recolour | Out-Host
  }
  Result 'Icons' 'done' $(if ($done) { 'applied: ' + ($done -join ', ') } else { 'already applied; icon style refreshed' })
  $Manual.Add('Icons: apps installed after this run keep their own icons - run  -Only Icons  again once they are installed. Shortcuts that no longer exist are skipped.')
}

# ---------- Sounds ----------
Part 'Sounds' {
  Act 'install the "Reactor" sound scheme and make it current' { & (Join-Path $Tools 'install_sounds.ps1') | Out-Host }
  Result 'Sounds' 'done' 'Reactor sound scheme'
}

# ---------- Windows Terminal ----------
Part 'Terminal' {
  $wt = "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
  if (-not (Test-Path $wt)) { Result 'Terminal' 'skipped' 'open Windows Terminal once first so it creates its settings'; return }
  if (-not $havePython) { Result 'Terminal' 'skipped' 'needs Python + Pillow'; return }
  $out = Join-Path $Build 'wt\settings.json'
  Backup $wt
  Act 'add the Reactor colour scheme and theme to Windows Terminal (keeps your profiles)' {
    New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
    Py (Join-Path $Tools 'wt_theme.py') $wt $out
    Copy-Item $out $wt -Force
  }
  Result 'Terminal' 'done' 'Reactor scheme + theme set as default'
}

# ---------- Steam (Millennium) ----------
Part 'Steam' {
  if (-not $Steam) {
    try { $Steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction Stop).SteamPath -replace '/', '\' } catch { $Steam = 'D:\Steam' }
  }
  if (-not (Test-Path (Join-Path $Steam 'steamui\css'))) { Result 'Steam' 'skipped' "Steam not found at $Steam"; return }
  if (-not (Test-Path (Join-Path $Steam 'millennium'))) {
    Result 'Steam' 'skipped' 'Millennium not installed'
    $Manual.Add("Steam: install Millennium with $Proj\downloads\millennium\MillenniumInstaller-Windows.exe (start Steam once afterwards), then run  -Only Steam  again.")
    return
  }
  if (-not $havePython) { Result 'Steam' 'skipped' 'needs Python + Pillow'; return }
  if (Running 'steam') {
    Result 'Steam' 'skipped' 'Steam is running'
    $Manual.Add('Steam: exit Steam fully (Steam menu > Exit), then run  -Only Steam  again.')
    return
  }
  $env:REACTOR_STEAM = $Steam
  Act "build the Reactor Steam theme from this Steam version into $Steam\millennium\themes\Reactor" { Py (Join-Path $Tools 'steam_theme.py') | Select-Object -Last 1 | Out-Host }
  $cfg = Join-Path $Steam 'millennium\config\config.json'
  if (Test-Path $cfg) {
    Backup $cfg
    Act 'make Reactor the active Millennium theme' {
      Py -c "import json,sys; p=sys.argv[1]; c=json.load(open(p,encoding='utf-8')); c.setdefault('themes',{})['activeTheme']='Reactor'; json.dump(c,open(p,'w',encoding='utf-8'),indent=2)" $cfg
    }
    Result 'Steam' 'done' 'theme built and selected'
  } else {
    Result 'Steam' 'done' 'theme built'
    $Manual.Add('Steam: start Steam, then Steam menu > Millennium > Settings > Themes > pick "Reactor".')
  }
}

# ---------- LaunchBox and Big Box ----------
Part 'LaunchBox' {
  $data = Join-Path $LaunchBox 'Data'
  if (-not (Test-Path (Join-Path $data 'Settings.xml'))) { Result 'LaunchBox' 'skipped' "LaunchBox not found at $LaunchBox (or never started)"; return }
  if (-not $havePython) { Result 'LaunchBox' 'skipped' 'needs Python + Pillow'; return }
  if (Running 'LaunchBox', 'BigBox') {
    Result 'LaunchBox' 'skipped' 'LaunchBox or Big Box is running'
    $Manual.Add('LaunchBox: quit LaunchBox fully (menu > Quit LaunchBox, or right-click its tray icon > Exit) and Big Box, then run  -Only LaunchBox  again.')
    return
  }
  $env:REACTOR_LAUNCHBOX = $LaunchBox
  $settings = Join-Path $data 'Settings.xml'
  $bbSettings = Join-Path $data 'BigBoxSettings.xml'
  Backup $settings; Backup $bbSettings
  $notes = @()

  if (Test-Path (Join-Path $LaunchBox 'LBThemes\ApexCarpio')) {
    Act 'build the LaunchBox Reactor theme (recoloured copy of ApexCarpio)' { Py (Join-Path $Tools 'launchbox_theme.py') | Select-Object -Last 1 | Out-Host }
    Act 'select it as the LaunchBox theme' { Set-XmlValue $settings 'Theme' 'Reactor' }
    $notes += 'LaunchBox theme'
  } else {
    $Manual.Add('LaunchBox: the Reactor LaunchBox theme is built from the ApexCarpio theme. Install ApexCarpio (LaunchBox > Tools > Download > Themes), quit LaunchBox, then run  -Only LaunchBox  again.')
  }
  Act 'set the LaunchBox window and dialog colours' { Py (Join-Path $Tools 'launchbox_colours.py') | Out-Null }
  $notes += 'dialog colours'

  if (Test-Path (Join-Path $LaunchBox 'Themes\Default')) {
    Act 'build the Big Box Reactor theme (recoloured copy of Big Box Default)' { Py (Join-Path $Tools 'bigbox_theme.py') | Out-Host }
    if (Test-Path $bbSettings) { Act 'select it as the Big Box theme' { Set-XmlValue $bbSettings 'Theme' 'Reactor' } }
    $notes += 'Big Box theme'
  } else {
    $Manual.Add('Big Box: start Big Box once (it unpacks its Default theme), quit it and LaunchBox, then run  -Only LaunchBox  again.')
  }

  Act 'build the Reactor game startup and pause screens' { Py (Join-Path $Tools 'startup_pause_theme.py') | Out-Host }
  foreach ($f in @($settings, $bbSettings)) {
    if (-not (Test-Path $f)) { continue }
    Act "select them in $(Split-Path $f -Leaf)" { Set-XmlValue $f 'StartupTheme' 'Reactor'; Set-XmlValue $f 'PauseTheme' 'Reactor' }
  }
  $notes += 'startup/pause screens'

  $vid = Join-Path $LaunchBox 'Videos\Startup.mp4'
  Backup $vid
  Act 'install the Big Box startup video' {
    New-Item -ItemType Directory -Force (Split-Path $vid) | Out-Null
    Copy-Item (Join-Path $Build 'bigbox_startup\Startup.mp4') $vid -Force
  }
  $notes += 'startup video'
  Result 'LaunchBox' 'done' ($notes -join ', ')
}

# ---------- things only you can do ----------
$Manual.Add('Fences: Fences settings > Personalization: background colour dark green (Custom color), title bar shading Dark, Round 8px corners, outline on, title font colour 64,255,160; Chameleon > Options > untick "Groups and their icons". Development fence: hue amber, title colour 255,184,0. Utilities fence: hue crimson red, title colour 255,69,96.')
$Manual.Add("Edge: edge://extensions > turn on Developer mode > Load unpacked > choose $Build\edge_theme (keep that folder - Edge reads the theme from it).")
$Manual.Add('Start11: no Reactor settings needed (taskbar labels hidden; colours come from WindowBlinds and the Windows accent).')

# ---------- summary ----------
Say "`n================ Summary ================" 'Cyan'
$Results | Format-Table -AutoSize -Wrap | Out-String | Write-Host
Say 'Still to do by hand:' 'Cyan'
$i = 1; foreach ($m in $Manual) { Say ("  {0}. {1}" -f $i, $m); $i++ }
if (-not $DryRun) {
  $log = Join-Path $BackupDir 'setup_log.txt'
  @("Reactor setup $Stamp", ($Results | Format-Table -AutoSize -Wrap | Out-String), 'Still to do by hand:') + $Manual |
    Out-File $log -Encoding utf8
  Say "`nLog and backups: $BackupDir" 'Cyan'
}
