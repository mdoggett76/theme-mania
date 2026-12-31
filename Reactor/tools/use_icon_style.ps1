# Switch app shortcut icons between the two styles, then refresh Explorer. Run from a normal terminal.
#   .\use_icon_style.ps1 recolour     (option 2)
#   .\use_icon_style.ps1 tiles        (option 1)
param([ValidateSet('recolour', 'tiles')][string]$Style = 'recolour')
$d = 'C:\Users\Public\Documents\Reactor Icons'
$build = Join-Path (Split-Path $PSScriptRoot -Parent) 'build\icons\out'
if (-not (Test-Path "$d\apps_option1_tiles\*.ico")) { robocopy "$build\apps" "$d\apps_option1_tiles" /E /NFL /NDL /NJH /NJS | Out-Null }
robocopy "$build\recolor" "$d\apps_option2_recolour" /E /NFL /NDL /NJH /NJS | Out-Null
$src = if ($Style -eq 'recolour') { "$d\apps_option2_recolour" } else { "$d\apps_option1_tiles" }
robocopy $src "$d\apps" /E /IS /IT /NFL /NDL /NJH /NJS | Out-Null
$ok = (Get-FileHash "$d\apps\5d99ab0ab6d7.ico").Hash -eq (Get-FileHash "$src\5d99ab0ab6d7.ico").Hash
"apps now = $Style : $ok"
& (Join-Path $PSScriptRoot 'clear_icon_caches.ps1')
