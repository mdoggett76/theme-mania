# Writes the per-user (HKCU) icon settings into the real registry. Run from a normal terminal, not elevated.
$s = Join-Path $PSScriptRoot 'apply_icons.ps1'
foreach ($p in 'user', 'navpane', 'shellitems') { & $s -Part $p -RegistryOnly | Select-Object -Last 1 }
Stop-Process -Name explorer -Force; Start-Sleep 2
Remove-Item "$env:LOCALAPPDATA\IconCache.db" -Force -ErrorAction SilentlyContinue
Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Windows\Explorer" -Filter 'iconcache*.db' | ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
if (-not (Get-Process explorer -ErrorAction SilentlyContinue)) { Start-Process explorer.exe }
'REAL HKCU bin icon: ' + (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{645FF040-5081-101B-9F08-00AA002F954E}\DefaultIcon').'(default)'
$l = (New-Object -ComObject WScript.Shell).CreateShortcut((Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu" -Recurse -Filter *.lnk | Select-Object -First 1).FullName)
'REAL start-menu shortcut icon: ' + $l.IconLocation
