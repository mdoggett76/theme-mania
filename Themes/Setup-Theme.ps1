<#
  Setup-Theme.ps1 - install a built theme, or switch to it from another one. Also reapplies a theme after a
  Windows reset or on a new laptop (install the apps first, see SETUP.md).

      powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor -DryRun
      powershell -ExecutionPolicy Bypass -File "D:\Projects\Theme Mania\Themes\Setup-Theme.ps1" -Theme reactor

  -Theme        a theme built with Build-Theme.ps1 (reactor, aqua, ...)
  -DryRun       show what would happen, change nothing
  -Check        report each part as JSON (installed / ready / why not) and stop - used by the installer app
  -Only a,b     run only some parts: WindowBlinds, Accent, DeskScapes, CursorFX, Fences, Icons, Sounds, Terminal,
                Steam, Edge, Opus, Chrome, Firefox, VSCode, NotepadPP, LockScreen, Screensaver
  -Monitors     all (default) or primary: which screens get the animated backdrop (DeskScapes part) and the
                screensaver's video (Screensaver part). primary = the main screen only; with DeskScapes the other
                screens keep the backdrop they have, with the screensaver they show the theme's plain dark colour
  -Steam        Steam folder (default: read from the registry, else D:\Steam)
  -NoElevate    don't ask for administrator rights (the folder/drive icon part will then fail)
  -CloseApps    close Steam and Edge without asking if they are open (each is restarted after its theme is
                in place). Without it you are asked first; with no one to ask, an open app's part is skipped.

  The script asks for administrator rights (needed for folder/drive icons). It is safe to run again: parts that
  are already applied are skipped, and every file it replaces is first copied to backups\setup_<theme>_<date-time>
  (the Chrome, Firefox, VSCode and NotepadPP parts use backups\app_themes_<date-time>). No program other than the
  ones named under -CloseApps is ever closed: Firefox, VS Code and Notepad++ are worked round when they are open.
  Parts whose app is not installed are skipped with a message. A summary and the remaining manual steps are
  printed at the end and saved to the backup folder as setup_log.txt.
