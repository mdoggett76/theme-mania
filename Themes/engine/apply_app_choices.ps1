<#
  Make the apps actually use a theme that Setup-Theme.ps1 has installed: the clicks that used to be manual.

      .\apply_app_choices.ps1 -Theme aqua -DryRun        show what would change
      .\apply_app_choices.ps1 -Theme aqua                 do it (a normal or administrator window)
      -Only WindowBlinds,DeskScapes,CursorFX,Fences       just some of them
      -BackupDir <folder>                                 where to save the settings first (default: a new
                                                         backups\apps_<theme>_<date-time> folder)
      -Monitors all|primary                               DeskScapes: every screen (default) or the main screen only

  WindowBlinds  records the theme's skin as the current one (WB5.ini\WBLiteFX SkinSet: used at the next sign-in),
                opens WindowBlinds with it selected and presses "Apply style to desktop" (engine\WbApply.cs finds the
                button by its colour and posts it a click; the mouse is not moved). WindowBlinds only switches skin
                live from its own window (tested 12 Dec 2026: restarting its service or wbload does not). The Apply
                is confirmed by WB5.ini\Recent "next" going up; if it isn't, the window is left open to click it, and
                windowblinds_manual.txt is written to the backup folder (Setup-Theme.ps1 then lists the click)
  DeskScapes    sets the backdrop video (VideoSample\LastVideo, LastVideo0-15), then restarts DeskScapes.
                DeskScapes keeps one numbered place per screen (AppliedDream0-15, Plugin0-15, LastVideo0-15) beside
                the unnumbered one. -Monitors all writes them all. -Monitors primary writes the unnumbered one and
                the main screen's number only, so the other screens keep what they show. Which number belongs to
                which screen is not documented by Stardock: the main screen's place in Windows' own list of
                screens is used (0 on a one-screen PC). Not yet tried on a PC with two screens.
  CursorFX      makes the theme's cursor the current one (registry + CurrentTheme.CursorFX), then restarts CursorFX
  Fences        sets the colours, outline, title-bar shading and corners, plus each named fence's own colours, then
                restarts Explorer: Fences 7 draws the fences inside Explorer (DesktopDock64.dll) and only re-reads its
                colours when Explorer starts. Fences.exe is just its settings window / sign-in starter.

  Each app is stopped before its settings are written (they save their settings when they close) and started again
  afterwards as you, not as administrator. Every registry key and file is exported to the backup folder first.
#>
param([Parameter(Mandatory)][string]$Theme, [switch]$DryRun, [string[]]$Only, [string]$BackupDir,
      [ValidateSet('all', 'primary')][string]$Monitors = 'all')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1')
