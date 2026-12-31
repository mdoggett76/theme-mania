# Switch app shortcut icons between the two styles, then refresh Explorer. Run from a normal terminal.
#   .\use_icon_style.ps1 -Theme reactor recolour     (option 2)
#   .\use_icon_style.ps1 -Theme reactor tiles        (option 1)
param([Parameter(Mandatory)][string]$Theme, [ValidateSet('recolour', 'tiles')][string]$Style = 'recolour')
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
$d = $t.iconsInstall
$build = Join-Path $t.build 'icons\out'
robocopy "$build\apps" "$d\apps_option1_tiles" /E /NFL /NDL /NJH /NJS | Out-Null
robocopy "$build\recolor" "$d\apps_option2_recolour" /E /NFL /NDL /NJH /NJS | Out-Null
$src = if ($Style -eq 'recolour') { "$d\apps_option2_recolour" } else { "$d\apps_option1_tiles" }
robocopy $src "$d\apps" /E /IS /IT /NFL /NDL /NJH /NJS | Out-Null
$probe = (Get-ChildItem "$src\*.ico" | Select-Object -First 1).Name
$ok = (Get-FileHash "$d\apps\$probe").Hash -eq (Get-FileHash "$src\$probe").Hash
"apps now = $Style : $ok"
& (Join-Path $PSScriptRoot 'clear_icon_caches.ps1')