#>
param(
  [Parameter(Mandatory)][string]$Theme,
  [switch]$DryRun,
  [switch]$Check,
  [switch]$NoElevate,
  [Alias('CloseEdge')][switch]$CloseApps,
  [string[]]$Only,
  [ValidateSet('all', 'primary')][string]$Monitors = 'all',
  [string]$Steam = ''
)
$ErrorActionPreference = 'Stop'
if ($Only) { $Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
$Lib = $PSScriptRoot
$Engine = Join-Path $Lib 'engine'
$slug = $Theme.ToLower()
$Build = Join-Path $Lib "build\$slug"
$AllParts = 'WindowBlinds', 'Accent', 'DeskScapes', 'CursorFX', 'Fences', 'Icons', 'Sounds', 'Terminal', 'Steam', 'Edge', 'Opus', 'Chrome', 'Firefox', 'VSCode', 'NotepadPP', 'LockScreen', 'Screensaver'
# Retro Mania and System Mania were parts up to 3.0.0. They now follow the Mania suite's theme by their own setting.
if ($Only) {
  $Only = @($Only | Where-Object { $_ -notin 'RetroMania', 'SystemMania' })
  if (-not $Only) { Write-Host 'Retro Mania and System Mania are no longer parts: set each to follow Theme Mania in its own theme setting.'; return }
}
foreach ($o in $Only) { if ($AllParts -notcontains $o) { throw "Unknown part '$o'. Parts: $($AllParts -join ', ')" } }
if (-not (Test-Path (Join-Path $Build 'theme.json'))) {
  throw "Theme '$Theme' is not built ($Build\theme.json missing). Run:  Build-Theme.ps1 -Theme $slug"
}
. (Join-Path $Engine 'ThemeInfo.ps1')
. (Join-Path $Engine 'Shell.ps1')
. (Join-Path $Engine 'Builder.ps1')
$T = Get-ThemeInfo $slug
$ThemeName = $T.name

# ---------- -Check: what is installed and ready, as JSON (changes nothing) ----------
if ($Check) {
  $pf86 = ${env:ProgramFiles(x86)}
  $py = [bool]$env:THEME_PYTHON
  if (-not $py) { try { & python -I -c "import PIL" 2>$null; $py = ($LASTEXITCODE -eq 0) } catch { } }
  $cs = Test-Builder                            # the C# half of the engine: most app themes need only this
  $csNote = 'Needs the Theme Mania app (ThemeManiaBuilder.exe)'
  function Proc($n) { [bool](Get-Process -Name $n -ErrorAction SilentlyContinue) }
  $rows = New-Object System.Collections.Generic.List[object]
  function Row($part, $label, $installed, $ready, $note) {
    $rows.Add([pscustomobject]@{ part = $part; label = $label; installed = [bool]$installed; ready = [bool]($installed -and $ready); note = $note })
  }
  $wbOk = (Test-Path 'C:\Users\Public\Documents\Stardock\WindowBlinds') -and (Test-Path (Join-Path $pf86 'Stardock\WindowBlinds\wbload.exe'))
  Row 'WindowBlinds' 'Window skin (WindowBlinds)' $wbOk (-not (Proc 'SkinStudio')) $(if (-not $wbOk) { 'Install Stardock WindowBlinds 11' } elseif (Proc 'SkinStudio') { 'Close SkinStudio first' } else { '' })
  Row 'Accent' 'Windows accent colours' $true $true ''
  $ds = Test-Path (Join-Path $pf86 'Stardock\DeskScapes\Deskscapes64.exe')
  Row 'DeskScapes' 'Animated backdrop (DeskScapes)' $ds $true $(if (-not $ds) { 'Install Stardock DeskScapes' } else { '' })
  $cfx = Test-Path (Join-Path $pf86 'Stardock\CursorFX\CursorFX.exe')
  Row 'CursorFX' 'Cursor (CursorFX)' $cfx $true $(if (-not $cfx) { 'Install Stardock CursorFX' } else { '' })
  $fen = Test-Path (Join-Path $pf86 'Stardock\Fences\Fences.exe')
  Row 'Fences' 'Desktop fences (Fences)' $fen $true $(if (-not $fen) { 'Install Stardock Fences' } else { 'Explorer restarts briefly' })
  Row 'Icons' 'Icons' $true $true 'Explorer restarts briefly'
  Row 'Sounds' 'Sound scheme' $true $true ''
  $wtInst = [bool](Get-AppxPackage -Name Microsoft.WindowsTerminal -ErrorAction SilentlyContinue)
  $wtCfg = Test-Path "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
  $palette = $py -or (Test-Path (Join-Path $Build 'palette.json'))
  Row 'Terminal' 'Windows Terminal' $wtInst ($wtCfg -and $cs -and $palette) $(if (-not $wtInst) { 'Install Windows Terminal' } elseif (-not $wtCfg) { 'Open Windows Terminal once first' } elseif (-not $cs) { $csNote } elseif (-not $palette) { 'Needs Python with Pillow' } else { '' })
  # the prompt line (Set-ThemePrompt) needs PowerShell to load its profile: say now where its execution policy blocks that
  $promptBlocked = @()
  if ($wtInst) { foreach ($x in @(@('Windows PowerShell', 'powershell.exe'), @('PowerShell 7', 'pwsh.exe'))) {
    if (-not (Get-Command $x[1] -ErrorAction SilentlyContinue)) { continue }
    $pol = try { (& $x[1] -NoProfile -NonInteractive -Command "'MachinePolicy','UserPolicy','CurrentUser','LocalMachine' | ForEach-Object { Get-ExecutionPolicy -Scope `$_ } | Where-Object { `$_ -ne 'Undefined' } | Select-Object -First 1" 2>$null | Select-Object -First 1) } catch { '' }
    if ("$pol" -notin 'RemoteSigned', 'Unrestricted', 'Bypass') { $promptBlocked += $x[0] }
  } }
  $rows[$rows.Count - 1] | Add-Member -NotePropertyName promptBlocked -NotePropertyValue ($promptBlocked -join ' and ')
  $st = $Steam
  if (-not $st) { try { $st = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction Stop).SteamPath -replace '/', '\' } catch { $st = 'D:\Steam' } }
  $stInst = Test-Path ([IO.Path]::Combine($st, 'steamui\css'))
  $mil = Test-Path ([IO.Path]::Combine($st, 'millennium'))
  Row 'Steam' 'Steam (Millennium)' $stInst ($mil -and $py) $(if (-not $stInst) { 'Install Steam' } elseif (-not $mil) { 'Install the Millennium add-on' } elseif (-not $py) { 'Needs Python with Pillow' } elseif (Proc 'steam') { 'Steam closes and restarts' } else { '' })
  $edge = (Test-Path "$pf86\Microsoft\Edge\Application\msedge.exe") -or (Test-Path "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")
  Row 'Edge' 'Microsoft Edge' $edge $true $(if (-not $edge) { 'Install Microsoft Edge' } else { 'Edge restarts to load the theme' })
  $dop = Test-Path (Join-Path $env:ProgramFiles 'GPSoftware\Directory Opus\dopus.exe')
  $dopCfg = Test-Path (Join-Path $env:APPDATA 'GPSoftware\Directory Opus\ConfigFiles')
  $dopTheme = Test-Path (Join-Path $Build 'opus\opus.json')
  Row 'Opus' 'Directory Opus' $dop ($dopCfg -and $dopTheme) $(if (-not $dop) { 'Install Directory Opus 13' } elseif (-not $dopCfg) { 'Open Directory Opus once first' } elseif (-not $dopTheme) { 'No Opus theme built for this theme' } else { 'Colours only: your fonts and layout stay' })
  function Prog($rel) { [bool](@($env:ProgramFiles, $pf86, $env:LOCALAPPDATA, "$env:LOCALAPPDATA\Programs") | Where-Object { $_ -and (Test-Path (Join-Path $_ $rel)) }) }
  $chrome = Prog 'Google\Chrome\Application\chrome.exe'
  $chromeBuilt = Test-Path (Join-Path $Build 'chrome_theme\manifest.json')
  Row 'Chrome' 'Google Chrome' $chrome ($chromeBuilt -and $cs) $(if (-not $chrome) { 'Install Google Chrome' } elseif (-not $chromeBuilt) { 'No Chrome theme built for this theme' } elseif (-not $cs) { $csNote } else { 'Chrome only takes a theme by hand: you get the steps' })
  $ff = (Prog 'Mozilla Firefox\firefox.exe') -or (Test-Path "$env:APPDATA\Mozilla\Firefox\profiles.ini")
  $ffProfile = (Test-Path "$env:APPDATA\Mozilla\Firefox\profiles.ini") -or [bool](Get-ChildItem "$env:LOCALAPPDATA\Packages\Mozilla.Firefox_*\LocalCache\Roaming\Mozilla\Firefox\profiles.ini" -ErrorAction SilentlyContinue)
  $ffBuilt = Test-Path (Join-Path $Build 'firefox\firefox.json')
  Row 'Firefox' 'Mozilla Firefox' $ff ($ffProfile -and $ffBuilt -and $cs) $(if (-not $ff) { 'Install Mozilla Firefox' } elseif (-not $ffProfile) { 'Open Firefox once first' } elseif (-not $ffBuilt) { 'No Firefox theme built for this theme' } elseif (-not $cs) { $csNote } elseif (Proc 'firefox') { 'Shows after you restart Firefox' } else { '' })
  $vsc = (Prog 'Microsoft VS Code\Code.exe') -or (Prog 'Microsoft VS Code Insiders\Code - Insiders.exe') -or (Prog 'VSCodium\VSCodium.exe') -or (Test-Path "$env:USERPROFILE\.vscode") -or (Test-Path "$env:USERPROFILE\.vscode-insiders") -or (Test-Path "$env:USERPROFILE\.vscode-oss")
  $vscBuilt = Test-Path (Join-Path $Build 'vscode\vscode.json')
  Row 'VSCode' 'Visual Studio Code' $vsc ($vscBuilt -and $cs) $(if (-not $vsc) { 'Install Visual Studio Code' } elseif (-not $vscBuilt) { 'No VS Code theme built for this theme' } elseif (-not $cs) { $csNote } else { '' })
  $npp = (Prog 'Notepad++\notepad++.exe') -or (Test-Path "$env:APPDATA\Notepad++\config.xml")
  $nppBuilt = Test-Path (Join-Path $Build 'notepadpp\npp.json')
  Row 'NotepadPP' 'Notepad++' $npp ($nppBuilt -and $cs) $(if (-not $npp) { 'Install Notepad++' } elseif (-not $nppBuilt) { 'No Notepad++ theme built for this theme' } elseif (-not $cs) { $csNote } elseif (Proc 'notepad++') { 'Notepad++ is open: close it yourself first, or the theme is only copied, not selected' } else { 'Colours only: your documents are not touched' })
  $lsBuilt = Test-Path (Join-Path $Build 'lockscreen\lockscreen.json')
  Row 'LockScreen' 'Lock screen picture' $true ($lsBuilt -and $cs) $(if (-not $lsBuilt) { 'No lock screen picture built for this theme (its backdrop is not made yet)' } elseif (-not $cs) { $csNote } else { 'Takes the place of Windows Spotlight on the lock screen' })
  $scrBuilt = Test-Path (Join-Path $Build 'screensaver\screensaver.json')
  $scrDir = Join-Path $Lib 'shared\screensaver'
  $scrProgram = (Test-Path (Join-Path $scrDir 'ThemeMania.scr')) -or ($py -and (Test-Path (Join-Path $scrDir 'ThemeMania.cs')) -and [bool](@('Framework64', 'Framework') | Where-Object { Test-Path "$env:WINDIR\Microsoft.NET\$_\v4.0.30319\csc.exe" }))
  Row 'Screensaver' 'Screensaver (backdrop video)' $true ($scrBuilt -and $scrProgram -and $cs) $(if (-not $scrBuilt) { 'No screensaver built for this theme' } elseif (-not $scrProgram) { 'The screensaver program is missing' } elseif (-not $cs) { $csNote } else { 'Plays the backdrop video without sound; a wait you have set is kept' })
  [pscustomobject]@{ theme = $slug; name = $ThemeName; parts = $rows } | ConvertTo-Json -Depth 4
  return
}

# ---------- elevation (not needed for a dry run) ----------
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $DryRun -and -not $NoElevate -and -not $isAdmin) {
  $argList = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Theme', $slug)
  if ($Steam) { $argList += @('-Steam', "`"$Steam`"") }
  if ($Only) { $argList += @('-Only', ($Only -join ',')) }
  if ($CloseApps) { $argList += '-CloseApps' }
  if ($Monitors -ne 'all') { $argList += @('-Monitors', $Monitors) }
  Write-Host 'Asking for administrator rights (needed for folder and drive icons)...'
  Start-Process powershell.exe -Verb RunAs -ArgumentList $argList
  return
}

$Stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
$BackupDir = Join-Path $Lib "backups\setup_${slug}_$Stamp"
$Results = New-Object System.Collections.Generic.List[object]
$Manual = New-Object System.Collections.Generic.List[string]
if (-not $DryRun) { New-Item -ItemType Directory -Force $BackupDir | Out-Null }
$env:THEME = $slug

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
function Py {                                     # the installer app sets THEME_PYTHON to its own runner (no Python needed)
  if ($env:THEME_PYTHON) { & $env:THEME_PYTHON --run-script @args } else { & python -I @args }
  if ($LASTEXITCODE -ne 0) { throw "python $($args -join ' ') failed (exit $LASTEXITCODE)" }
}
function Cs {                                     # the C# half of the engine (engine\Builder.ps1)
  $exe = Get-Builder
  & $exe @args
  if ($LASTEXITCODE -ne 0) { throw "ThemeManiaBuilder $($args -join ' ') failed (exit $LASTEXITCODE)" }
}
function Installer($part, [string[]]$more) {      # one part put in place by the C# half: says what it does, gives its RESULT line
  $a = @('install', $part, '--library', $Lib, '--theme', $slug) + @($more)
  if ($DryRun) { $a += '--dry-run' }
  $r = $null
  foreach ($line in @(Cs @a)) {
    if ("$line" -like 'RESULT *') { $r = "$line".Substring(7) | ConvertFrom-Json }
    elseif ("$line" -like '*`[dry run`]*') { Say $line 'DarkCyan' }
    else { Say $line }
  }
  if (-not $r) { throw "ThemeManiaBuilder gave no result for $part" }
  foreach ($m in @($r.manual)) { if ($m) { $Manual.Add($m) } }
  foreach ($m in @($r.notes)) { if ($m) { $Notes.Add($m) } }
  return $r
}
function Want($part) { -not $Only -or ($Only -contains $part) }
function Running($names) { @(Get-Process -Name $names -ErrorAction SilentlyContinue) }
$Notes = New-Object System.Collections.Generic.List[string]
function Start-AsUser($exe, $arguments = '') {     # through Explorer, so the app runs as you, not as administrator
  if (-not (Test-Path $exe)) { return }
  $lnk = Join-Path $env:TEMP ("start_{0}.lnk" -f [IO.Path]::GetFileNameWithoutExtension($exe))
  $sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
  $sc.TargetPath = $exe; $sc.Arguments = $arguments; $sc.WorkingDirectory = Split-Path $exe; $sc.Save()
  Start-Process explorer.exe -ArgumentList "`"$lnk`""
  # the shortcut is left in place (it is tiny and reused next time): deleting it after a fixed wait made Windows
  # report "no app associated" when Explorer was slow to open it (seen with Steam, 28 Dec 2026)
  $until = (Get-Date).AddSeconds(20); $pn = [IO.Path]::GetFileNameWithoutExtension($exe)
  while (-not (Get-Process -Name $pn -ErrorAction SilentlyContinue) -and (Get-Date) -lt $until) { Start-Sleep -Milliseconds 500 }
}
function Close-App($label, $names, [scriptblock]$politely, $why, [scriptblock]$which) {
  # Close an open app so its theme can be put in place: ask first (unless -CloseApps), close it politely, wait, then
  # end whatever is left. Returns $true when it is closed. Does nothing in a dry run.
  # $which: the processes that count, when not simply every process with these names
  $find = if ($which) { $which } else { { Running $names } }
  if (-not (& $find)) { return $true }
  if ($DryRun) { Say "    [dry run] would close $label (it is open: you would be asked first) and restart it afterwards" 'DarkCyan'; return $true }
  $ok = [bool]$CloseApps
  if (-not $ok -and -not [Console]::IsInputRedirected) {
    Say "    $label is open. $why" 'Yellow'
    $ok = (Read-Host "    Close $label now? It restarts by itself afterwards. [Y/n]") -notmatch '^\s*n'
  }
  if (-not $ok) { return $false }
  Say "    closing $label"
  & $politely
  for ($i = 0; $i -lt 60 -and (& $find); $i++) { Start-Sleep -Milliseconds 500 }
  & $find | Stop-Process -Force -ErrorAction SilentlyContinue      # whatever didn't close (tray and background processes)
  for ($i = 0; $i -lt 20 -and (& $find); $i++) { Start-Sleep -Milliseconds 500 }
  return -not (& $find)
}
function Close-Windows($names) { Running $names | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object { [void]$_.CloseMainWindow() } }
function Set-XmlValue($file, $name, $value) {      # edit one <Name>value</Name> in place, keep the rest as is
  $enc = New-Object System.Text.UTF8Encoding($false)
  $s = [IO.File]::ReadAllText($file)
  $new = [regex]::Replace($s, "<$name>[^<]*</$name>", "<$name>$value</$name>")
  if ($new -eq $s -and $s -notmatch "<$name>$([regex]::Escape($value))</$name>") { throw "$name not found in $file" }
  [IO.File]::WriteAllText($file, $new, $enc)
}
function Activate($app) {                         # make the app use the theme (engine\apply_app_choices.ps1)
  $a = @{ Theme = $slug; Only = $app; BackupDir = $BackupDir; Monitors = $Monitors }
  if ($DryRun) { $a.DryRun = $true }
  & (Join-Path $Engine 'apply_app_choices.ps1') @a | Out-Null
  return -not $DryRun
}
function Part($name, [scriptblock]$body) {
  if (-not (Want $name)) { return }
  Say "`n== $name" 'Green'
  try { & $body }
  catch { Say "    FAILED: $($_.Exception.Message)" 'Red'; Result $name 'FAILED' $_.Exception.Message }
}

Say "$ThemeName setup $(if ($DryRun) { '(DRY RUN - nothing will be changed)' })" 'Cyan'
Say "Theme build: $Build"
if (-not $DryRun) { Say "Backups: $BackupDir" }

# ---------- prerequisites ----------
$havePython = $false
if ($env:THEME_PYTHON) { $havePython = $true; Say "Python: the installer's built-in runner" }
else { try { $v = & python -I -c "import PIL, sys; print(sys.version.split()[0], PIL.__version__)" 2>$null; if ($LASTEXITCODE -eq 0) { $havePython = $true; Say "Python $v (with Pillow)" } } catch { } }
if (-not $havePython) {
  Say 'Python 3 with Pillow not found. The Steam part and the theme of the Mania suite need it:' 'Yellow'
  Say '    winget install Python.Python.3.12   then   python -m pip install pillow numpy' 'Yellow'
}
foreach ($p in "$ThemeName.wba", "$ThemeName.CursorFX", 'icons\out\system', 'edge_theme') {   # backdrop, sounds, startup video: checked by their parts (the packaged installer downloads them)
  if (-not (Test-Path (Join-Path $Build $p))) { Say "Missing build\$slug\$p - run Build-Theme.ps1 -Theme $slug first." 'Red' }
}

# ---------- the Mania suite ----------
# Retro Mania and System Mania read the themes from the catalogue, and when their own theme setting says to follow
# Theme Mania they wear the suite's theme. It is set whenever a run changes how Windows itself looks.
if ($havePython -and ((Want 'WindowBlinds') -or (Want 'Accent') -or (Want 'DeskScapes'))) {
  try { Act "write the theme catalogue and make $ThemeName the Mania suite's theme" { Py (Join-Path $Engine 'catalogue.py') --suite-theme $slug | Out-Null } }
  catch { Say "    The Mania suite's theme was not set: $($_.Exception.Message)" 'Yellow' }
}

# ---------- WindowBlinds skin ----------
Part 'WindowBlinds' {
  $skins = 'C:\Users\Public\Documents\Stardock\WindowBlinds'
  if (-not (Test-Path $skins)) { Result 'WindowBlinds' 'skipped' 'WindowBlinds 11 not installed'; return }
  if (Running 'SkinStudio') { Result 'WindowBlinds' 'skipped' 'SkinStudio is open - close it first'; return }
  $dst = Join-Path $skins $ThemeName
  $wba = Join-Path $Build "$ThemeName.wba"
  $loader = Join-Path ${env:ProgramFiles(x86)} 'Stardock\WindowBlinds\wbload.exe'
  if (-not (Test-Path $loader)) { Result 'WindowBlinds' 'skipped' "wbload.exe not found ($loader)"; return }
  Backup $dst
  # WindowBlinds only lists skins it installed itself: hand it the package rather than copying the folder
  Act "install the $ThemeName skin package with WindowBlinds' loader" {
    Start-Process $loader -ArgumentList "`"$wba`""
    Start-Sleep -Seconds 5
  }
  # The tray flyout / Start menu stay neutral dark grey: WindowBlinds must not push its own accent colour.
  $k = 'HKCU:\Software\Stardock\WindowBlinds\WB5.ini\WBLiteFX'
  Act 'turn off WindowBlinds "Apply Windows accent colour based on the current theme"' {
    if (-not (Test-Path $k)) { New-Item $k -Force | Out-Null }
    Set-ItemProperty $k -Name ApplyAccentColours -Value '0' -Type String
  }
  Act "make $ThemeName the current skin and apply it in WindowBlinds" { Activate 'WindowBlinds' | Out-Null }
  if (-not $DryRun -and (Test-Path (Join-Path $BackupDir 'windowblinds_manual.txt'))) {
    Result 'WindowBlinds' 'done' 'skin installed and selected, accent option off - Apply still to click'
    $Manual.Add("WindowBlinds: in the WindowBlinds window that opened, click ""Apply style to desktop"" (if you don't, it switches at your next sign-in).")
  } else { Result 'WindowBlinds' 'done' 'skin installed and applied, accent option off' }

  # Start11's Start menu follows the skin: highlight colour, edge line in the theme's accent, chamfered corners,
  # 50% solid, the desktop wallpaper behind it. Start11 keeps these as text values in its registry ini and reads
  # them when it starts, so it is restarted. (Values found 15 Dec 2026 by changing them in Start11 and comparing.)
  $s11 = $T.start11
  $s11Key = 'HKCU:\Software\Stardock\Start8\Start8.ini\Start8'
  $s11Exe = Join-Path ${env:ProgramFiles(x86)} 'Stardock\Start11\Start11_64.exe'
  $script:S11ConfigWasOpen = [bool](Running 'Start11Config')
  if (-not $s11 -or -not (Test-Path $s11Exe)) { Say '    Start11 not installed - Start menu colours skipped' }
  elseif (-not (Close-App 'the Start11 settings window' 'Start11Config' { Close-Windows 'Start11Config' } 'While it is open Start11 ignores new settings (and writes its own back when it closes).')) {
    Say '    Start11 settings window left open - Start menu colours skipped' 'Yellow'
    $Manual.Add('Start11: close the Start11 settings window, then run this again with -Only WindowBlinds to set the Start menu colours.')
  } else {
    $reopenS11Config = $script:S11ConfigWasOpen
    function S11Colour($c) { [string]([int]$c[0] + 256 * [int]$c[1] + 65536 * [int]$c[2]) }   # red + green*256 + blue*65536
    $shapes = @{ rounded = '0'; chamfered = '1' }                    # the Appearance corner styles (others not mapped yet)
    $want = [ordered]@{
      AccentColour           = S11Colour $s11.highlight                # "Highlight colour"
      MenuEdge               = '1'                                    # "Edge line" on
      MenuEdgeColour         = S11Colour $s11.edge                     # its colour
      MenuShape              = $shapes[[string]$s11.shape]             # "Chamfered"
      MenuAlphaValue         = [string][int][math]::Ceiling(255 * [int]$s11.solid / 100.0)   # "Menu transparency": 50% solid = 128
      S11_UseWallpaperEffect = $(if ($s11.wallpaper) { '1' } else { '0' })   # "Show the desktop wallpaper behind the menu"
      S11_WallpaperFadeAuto  = '1'                                    # "Colour over the wallpaper": Automatic, so the menu's text is easy to read (all themes, asked 27 Dec 2026; "None" leaves the value out)
    }
    Act ("set the Start11 menu (highlight RGB {0}, edge line RGB {1}, {2} corners, {3}% solid, wallpaper behind it with automatic colour over it) and restart Start11" -f ($s11.highlight -join ','), ($s11.edge -join ','), $s11.shape, $s11.solid) {
      if (-not (Test-Path $s11Key)) { New-Item $s11Key -Force | Out-Null }
      $old = [ordered]@{}
      foreach ($n in $want.Keys) { $old[$n] = (Get-ItemProperty $s11Key -Name $n -ErrorAction SilentlyContinue).$n }
      $old | ConvertTo-Json | Set-Content (Join-Path $BackupDir 'start11_menu.json') -Encoding UTF8
      foreach ($n in $want.Keys) { if ($null -ne $want[$n]) { Set-ItemProperty $s11Key -Name $n -Value $want[$n] -Type String } }
      Running 'Start11_64' | Stop-Process -Force -ErrorAction SilentlyContinue
      Start-Sleep -Seconds 1
      Start-AsUser $s11Exe 'START'
      if ($reopenS11Config) { Start-AsUser (Join-Path (Split-Path $s11Exe) 'Start11Config.exe') }   # back as it was, showing the new values
    }
    Result 'Start11' 'done' "menu highlight, edge line, $($s11.shape) corners, $($s11.solid)% solid, wallpaper (old values: start11_menu.json in the backup folder)"
  }
}

# ---------- Windows accent colour ----------
Part 'Accent' {
  Act "save the current accent colours to the backup folder" {
    reg export 'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent' (Join-Path $BackupDir 'accent_hkcu.reg') /y | Out-Null
    reg export 'HKCU\Software\Microsoft\Windows\DWM' (Join-Path $BackupDir 'dwm_hkcu.reg') /y | Out-Null
  }
  Act 'set the Windows accent colours (engine\set_accent.ps1)' { & (Join-Path $Engine 'set_accent.ps1') -Theme $slug | Out-Host }
  Result 'Accent' 'done' "$ThemeName accent shades (undo: set_accent.ps1 -Restore -From <backup folder>)"
}

# ---------- DeskScapes backdrop ----------
Part 'DeskScapes' {
  $docs = [Environment]::GetFolderPath('MyDocuments')
  $dreams = Join-Path $docs 'Stardock\Dreams'
  $video = Join-Path $Build "backdrop\$($T.backdropFile)"
  if (-not (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Stardock\DeskScapes')) -and -not (Test-Path (Join-Path $env:ProgramFiles 'Stardock\DeskScapes')) -and -not (Test-Path $dreams)) {
    Result 'DeskScapes' 'skipped' 'DeskScapes not installed'; return
  }
  if (-not (Test-Path $video)) {
    Result 'DeskScapes' 'skipped' "the backdrop video isn't on this PC yet (Theme Mania downloads it when you apply the backdrop)"; return
  }
  Act "copy the animated backdrop to $dreams" {
    New-Item -ItemType Directory -Force $dreams | Out-Null
    $there = Join-Path $dreams $T.backdropFile
    # already there (the same theme applied again): it may be playing right now, and a playing file can't be replaced
    $same = (Test-Path $there) -and ((Get-Item $there).Length -eq (Get-Item $video).Length) -and ((Get-FileHash $there).Hash -eq (Get-FileHash $video).Hash)
    if ($same) { Say '    it is already there' }
    else {
      try { Copy-Item $video $dreams -Force }
      catch {                                        # an older version of it is playing: stop the player, then replace it
        Get-Process DSHost, Deskscapes64 -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep -Seconds 2
        Copy-Item $video $dreams -Force
      }
    }
  }
  # -Monitors primary: only the main screen's place in DeskScapes' settings is written (engine\apply_app_choices.ps1)
  $onWhich = if ($Monitors -eq 'primary') { 'the main screen only' } else { 'every screen' }
  Act "set it as the backdrop on $onWhich and restart DeskScapes" { Activate 'DeskScapes' | Out-Null }
  Result 'DeskScapes' 'done' "backdrop copied and set on $onWhich"
  if ($Monitors -eq 'primary') { $Notes.Add('DeskScapes: -Monitors primary has not been tried on a PC with two screens. If the wrong screen changed, open DeskScapes, choose the screen you want there, then the backdrop, and apply it; the other screen keeps what it had.') }
  $Notes.Add("DeskScapes: if the backdrop didn't change, open DeskScapes, choose ""$([IO.Path]::GetFileNameWithoutExtension($T.backdropFile))"" and apply it. If it shows as a still picture, apply it again there once.")
}

# ---------- CursorFX ----------
Part 'CursorFX' {
  $themes = 'C:\Users\Public\Documents\Stardock\CursorFX\Themes'
  if (-not (Test-Path $themes)) { Result 'CursorFX' 'skipped' 'CursorFX not installed'; return }
  Act "copy the $ThemeName cursor into $themes" { Copy-Item (Join-Path $Build "$ThemeName.CursorFX") $themes -Force }
  Act 'make it the current cursor and restart CursorFX' { Activate 'CursorFX' | Out-Null }
  Result 'CursorFX' 'done' 'cursor copied and set'
  $Notes.Add("CursorFX: if the cursor didn't change, open CursorFX, select ""$ThemeName"" and click Apply.")
}

# Explorer restarts once per run: the icon steps only ask for it, and the Fences part (or the lines after it) does it.
# Restarting it again before it has settled keeps Fences from loading (engine\Shell.ps1).
$env:THEME_SHELL_PENDING = $null
$env:THEME_DEFER_SHELL = $(if ($DryRun) { $null } else { '1' })

# ---------- Icons ----------
Part 'Icons' {
  # The app icons in shared\icons were made from the shortcuts of the PC that built the themes. On any other PC,
  # collect that PC's shortcut icons and make the theme's versions of them first.
  $madeOn = Get-Content ([IO.Path]::Combine($Lib, 'shared\icons\machine.txt')) -ErrorAction SilentlyContinue
  if ($madeOn -ne $env:COMPUTERNAME) {
    $mi = [IO.Path]::Combine($env:ProgramData, 'ThemeMania\icons')
    $env:THEME_ICON_SRC = $mi
    $was = [IO.Path]::Combine($env:ProgramData, 'ThemeInstaller')        # its name before version 1.2
    if (-not $DryRun -and (Test-Path $was) -and -not (Test-Path (Split-Path $mi))) { Move-Item $was (Split-Path $mi) }
    Act "collect this PC's shortcut icons into $mi (read-only)" {
      New-Item -ItemType Directory -Force $mi | Out-Null
      & (Join-Path $Engine 'extract_icons.ps1') -Out $mi | Select-Object -First 1 | Out-Host
    }
    Act "make $ThemeName versions of this PC's app icons" {
      Py (Join-Path $Engine 'icons.py') tiles | Select-Object -Last 1 | Out-Host
      Py (Join-Path $Engine 'recolor.py') build | Select-Object -Last 1 | Out-Host
    }
  }
  $state = $T.iconsInstall                                           # shared by every theme
  $ai = Join-Path $Engine 'apply_icons.ps1'
  # icons applied before the theme library existed live in "<Name> Icons": move them to the shared folder once
  $legacy = @(Get-ChildItem 'C:\Users\Public\Documents' -Directory -Filter '* Icons' |
              Where-Object { $_.FullName -ne $state -and (Test-Path (Join-Path $_.FullName 'state_*.json')) })
  foreach ($old in $legacy) {
    if (Test-Path (Join-Path $state 'state_*.json')) { Say "    note: $($old.FullName) also has icon state files - left alone" 'Yellow'; continue }
    Act "move the icons applied from $($old.FullName) to $state (re-points shortcuts and registry once)" {
      & (Join-Path $Engine 'repoint_icons.ps1') -From $old.FullName -To $state | Out-Host
    }
    if ($DryRun) { & (Join-Path $Engine 'repoint_icons.ps1') -From $old.FullName -To $state -DryRun | Select-Object -Last 1 | ForEach-Object { Say "      $_" 'DarkCyan' } }
  }
  $done = @()
  foreach ($p in 'user', 'navpane', 'shellitems', 'admin', 'knownfolders') {
    if ((Test-Path (Join-Path $state "state_$p.json")) -or ($legacy -and (Test-Path (Join-Path $legacy[0].FullName "state_$p.json")))) { Say "    icons '$p' already applied - skipped"; continue }
    Act "apply icons: $p" { & $ai -Theme $slug -Part $p | Select-Object -Last 2 | Out-Host }
    $done += $p
  }
  foreach ($p in 'extra', 'extra2', 'extra3', 'extra4') {
    if ((Test-Path (Join-Path $state "state_${p}_registry.json")) -or ($legacy -and (Test-Path (Join-Path $legacy[0].FullName "state_${p}_registry.json")))) { Say "    icons '$p' already applied - skipped"; continue }
    Act "apply icons: $p" { & $ai -Theme $slug -Part $p -RegistryOnly | Select-Object -Last 2 | Out-Host }
    $done += $p
  }
  if ((Test-Path (Join-Path $state 'state_taskbar_pins.json')) -or ($legacy -and (Test-Path (Join-Path $legacy[0].FullName 'state_taskbar_pins.json')))) { Say '    taskbar pin icons already applied - skipped' }
  else { Act "give taskbar pins their $ThemeName icons" { & (Join-Path $Engine 'fix_taskbar_pins.ps1') -Theme $slug | Select-Object -Last 2 | Out-Host } }
  # make this theme's icon files the live ones (same file names for every theme, so nothing else changes)
  Act "put the $ThemeName system icons in $state\system" {
    robocopy (Join-Path $Build 'icons\out\system') (Join-Path $state 'system') /E /IS /IT /NFL /NDL /NJH /NJS /NP | Out-Null
    Set-Content (Join-Path $state 'active_theme.txt') $slug
  }
  Act 'use the recoloured app icon style and rebuild the icon cache (Explorer restarts)' {
    & (Join-Path $Engine 'use_icon_style.ps1') -Theme $slug recolour | Out-Host
  }
  Result 'Icons' 'done' $(if ($done) { 'applied: ' + ($done -join ', ') } else { "already applied; $ThemeName icon files made live" })
  $Notes.Add('Icons: apps installed after this run keep their own icons - run  -Only Icons  again once they are installed. Shortcuts that no longer exist are skipped.')
}

# ---------- Fences ----------
Part 'Fences' {
  if (-not (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Stardock\Fences\Fences.exe'))) { Result 'Fences' 'skipped' 'Fences not installed'; return }
  Act "set the $ThemeName Fences colours and restart Fences" { Activate 'Fences' | Out-Null }
  Result 'Fences' 'done' 'colours, outline, corners and per-fence colours set'
}

$env:THEME_DEFER_SHELL = $null
if ($env:THEME_SHELL_PENDING) {                    # icons changed and the Fences part didn't restart Explorer
  $env:THEME_SHELL_PENDING = $null
  Say '    restarting Explorer to show the new icons'
  & (Join-Path $Engine 'clear_icon_caches.ps1') | Out-Host
}

# ---------- Sounds ----------
Part 'Sounds' {
  if (-not (Test-Path (Join-Path $Build 'sounds\scheme.json'))) {
    Result 'Sounds' 'skipped' "the theme's sounds aren't on this PC yet (Theme Mania downloads them when you apply the sound scheme)"; return
  }
  Act "install the ""$ThemeName"" sound scheme and make it current" { & (Join-Path $Engine 'install_sounds.ps1') -Theme $slug | Out-Host }
  Result 'Sounds' 'done' "$ThemeName sound scheme"
}

# ---------- PowerShell prompt line (part of Terminal) ----------
# A prompt in the theme's colours:   <> D:\Some\Folder >   (the marks are drawn with Unicode shapes).
# The prompt is one small file beside the PowerShell profile, and the profile gets one line that loads it.
# PowerShell only loads a profile when its execution policy allows scripts; where it doesn't, nothing is written
# (a profile would only print an error at every start) and the summary says how to allow it.
function Set-ThemePrompt {
  $docs = [Environment]::GetFolderPath('MyDocuments')
  $targets = @(@{ Name = 'Windows PowerShell'; Dir = (Join-Path $docs 'WindowsPowerShell'); Exe = 'powershell.exe' })
  if (Get-Command pwsh.exe -ErrorAction SilentlyContinue) { $targets += @{ Name = 'PowerShell 7'; Dir = (Join-Path $docs 'PowerShell'); Exe = 'pwsh.exe' } }
  $u = $T.ui
  function Rgb($c) { '{0};{1};{2}' -f $c[0], $c[1], $c[2] }
  $body = @"
# Theme Mania prompt line ($ThemeName). Written by Setup-Theme.ps1 and replaced when you switch theme.
# To remove it: delete this file (the line in the profile beside it then does nothing).
function global:prompt {
  `$ok = `$?
  `$here = `$executionContext.SessionState.Path.CurrentLocation.Path
  `$more = '>' * `$nestedPromptLevel
  if (-not `$Host.UI.SupportsVirtualTerminal) { return "PS `$here`$more> " }
  `$e = [char]27
  if (`$here -eq `$HOME) { `$here = '~' } elseif (`$here.StartsWith(`$HOME + '\')) { `$here = '~' + `$here.Substring(`$HOME.Length) }
  `$admin = if (`$global:ThemeManiaIsAdmin) { "`${e}[38;2;$(Rgb $u.warn)madmin " } else { '' }
  `$mark = if (`$ok) { "`${e}[38;2;$(Rgb $u.accent)m" } else { "`${e}[38;2;$(Rgb $u.warn)m" }
  "`${e}[38;2;$(Rgb $u.accent)m`$([char]0x25C6) `$admin`${e}[38;2;$(Rgb $u.accentHi)m`$here`${e}[38;2;$(Rgb $u.dim)m`$more `$mark`$([char]0x276F)`${e}[0m "
}
`$global:ThemeManiaIsAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
"@
  $line = 'if (Test-Path "$PSScriptRoot\ThemeManiaPrompt.ps1") { . "$PSScriptRoot\ThemeManiaPrompt.ps1" }   # Theme Mania prompt line'
  $done = @(); $blocked = @()
  foreach ($tg in $targets) {
    $pol = try { (& $tg.Exe -NoProfile -NonInteractive -Command "'MachinePolicy','UserPolicy','CurrentUser','LocalMachine' | ForEach-Object { Get-ExecutionPolicy -Scope `$_ } | Where-Object { `$_ -ne 'Undefined' } | Select-Object -First 1" 2>$null | Select-Object -First 1) } catch { '' }
    if ("$pol" -notin 'RemoteSigned', 'Unrestricted', 'Bypass') { $blocked += $tg.Name; continue }
    $file = Join-Path $tg.Dir 'ThemeManiaPrompt.ps1'
    $profileFile = Join-Path $tg.Dir 'Microsoft.PowerShell_profile.ps1'
    Backup $file; Backup $profileFile
    Act "set the $ThemeName prompt line for $($tg.Name)" {
      New-Item -ItemType Directory -Force $tg.Dir | Out-Null
      [IO.File]::WriteAllText($file, $body, (New-Object System.Text.UTF8Encoding($true)))
      $have = if (Test-Path $profileFile) { Get-Content $profileFile -Raw } else { '' }
      if ("$have" -notmatch 'ThemeManiaPrompt\.ps1') {
        $sep = if ($have -and -not $have.EndsWith("`n")) { "`r`n" } else { '' }
        Add-Content -Path $profileFile -Value ($sep + $line) -Encoding UTF8
      }
    }
    $done += $tg.Name
  }
  if ($blocked) { $Notes.Add("Prompt line not set for $($blocked -join ' and '): PowerShell there does not load profiles (its execution policy blocks scripts). To allow your own scripts, run this once in PowerShell, then apply the theme again:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned") }
  if ($done) { return "prompt line set ($($done -join ', '))" }
  return 'prompt line not set (see Good to know)'
}

