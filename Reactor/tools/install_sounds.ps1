# Install (or remove) the Reactor sound scheme. Run from a normal terminal (not the Claude app).
#   .\install_sounds.ps1            copy wavs, create the "Reactor" scheme and make it current
#   .\install_sounds.ps1 -Restore   switch back to the "Windows Default" scheme (Reactor stays selectable)
# Full backup of the previous settings: backups\...\registry\appevents_hkcu_before_sounds.reg
param([switch]$Restore)
$apps = 'HKCU:\AppEvents\Schemes\Apps'
if ($Restore) {
  foreach ($app in Get-ChildItem $apps) {
    foreach ($ev in Get-ChildItem $app.PSPath) {
      $def = Join-Path $ev.PSPath '.Default'; $cur = Join-Path $ev.PSPath '.Current'
      if (Test-Path $def) {
        if (-not (Test-Path $cur)) { New-Item $cur -Force | Out-Null }
        Set-ItemProperty $cur '(default)' ((Get-ItemProperty $def).'(default)')
      }
    }
  }
  Set-ItemProperty 'HKCU:\AppEvents\Schemes' '(default)' '.Default'
  'Restored the Windows Default sound scheme.'; return
}
$src = Join-Path (Split-Path $PSScriptRoot -Parent) 'build\sounds'
$dest = 'C:\Users\Public\Documents\Reactor Sounds'
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item "$src\*.wav" $dest -Force
$map = Get-Content "$src\scheme.json" -Raw | ConvertFrom-Json
New-Item 'HKCU:\AppEvents\Schemes\Names\Reactor' -Force | Out-Null
Set-ItemProperty 'HKCU:\AppEvents\Schemes\Names\Reactor' '(default)' 'Reactor'
$n = 0
foreach ($app in Get-ChildItem $apps) {
  foreach ($ev in Get-ChildItem $app.PSPath) {
    $id = "$($app.PSChildName)\$($ev.PSChildName)"
    $cur = Join-Path $ev.PSPath '.Current'
    $val = if ($map.PSObject.Properties[$id]) { Join-Path $dest $map.$id }
           elseif (Test-Path $cur) { (Get-ItemProperty $cur).'(default)' } else { '' }   # keep untouched events as they are
    $rk = Join-Path $ev.PSPath 'Reactor'
    New-Item $rk -Force | Out-Null; Set-ItemProperty $rk '(default)' $val
    if ($map.PSObject.Properties[$id]) {
      if (-not (Test-Path $cur)) { New-Item $cur -Force | Out-Null }
      Set-ItemProperty $cur '(default)' $val; $n++
    }
  }
}
Set-ItemProperty 'HKCU:\AppEvents\Schemes' '(default)' 'Reactor'
"Reactor scheme active: $n events themed. Wavs in $dest"
$missing = $map.PSObject.Properties.Name | Where-Object { -not (Test-Path (Join-Path $apps ($_ -replace '\\', '\'))) }
if ($missing) { 'Events not present on this PC (skipped): ' + ($missing -join ', ') }
(New-Object Media.SoundPlayer (Join-Path $dest 'Reactor Information.wav')).PlaySync()
