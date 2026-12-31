# Give every taskbar pin the theme's icon of the matching shortcut (matched by target program),
# then refresh Explorer. Run from a normal terminal. Previous icons are saved for undo in
#   C:\Users\Public\Documents\Theme Icons\state_taskbar_pins.json  (run with -Restore to undo)
param([Parameter(Mandatory)][string]$Theme, [switch]$Restore)
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
$d = $t.iconsInstall
$state = Join-Path $d 'state_taskbar_pins.json'
$pins = "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch\User Pinned"
$sh = New-Object -ComObject WScript.Shell
if ($Restore) {
  foreach ($s in (Get-Content $state -Raw | ConvertFrom-Json)) {
    if (Test-Path $s.path) { $l = $sh.CreateShortcut($s.path); $l.IconLocation = $s.before; $l.Save(); "restored $($s.path)" }
  }
} else {
  $known = Get-Content $t.shortcuts -Raw -Encoding UTF8 | ConvertFrom-Json
  $old = @(); if (Test-Path $state) { $old = @(Get-Content $state -Raw | ConvertFrom-Json) }
  $saved = @{}; foreach ($o in $old) { $saved[$o.path] = $o }
  foreach ($f in Get-ChildItem $pins -Recurse -Filter *.lnk) {
    $l = $sh.CreateShortcut($f.FullName)
    $t = $l.TargetPath
    $m = $known | Where-Object { $_.target -and $_.target -ieq $t } | Select-Object -First 1
    if (-not $m) { $m = $known | Where-Object { $_.name -ieq $f.BaseName } | Select-Object -First 1 }
    if (-not $m) { "no $($t.name) icon for: $($f.BaseName) ($t)"; continue }
    $ico = "$d\apps\$($m.id).ico,0"
    if ($l.IconLocation -eq $ico) { "already themed: $($f.BaseName)"; continue }
    if (-not $saved.ContainsKey($f.FullName)) { $saved[$f.FullName] = [pscustomobject]@{ path = $f.FullName; before = $l.IconLocation } }
    $l.IconLocation = $ico; $l.Save(); "themed: $($f.BaseName)"
  }
  @($saved.Values) | ConvertTo-Json | Set-Content $state
}
& (Join-Path $PSScriptRoot 'clear_icon_caches.ps1')