# ---------- Windows Terminal ----------
Part 'Terminal' {
  $promptNote = Set-ThemePrompt
  $wt ="$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
  if (-not (Test-Path $wt)) { Result 'Terminal' 'skipped' "open Windows Terminal once first so it creates its settings; $promptNote"; return }
  if (-not $havePython -and -not (Test-Path (Join-Path $Build 'palette.json'))) { Result 'Terminal' 'skipped' "needs Python + Pillow; $promptNote"; return }
  $out = Join-Path $Build 'wt\settings.json'
  Backup $wt
  Act "add the $ThemeName colour scheme and theme to Windows Terminal (keeps your profiles)" {
    New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
    if ($havePython -and (Test-PaletteOld)) { Py (Join-Path $Engine 'theme.py') palette | Out-Null }
    Cs terminal $Build $wt $out | Out-Null
    Copy-Item $out $wt -Force
  }
  Result 'Terminal' 'done' "$ThemeName scheme + theme set as default; $promptNote"
}

# ---------- Steam (Millennium) ----------
Part 'Steam' {
  if (-not $Steam) {
    try { $Steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction Stop).SteamPath -replace '/', '\' } catch { $Steam = 'D:\Steam' }
  }
  if (-not (Test-Path ([IO.Path]::Combine($Steam, 'steamui\css')))) { Result 'Steam' 'skipped' "Steam not found at $Steam"; return }
  if (-not (Test-Path ([IO.Path]::Combine($Steam, 'millennium')))) {
    Result 'Steam' 'skipped' 'Millennium not installed'
    $Manual.Add("Steam: install Millennium with $Lib\shared\downloads\millennium\MillenniumInstaller-Windows.exe (start Steam once afterwards), then run  -Only Steam  again.")
    return
  }
  if (-not $havePython) { Result 'Steam' 'skipped' 'needs Python + Pillow'; return }
  $steamExe = [IO.Path]::Combine($Steam, 'steam.exe')
  $steamWasOpen = [bool](Running 'steam')
  if (-not (Close-App 'Steam' @('steam', 'steamwebhelper') { Start-AsUser $steamExe '-shutdown' } 'It has to close while its theme is built (if a game or download is running, answer n).')) {
    Result 'Steam' 'skipped' 'Steam was open'
    $Manual.Add("Steam: exit Steam (Steam menu > Exit), then run  Setup-Theme.ps1 -Theme $slug -Only Steam  again.")
    return
  }
  $env:THEME_STEAM = $Steam
  Act "build the $ThemeName Steam theme from this Steam version into $Steam\millennium\themes\$ThemeName" { Py (Join-Path $Engine 'steam_theme.py') | Select-Object -Last 1 | Out-Host }
  $cfg = ([IO.Path]::Combine($Steam, 'millennium\config\config.json'))
  if (Test-Path $cfg) {
    Backup $cfg
    Act "make $ThemeName the active Millennium theme" {
      Py -c "import json,sys; p=sys.argv[1]; c=json.load(open(p,encoding='utf-8')); c.setdefault('themes',{})['activeTheme']=sys.argv[2]; json.dump(c,open(p,'w',encoding='utf-8'),indent=2)" $cfg $ThemeName
    }
    Result 'Steam' 'done' "theme built and selected$(if ($steamWasOpen) { ', Steam restarted' })"
  } else {
    Result 'Steam' 'done' 'theme built'
    $Manual.Add("Steam: start Steam, then Steam menu > Millennium > Settings > Themes > pick ""$ThemeName"".")
  }
  if ($steamWasOpen) { Act 'start Steam again' { Start-AsUser $steamExe } }
}