. (Join-Path $PSScriptRoot 'Shell.ps1')
$t = Get-ThemeInfo $Theme
$name = $t.name
if ($Only) { $Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
if (-not $BackupDir) { $BackupDir = Join-Path $t.lib ("backups\apps_{0}_{1}" -f $t.slug, (Get-Date -Format 'yyyy-MM-dd_HHmmss')) }
if (-not $DryRun) { New-Item -ItemType Directory -Force $BackupDir | Out-Null }
$SD = Join-Path ${env:ProgramFiles(x86)} 'Stardock'
$done = New-Object System.Collections.Generic.List[string]

function Say($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }
function Want($p) { -not $Only -or $Only -contains $p }
function Act($what, [scriptblock]$do) { if ($DryRun) { Say "    [dry run] would $what" 'DarkCyan' } else { Say "    $what"; & $do } }
function Save-Key($key, $file) {                    # reg export, before anything is written
  if ($DryRun) { return }
  if (-not (Test-Path "Registry::$($key -replace '^HKCU\\', 'HKEY_CURRENT_USER\')")) { return }   # fresh install: no key yet, nothing to save (reg's error would stop the part)
  reg export $key (Join-Path $BackupDir $file) /y 2>$null | Out-Null
}
function Argb($rgb) { [BitConverter]::ToInt32([byte[]]@($rgb[2], $rgb[1], $rgb[0], 0xFF), 0) }   # 0xFFRRGGBB as a signed DWORD
function Stop-App($procNames) {
  $p = @(Get-Process -Name $procNames -ErrorAction SilentlyContinue)
  if ($p) { $p | Stop-Process -Force; Start-Sleep -Seconds 2 }
  return [bool]$p
}
function Start-AsUser($exe, $arguments = '') {     # start it as you, not as administrator, the way Windows does at sign-in
  if (-not (Test-Path $exe)) { return }
  if ($arguments) {                                # explorer can't pass arguments, but it can open a shortcut that has them
    $lnk = Join-Path $env:TEMP ("start_{0}.lnk" -f [IO.Path]::GetFileNameWithoutExtension($exe))
    $sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $sc.TargetPath = $exe; $sc.Arguments = $arguments; $sc.WorkingDirectory = Split-Path $exe; $sc.Save()
    Start-Process explorer.exe -ArgumentList "`"$lnk`""
    # the shortcut is left in place (it is tiny and reused next time): deleting it after a fixed wait made Windows
    # report "no app associated" when Explorer was slow to open it (seen with Steam, 28 Dec 2026)
    $until = (Get-Date).AddSeconds(20); $pn = [IO.Path]::GetFileNameWithoutExtension($exe)
    while (-not (Get-Process -Name $pn -ErrorAction SilentlyContinue) -and (Get-Date) -lt $until) { Start-Sleep -Milliseconds 500 }
  } else { Start-Process explorer.exe -ArgumentList "`"$exe`"" }
}
function Show($label, $old, $new) { Say ("      {0,-28} {1}  ->  {2}" -f $label, $old, $new) 'DarkGray' }

Say "Applying $name in the apps $(if ($DryRun) { '(DRY RUN)' })" 'Cyan'

# ---------------------------------------------------------------- WindowBlinds
if (Want 'WindowBlinds') {
  Say "`n== WindowBlinds" 'Green'
  $uis = Join-Path 'C:\Users\Public\Documents\Stardock\WindowBlinds' "$name\$($t.skinFile)"
  $k = 'HKCU:\Software\Stardock\WindowBlinds\WB5.ini\WBLiteFX'
  if (-not (Get-Service WindowBlinds -ErrorAction SilentlyContinue)) { Say '    WindowBlinds not installed - skipped' 'Yellow' }
  elseif (-not (Test-Path $uis)) { Say "    $uis not found - run Setup-Theme.ps1 -Theme $($t.slug) first (it installs the skin)" 'Yellow' }
  else {
    $cur = (Get-ItemProperty $k -ErrorAction SilentlyContinue).SkinSet
    Show 'current skin' $cur $uis
    Save-Key 'HKCU\Software\Stardock\WindowBlinds\WB5.ini\WBLiteFX' 'windowblinds_wblitefx.reg'
    Act "make $name the current skin and press 'Apply style to desktop' in WindowBlinds" {
      Stop-App 'WB11Config' | Out-Null                     # an open window would keep showing the old selection
      Set-ItemProperty $k SkinSet $uis
      Set-ItemProperty $k SkinSet2 $name
      Set-ItemProperty $k SkinSubColour '-1'
      $rk = 'HKCU:\Software\Stardock\WindowBlinds\WB5.ini\Recent'   # "next" goes up each time a style is applied
      $before = (Get-ItemProperty $rk -ErrorAction SilentlyContinue).next
      Start-AsUser (Join-Path $SD 'WindowBlinds\WB11Config.exe')
      $applied = $false
      try {
        if (-not ('WbApply' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'WbApply.cs') -ReferencedAssemblies System.Drawing }
        $pressed = $false
        for ($i = 0; $i -lt 30 -and -not $pressed; $i++) {
          Start-Sleep -Milliseconds 750
          $cfg = Get-Process WB11Config -ErrorAction SilentlyContinue | Select-Object -First 1
          if ($cfg) { $pressed = [WbApply]::Run($cfg.Id, $true) }
        }
        Say "      $([WbApply]::Log)" 'DarkGray'
        for ($i = 0; $pressed -and $i -lt 40 -and -not $applied; $i++) {
          Start-Sleep -Milliseconds 500
          $applied = "$((Get-ItemProperty $rk -ErrorAction SilentlyContinue).next)" -ne "$before"
        }
      } catch { Say "      automatic Apply failed: $($_.Exception.Message)" 'Yellow' }
      if ($applied) {
        Say "      WindowBlinds applied $name" 'Green'
        Start-Sleep -Seconds 3
        Stop-App 'WB11Config' | Out-Null
      } else {
        Say "      -> in WindowBlinds, click 'Apply style to desktop' (it switches at your next sign-in anyway)" 'Yellow'
        Set-Content (Join-Path $BackupDir 'windowblinds_manual.txt') "WindowBlinds did not confirm the Apply" -Encoding UTF8
      }
    }
    $done.Add('WindowBlinds')
  }
}

# ---------------------------------------------------------------- DeskScapes
if (Want 'DeskScapes') {
  Say "`n== DeskScapes" 'Green'
  $video = Join-Path ([Environment]::GetFolderPath('MyDocuments')) "Stardock\Dreams\$($t.backdropFile)"
  $k = 'HKCU:\Software\Stardock\DeskScapes\VideoSample'
  $exe = Join-Path $SD 'DeskScapes\Deskscapes64.exe'
  if (-not (Test-Path $exe)) { Say '    DeskScapes not installed - skipped' 'Yellow' }
  elseif (-not (Test-Path $video)) { Say "    $video not found - run Setup-Theme.ps1 -Theme $($t.slug) first (it copies the backdrop)" 'Yellow' }
  else {
    # the numbered places to write: all sixteen, or only the main screen's (see the notes at the top)
    $slots = @(0..15)
    $screens = 1
    if ($Monitors -eq 'primary') {
      Add-Type -AssemblyName System.Windows.Forms
      $all = [System.Windows.Forms.Screen]::AllScreens
      $screens = $all.Count
      $main = 0
      for ($i = 0; $i -lt $all.Count; $i++) { if ($all[$i].Primary) { $main = $i } }
      $slots = @($main)
      Say "    -Monitors primary: $screens screen(s) connected, the main one is number $main in Windows' list" 'DarkGray'
    }
    $names = @('LastVideo', 'PreviewVideo') + ($slots | ForEach-Object { "LastVideo$_" })
    Show 'backdrop (LastVideo)' (Get-ItemProperty $k -ErrorAction SilentlyContinue).LastVideo $video
    Save-Key 'HKCU\Software\Stardock\DeskScapes\VideoSample' 'deskscapes_videosample.reg'
    Save-Key 'HKCU\Software\Stardock\DeskScapes' 'deskscapes.reg'
    $where = if ($Monitors -eq 'primary') { "for the main screen only (places: unnumbered and $($slots -join ','); the other screens keep theirs)" } else { 'for every monitor' }
    Act "set the $name backdrop $where and restart DeskScapes" {
      Stop-App 'Deskscapes64', 'DSHost' | Out-Null
      if (-not (Test-Path $k)) { New-Item $k -Force | Out-Null }
      foreach ($n in $names) { Set-ItemProperty $k $n $video }
      # which backdrop is applied and which player shows it: blank on a fresh install, and then nothing plays
      $kd = 'HKCU:\Software\Stardock\DeskScapes'
      $plugin = Join-Path $SD 'DeskScapes\deskscapesvideo.dll'
      foreach ($n in @('') + $slots) {
        Set-ItemProperty $kd "AppliedDream$n" $video
        Set-ItemProperty $kd "Plugin$n" $plugin
      }
      Set-ItemProperty $kd 'AppliedDreamFailReason' '0'
      Restart-Service DeskScapes11 -Force -ErrorAction SilentlyContinue
      Start-Sleep -Seconds 4
      if (-not (Get-Process Deskscapes64 -ErrorAction SilentlyContinue)) { Start-AsUser $exe }
    }
    $done.Add('DeskScapes')
  }
}

# ---------------------------------------------------------------- CursorFX
if (Want 'CursorFX') {
  Say "`n== CursorFX" 'Green'
  $file = "C:\Users\Public\Documents\Stardock\CursorFX\Themes\$name.CursorFX"
  $k = 'HKCU:\Software\Stardock\CursorFX'
  $current = Join-Path $env:LOCALAPPDATA 'Stardock\CursorFX\CurrentTheme.CursorFX'
  $exe = Join-Path $SD 'CursorFX\CursorFX.exe'
  if (-not (Test-Path $exe)) { Say '    CursorFX not installed - skipped' 'Yellow' }
  elseif (-not (Test-Path $file)) { Say "    $file not found - run Setup-Theme.ps1 -Theme $($t.slug) first (it copies the cursor)" 'Yellow' }
  else {
    Show 'current cursor' (Get-ItemProperty $k -ErrorAction SilentlyContinue).CurrentTheme "%CommonDocumentsFolder\Stardock\CursorFX\Themes\$name.CursorFX"
    Save-Key 'HKCU\Software\Stardock\CursorFX' 'cursorfx.reg'
    if (-not $DryRun -and (Test-Path $current)) { Copy-Item $current (Join-Path $BackupDir 'CurrentTheme.CursorFX') -Force }
    Act "make $name the current cursor and restart CursorFX" {
      Stop-App 'CursorFX' | Out-Null
      Set-ItemProperty $k CurrentTheme "%CommonDocumentsFolder\Stardock\CursorFX\Themes\$name.CursorFX"
      New-Item -ItemType Directory -Force (Split-Path $current) | Out-Null
      Copy-Item $file $current -Force
      # start with Windows (the entry CursorFX's own settings window makes): a fresh install has none
      $run = 'Software\Microsoft\Windows\CurrentVersion\Run'
      if (-not (Get-ItemProperty "HKCU:\$run", "HKLM:\$run" -Name CursorFX -ErrorAction SilentlyContinue)) {
        Set-ItemProperty "HKCU:\$run" CursorFX "`"$exe`""
      }
      Start-AsUser $exe
    }
    $done.Add('CursorFX')
  }
}

# ---------------------------------------------------------------- Fences
if (Want 'Fences') {
  Say "`n== Fences" 'Green'
  $f = $t.fencesStyle
  $exe = Join-Path $SD 'Fences\Fences.exe'
  $ks = 'HKCU:\Software\Stardock\Fences\Settings'
  $ky = 'HKCU:\Software\Stardock\Fences\Styling'
  if (-not (Test-Path $exe)) { Say '    Fences not installed - skipped' 'Yellow' }
  elseif (-not $f) { Say "    the $name theme has no Fences colours (FENCES in its theme.jsonc) - skipped" 'Yellow' }
  else {
    # every fence gets the colours of the third of its screen it sits in: left = the main colours, middle / right =
    # FENCES middle / right. A record under Fences\Groups reads
    #   id|x|y|width|height|?|name` |\\.\DISPLAYn` |screenX|screenY|screenWidth|screenHeight|...
    $thirds = @(@{ background = $f.background; title = $f.title }, $f.middle, $f.right)
    $where = 'left', 'middle', 'right'
    $per = @()
    $g = Get-Item 'HKCU:\Software\Stardock\Fences\Groups' -ErrorAction SilentlyContinue
    if ($g) {
      foreach ($n in $g.GetValueNames()) {
        $v = "$($g.GetValue($n))"
        if ($v -notmatch '^(\d+)\|(-?\d+)\|(-?\d+)\|(\d+)\|(\d+)\|[^|]*\|(.*?)` \|[^|]*` \|(-?\d+)\|(-?\d+)\|(\d+)\|(\d+)\|') { continue }
        $id = $Matches[1]; $fname = $Matches[6].Trim()
        $cx = [double]$Matches[2] + [double]$Matches[4] / 2
        $sx = [double]$Matches[7]; $sw = [double]$Matches[9]
        if ($sw -le 0) { Add-Type -AssemblyName System.Windows.Forms; $sx = [double][System.Windows.Forms.SystemInformation]::VirtualScreen.X; $sw = [double][System.Windows.Forms.SystemInformation]::VirtualScreen.Width }
        $k = [math]::Min(2, [math]::Max(0, [math]::Floor(3 * ($cx - $sx) / $sw)))
        $c = $thirds[$k]
        if (-not $c) { $c = $thirds[0] }
        $per += [pscustomobject]@{ Name = $fname; Id = $id; Bg = $c.background; Title = $c.title }
        Show "fence '$fname' (#$id)" '' "$($where[$k]) third of its screen: colour $($k + 1)"
      }
    }
    if (-not $per) { Say '      no fences found on this PC - only the main colours are set' 'Yellow' }
    $s = Get-ItemProperty $ks -ErrorAction SilentlyContinue
    Show 'background' ('0x{0:X8}' -f $s.Color) ('0x{0:X8}' -f (Argb $f.background))
    Show 'title colour' ('0x{0:X8}' -f $s.TextColor) ('0x{0:X8}' -f (Argb $f.title))
    Save-Key 'HKCU\Software\Stardock\Fences\Settings' 'fences_settings.reg'
    Save-Key 'HKCU\Software\Stardock\Fences\Styling' 'fences_styling.reg'
    Act "set the $name Fences colours and restart Explorer so Fences reloads them" {
      Stop-App 'Fences' | Out-Null                       # its settings window, if open, would save the old colours
      Set-ItemProperty $ks Color (Argb $f.background) -Type DWord
      Set-ItemProperty $ks TextColor (Argb $f.title) -Type DWord
      Set-ItemProperty $ks Outline ([int]$f.outline) -Type DWord
      Set-ItemProperty $ks DarkenTitlebars ([int]$f.darken_titlebars) -Type DWord
      Set-ItemProperty $ks FencesBackgroundCornerRadiusPreMica ([int]$f.corner_radius) -Type DWord
      if (-not (Test-Path $ky)) { New-Item $ky -Force | Out-Null }
      foreach ($p in $per) {
        Set-ItemProperty $ky "$($p.Id)Color" (Argb $p.Bg) -Type DWord
        Set-ItemProperty $ky "$($p.Id)TextColor" (Argb $p.Title) -Type DWord
      }
      if ($env:THEME_SHELL_PENDING) {                        # the icons want their caches cleared: same restart
        $env:THEME_DEFER_SHELL = $null; $env:THEME_SHELL_PENDING = $null
        & (Join-Path $PSScriptRoot 'clear_icon_caches.ps1') | Out-Host
      } else {
        Stop-Shell                                           # forced: no chance to save the old colours on the way out
        Start-Sleep -Seconds 1
        Start-ShellIfMissing                                 # Windows starts the shell again by itself
      }
    }
    $done.Add('Fences')
  }
}

Say "`n$(if ($DryRun) { 'Would apply' } else { 'Applied' }): $($done -join ', ')" 'Cyan'
if (-not $DryRun) { Say "Settings saved first to $BackupDir" 'Cyan' }
