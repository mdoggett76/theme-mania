# Install (or remove) a theme's sound scheme. Run from a normal terminal (not the Claude app).
#   .\install_sounds.ps1 -Theme reactor            copy wavs, create the theme's scheme and make it current
#   .\install_sounds.ps1 -Theme reactor -Restore   switch back to the "Windows Default" scheme (the theme stays selectable)
param([Parameter(Mandatory)][string]$Theme, [switch]$Restore)
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
$scheme = $t.name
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
$src = Join-Path $t.build 'sounds'
$dest = $t.soundsInstall
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item "$src\*.wav" $dest -Force
$map = Get-Content "$src\scheme.json" -Raw | ConvertFrom-Json
New-Item "HKCU:\AppEvents\Schemes\Names\$scheme" -Force | Out-Null
Set-ItemProperty "HKCU:\AppEvents\Schemes\Names\$scheme" '(default)' $scheme
$n = 0
foreach ($app in Get-ChildItem $apps) {
  foreach ($ev in Get-ChildItem $app.PSPath) {
    $id = "$($app.PSChildName)\$($ev.PSChildName)"
    $cur = Join-Path $ev.PSPath '.Current'
    $val = if ($map.PSObject.Properties[$id]) { Join-Path $dest $map.$id }
           elseif (Test-Path $cur) { (Get-ItemProperty $cur).'(default)' } else { '' }   # keep untouched events as they are
    $rk = Join-Path $ev.PSPath $scheme
    New-Item $rk -Force | Out-Null; Set-ItemProperty $rk '(default)' $val
    if ($map.PSObject.Properties[$id]) {
      if (-not (Test-Path $cur)) { New-Item $cur -Force | Out-Null }
      Set-ItemProperty $cur '(default)' $val; $n++
    }
  }
}
Set-ItemProperty 'HKCU:\AppEvents\Schemes' '(default)' $scheme
"$scheme scheme active: $n events themed. Wavs in $dest"
$missing = $map.PSObject.Properties.Name | Where-Object { -not (Test-Path (Join-Path $apps ($_ -replace '\\', '\'))) }
if ($missing) { 'Events not present on this PC (skipped): ' + ($missing -join ', ') }
(New-Object Media.SoundPlayer (Join-Path $dest "$scheme Information.wav")).PlaySync()