# ---------- things only you can do ----------
Part 'Edge' {
  # Edge takes an unpacked theme from the --load-extension switch, but only when it starts fresh (no Edge running),
  # and it then keeps the theme on later starts. So: close Edge (asking first), start it once with the switch as you
  # (not as administrator), and confirm the theme in Edge's own Preferences file.
  $edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $edge) { Result 'Edge' 'skipped' 'Edge not installed'; return }
  $folder = Join-Path $Build 'edge_theme'
  # A second, theme-independent add-on goes in with the theme: it keeps text typed into web page fields readable.
  # (The skin makes Windows' standard text light, and browsers borrow that colour on light pages: without the add-on
  # a site that only sets a white field background shows light text on white.) Colours only, no code.
  $fields = Join-Path $Lib 'shared\browser_fields'
  if (-not (Test-Path (Join-Path $fields 'manifest.json'))) { $fields = $null }
  $prefs = Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\User Data\Default\Preferences'
  function EdgeFields {                            # is the add-on loaded: Edge records its folder in one of two files
    if (-not $fields) { return $true }
    $needle = $fields.Replace('\', '\\')
    foreach ($f in $prefs, (Join-Path (Split-Path $prefs) 'Secure Preferences')) {
      if ((Test-Path $f) -and (Get-Content $f -Raw).Contains($needle)) { return $true }
    }
    return $false
  }
  $load = if ($fields) { "$folder,$fields" } else { $folder }
  function EdgeTheme { if (Test-Path $prefs) { try { (Get-Content $prefs -Raw | ConvertFrom-Json).extensions.theme.pack } catch { $null } } }
  $byHand = "Edge: open edge://extensions, turn on Developer mode, click Load unpacked and choose $folder (keep that folder)."
  $fieldsByHand = "Edge: to keep text in web page fields readable, open edge://extensions, turn on Developer mode, click Load unpacked and choose $fields (keep that folder)."
  if ((EdgeTheme) -eq $folder -and (EdgeFields)) { Result 'Edge' 'done' 'theme already loaded'; return }
  if ($DryRun) {
    Act "close Edge$(if (Running 'msedge') { ' (it is open: you would be asked first)' }), then start it once with the $ThemeName theme and the field colours add-on loaded" {}
    Result 'Edge' 'done' 'Edge restarted with the theme'
    return
  }
  $closed = Close-App 'Edge' 'msedge' { Close-Windows 'msedge' } 'It has to close and restart to load the theme (your tabs come back if Edge is set to continue where you left off).'
  if (-not $closed) {
    if (Running 'msedge') {
      Result 'Edge' 'skipped' 'Edge was open'
      $Manual.Add("Edge: close Edge and run  Setup-Theme.ps1 -Theme $slug -Only Edge  (or load it by hand - $byHand)")
    } else { Result 'Edge' 'failed' 'Edge would not close'; $Manual.Add($byHand) }
    return
  }
  Act "start Edge with the $ThemeName theme loaded" { Start-AsUser $edge "--load-extension=`"$load`"" }
  for ($i = 0; $i -lt 30 -and -not ((EdgeTheme) -eq $folder -and (EdgeFields)); $i++) { Start-Sleep -Seconds 1 }
  if ((EdgeTheme) -ne $folder) { Result 'Edge' 'failed' 'Edge started but the theme did not load'; $Manual.Add($byHand) }
  elseif (-not (EdgeFields)) { Result 'Edge' 'done' 'theme loaded; the field colours add-on did not load'; $Manual.Add($fieldsByHand) }
  else { Result 'Edge' 'done' 'theme loaded (Edge keeps it from now on)' }
}
Part 'Opus' {
  # A Lister Theme (.dlt, built by engine\opus_theme.py) holds colours only. Copy it into Opus's Themes folder and
  # load it with Opus's own command (Prefs THEMENAME=<name> THEMELOAD) - no dialogs, Opus stays open. That command
  # keeps no backup of the old colours, so prefs.oxc is backed up first. Opus saves the new colours within ~20 s.
  $dopus = Join-Path $env:ProgramFiles 'GPSoftware\Directory Opus'
  if (-not (Test-Path (Join-Path $dopus 'dopus.exe'))) { Result 'Opus' 'skipped' 'Directory Opus not installed'; return }
  $info = Join-Path $Build 'opus\opus.json'
  if (-not (Test-Path $info)) { Result 'Opus' 'skipped' "no Opus theme built (Build-Theme.ps1 -Theme $slug -Only opus)"; return }
  $o = Get-Content $info -Raw | ConvertFrom-Json
  $cfg = Join-Path $env:APPDATA 'GPSoftware\Directory Opus'
  $prefs = Join-Path $cfg 'ConfigFiles\prefs.oxc'
  if (-not (Test-Path $prefs)) { Result 'Opus' 'skipped' 'open Directory Opus once first (it has no settings yet)'; return }
  $key = @($o.check.PSObject.Properties)[0]
  $marker = '{0}="{1}"' -f $key.Name, $key.Value
  function OpusHas { (Get-Content $prefs -Raw) -match [regex]::Escape($marker) }
  if (OpusHas) { Result 'Opus' 'done' 'theme already applied'; return }
  Act "back up Opus colours, copy $($o.file) into Opus's Themes folder and load it" {
    Backup $prefs
    $themes = Join-Path $cfg 'Themes'
    New-Item -ItemType Directory -Force $themes | Out-Null
    Copy-Item (Join-Path $Build "opus\$($o.file)") $themes -Force
    Start-AsUser (Join-Path $dopus 'dopusrt.exe') "/cmd Prefs THEMENAME=`"$($o.name)`" THEMELOAD"
  }
  if ($DryRun) { Result 'Opus' 'done' '(dry run)'; return }
  for ($i = 0; $i -lt 40 -and -not (OpusHas); $i++) { Start-Sleep -Seconds 1 }
  if (OpusHas) { Result 'Opus' 'done' "$ThemeName colours loaded (your fonts and layout are unchanged)" }
  else {
    Result 'Opus' 'failed' 'Opus did not load the theme'
    $Manual.Add("Opus: Settings > Preferences > Colours and Fonts > Themes, pick $($o.name) and click Apply.")
  }
}
# ---------- Chrome, Firefox, VS Code, Notepad++ ----------
# The work is done by ThemeManiaBuilder.exe (app\ThemeMania.Builder\Setup, tested against made-up folders). It never
# closes a program: it is told which ones are open and works round them. Every file it changes is first copied to
# backups\app_themes_<date-time>\ .
$AppBackupDir = Join-Path $Lib "backups\app_themes_$Stamp"
function AppTheme($part, $app, $processes) {
  $open = @(Running $processes | ForEach-Object { $_.ProcessName } | Select-Object -Unique)
  $more = @('--backup', $AppBackupDir)
  if ($open) { $more += @('--running', ($open -join ',')) }
  $r = Installer $app $more
  $note = $r.note
  if (Test-Path $AppBackupDir) { $note += " (changed files were copied first to backups\app_themes_$Stamp)" }
  Result $part $r.status $note
}
Part 'Chrome' {
  # Google Chrome 137 and later ignores --load-extension, so unlike Edge the theme cannot be loaded for you: the part
  # checks whether it is already loaded and otherwise lists the by-hand steps (chrome://extensions > Load unpacked).
  AppTheme 'Chrome' 'chrome' @('chrome')
}
Part 'Firefox' {
  # Release Firefox refuses unsigned themes, so the colours go in as style rules in the profile: chrome\theme-mania.css,
  # one @import line in userChrome.css / userContent.css, and a marked block in user.js. Shown when Firefox next starts.
  AppTheme 'Firefox' 'firefox' @('firefox')
}
Part 'VSCode' {
  # The colour-theme extension is copied into .vscode\extensions and workbench.colorTheme is set in settings.json
  # (also for VS Code Insiders and VSCodium when they are there).
  AppTheme 'VSCode' 'vscode' @('Code', 'Code - Insiders', 'VSCodium')
}
Part 'NotepadPP' {
  # The theme file goes in %APPDATA%\Notepad++\themes and config.xml selects it - only while Notepad++ is closed
  # (it rewrites config.xml when it exits). An open Notepad++ is left alone, with its documents.
  AppTheme 'NotepadPP' 'notepadpp' @('notepad++')
}
# ---------- lock screen picture, screensaver ----------
# The choices and the screensaver's registry values are made by ThemeManiaBuilder.exe too. The lock screen picture itself
# is set by engine\set_lockscreen.ps1 with Windows' own call.
Part 'LockScreen' {
  # The picture is build\<theme>\lockscreen\lockscreen_<size>.jpg. It is set for you only, with no administrator
  # rights, through Windows.System.UserProfile.LockScreen; the picture showing before is saved to the backup folder
  # first. The sign-in screen switch is reported, never changed.
  $setLock = Join-Path $Engine 'set_lockscreen.ps1'
  $reportFile = Join-Path $env:TEMP "thememania_lockscreen_$PID.json"
  try {
    (& $setLock -Report) | Set-Content $reportFile -Encoding UTF8     # reads only, so also done in a dry run
    $r = Installer 'lockscreen' @('--backup', $BackupDir, '--report', $reportFile)
  } finally { Remove-Item $reportFile -Force -ErrorAction SilentlyContinue }
  if ($r.status -ne 'apply') { Result 'LockScreen' $r.status $r.note; return }
  if ($DryRun) {
    Act "save the lock screen picture showing now to the backup folder, then set $($r.image)" {}
    Result 'LockScreen' 'done' $r.note
    return
  }
  try {
    Say "    save the lock screen picture showing now to the backup folder, then set $($r.image)"
    $out = (& $setLock -Image $r.image -BackupDir $BackupDir) | ConvertFrom-Json
  } catch {
    Result 'LockScreen' 'by hand' "Windows would not take the picture ($($_.Exception.Message))"
    $Manual.Add("$($r.by_hand).")
    return
  }
  if ($out.spotlightAfter) { $Manual.Add('Lock screen: Windows Spotlight still seems to be on, so the picture may not show. Choose "Picture" in Settings > Personalisation > Lock screen > Personalise your lock screen.') }
  Result 'LockScreen' 'done' "$($r.note)$(if ($out.previousSaved) { ' (the picture before it: lockscreen_previous.jpg in the backup folder)' } else { ' (Windows did not hand out the picture before it)' })"
}
Part 'Screensaver' {
  # One program for every theme: ThemeMania.scr is copied to %LOCALAPPDATA%\ThemeMania\Screensaver with a
  # screensaver.ini naming the theme's backdrop video, and Windows is pointed at it (Control Panel\Desktop
  # SCRNSAVE.EXE). The wait is only set when there is none. The screensaver set before is noted for undo.
  if ($havePython -and -not $DryRun -and -not (Test-Path (Join-Path $Lib 'shared\screensaver\ThemeMania.scr'))) {
    try { Act "make ThemeMania.scr from its source with Windows' own C# compiler" { Py (Join-Path $Engine 'screensaver.py') compile | Select-Object -Last 1 | Out-Host } }
    catch { Say "    $($_.Exception.Message)" 'Yellow' }          # the part then says that the program is missing
  }
  $r = Installer 'screensaver' @('--backup', $BackupDir, '--monitors', $Monitors)
  Result 'Screensaver' $r.status $r.note
}
if (-not (Want 'Fences') -and $T.fences) { $Notes.Add("Fences (not part of this run - the Fences part sets these itself): $($T.fences)") }
if (-not (Want 'WindowBlinds')) { $Notes.Add('Start11: its Start menu colours are set by the WindowBlinds part.') }

