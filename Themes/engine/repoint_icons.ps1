# One-time move of applied icons from an old per-theme folder to the shared "Theme Icons" folder.
# Reactor was applied before the theme library existed, so its shortcuts, desktop.ini files and registry entries point
# at  C:\Users\Public\Documents\Reactor Icons.  This copies that folder to  ...\Theme Icons  and re-points every value
# the icon state files recorded (only values that still point at the old folder are changed). The "before" values
# used by -Restore are kept as they are. The old folder is left in place; delete it once everything looks right.
# Run from a normal terminal (HKCU), elevated (HKLM folder/drive icons):
#   .\repoint_icons.ps1 -DryRun          show what would change
#   .\repoint_icons.ps1
param([string]$From = 'C:\Users\Public\Documents\Reactor Icons', [string]$To = 'C:\Users\Public\Documents\Theme Icons',
      [switch]$DryRun)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $From)) { "Nothing to do: $From does not exist."; return }
$states = @(Get-ChildItem $From -Filter 'state_*.json')
if (-not $states) { "Nothing to do: no state files in $From."; return }
$sh = New-Object -ComObject WScript.Shell
$n = @{ registry = 0; shortcuts = 0; desktopini = 0; unchanged = 0 }
function Swap([string]$v) { if ($v -and $v.IndexOf($From, [StringComparison]::OrdinalIgnoreCase) -ge 0) { return ($v -ireplace [regex]::Escape($From), $To) } return $null }
function Change($kind, $what, [scriptblock]$do) {
  $script:n[$kind]++
  if ($DryRun) { "  [dry run] $kind  $what" } else { & $do }
}

if (-not $DryRun) {
  robocopy $From $To /E /NFL /NDL /NJH /NJS /NP | Out-Null
  "copied $From -> $To"
}
foreach ($f in $states) {
  $st = Get-Content $f.FullName -Raw | ConvertFrom-Json
  $items = if ($st -is [array]) { $st } else { @($st) }
  foreach ($s in $items) {
    foreach ($r in @($s.registry)) {
      if (-not $r) { continue }
      try { $cur = [string](Get-ItemProperty -Path $r.key -Name $r.name -ErrorAction Stop).($r.name) } catch { $cur = $null }
      $new = Swap $cur
      if ($null -eq $new) { $n.unchanged++; continue }
      Change 'registry' "$($r.key) [$($r.name)]" { Set-ItemProperty -Path $r.key -Name $r.name -Value $new }
    }
    foreach ($l in @($s.shortcuts)) {
      if (-not $l -or -not (Test-Path $l.path)) { continue }
      if ($l.kind -eq 'lnk') {
        $lnk = $sh.CreateShortcut($l.path); $new = Swap $lnk.IconLocation
        if ($null -eq $new) { $n.unchanged++; continue }
        Change 'shortcuts' $l.path { $lnk.IconLocation = $new; $lnk.Save() }
      } else {
        $txt = Get-Content $l.path -Raw; $new = Swap $txt
        if ($null -eq $new) { $n.unchanged++; continue }
        Change 'shortcuts' $l.path { Set-Content $l.path $new -Encoding ASCII -NoNewline }
      }
    }
    foreach ($d in @($s.desktopini)) {
      if (-not $d -or -not (Test-Path $d.path)) { continue }
      $txt = Get-Content $d.path -Raw -Encoding Unicode; $new = Swap $txt
      if ($null -eq $new) { $n.unchanged++; continue }
      Change 'desktopini' $d.path { attrib -s -h $d.path; Set-Content $d.path $new -Encoding Unicode -NoNewline; attrib +s +h $d.path }
    }
    if ($s.path -and $s.before -ne $null -and (Test-Path $s.path)) {          # state_taskbar_pins.json entries
      $lnk = $sh.CreateShortcut($s.path); $new = Swap $lnk.IconLocation
      if ($null -eq $new) { $n.unchanged++; continue }
      Change 'shortcuts' $s.path { $lnk.IconLocation = $new; $lnk.Save() }
    }
  }
  # the copied state file's own paths (desktop.ini backups) now live in the new folder
  if (-not $DryRun) {
    $copy = Join-Path $To $f.Name
    $j = Get-Content $copy -Raw
    $esc = [regex]::Escape(($From -replace '\\', '\\'))
    Set-Content $copy ($j -ireplace $esc, ($To -replace '\\', '\\')) -Encoding UTF8
  }
}
"registry values: $($n.registry), shortcuts: $($n.shortcuts), desktop.ini: $($n.desktopini) re-pointed; $($n.unchanged) already elsewhere"
if (-not $DryRun) { & (Join-Path $PSScriptRoot 'clear_icon_caches.ps1') }