# Fences loads into Explorer some seconds after it starts: make sure it came back after the restarts above
if (((Want 'Fences') -or (Want 'Icons')) -and -not $DryRun -and (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Stardock\Fences\Fences.exe'))) {
  Say "`nChecking that Fences is back (up to a minute)..."
  if ((Confirm-Fences) -eq $false) {
    Say '    Fences did not load' 'Yellow'
    $Manual.Add('Fences: your fences have not come back yet. Sign out of Windows and in again, and they will load.')
  } else { Say '    done' }
}

# CursorFX can close when Explorer restarts (the Fences and Icons parts restart it after the cursor was set): start it again
if ((Want 'CursorFX') -and -not $DryRun) {
  $cfxExe = Join-Path ${env:ProgramFiles(x86)} 'Stardock\CursorFX\CursorFX.exe'
  if ((Test-Path $cfxExe) -and -not (Get-Process CursorFX -ErrorAction SilentlyContinue)) {
    Start-Sleep -Seconds 3
    Say "`nCursorFX closed when Explorer restarted - starting it again" 'Yellow'
    Start-Process explorer.exe -ArgumentList "`"$cfxExe`""
  }
}

# ---------- summary ----------
Say "`n================ Summary ================" 'Cyan'
$Results | Format-Table -AutoSize -Wrap | Out-String | Write-Host
if ($Manual.Count) {
  Say 'Still to do by hand:' 'Cyan'
  $i = 1; foreach ($m in $Manual) { Say ("  {0}. {1}" -f $i, $m); $i++ }
} else { Say 'Nothing to do by hand.' 'Green' }
if ($Notes.Count) { Say "`nGood to know:" 'DarkCyan'; foreach ($m in $Notes) { Say "  - $m" 'DarkGray' } }
if (-not $DryRun) {
  $log = Join-Path $BackupDir 'setup_log.txt'
  @("$ThemeName setup $Stamp", ($Results | Format-Table -AutoSize -Wrap | Out-String), 'Still to do by hand:') + $Manual + @('', 'Good to know:') + $Notes |
    Out-File $log -Encoding utf8
  Say "`nLog and backups: $BackupDir" 'Cyan'
}
