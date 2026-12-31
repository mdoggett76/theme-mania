# Restart Explorer with empty icon and thumbnail caches (Windows rebuilds them). Run from a normal terminal.
# During a setup run (THEME_DEFER_SHELL) it only asks for it: Setup-Theme.ps1 restarts Explorer once, for everything.
if ($env:THEME_DEFER_SHELL) { $env:THEME_SHELL_PENDING = '1'; 'icon refresh: with the Explorer restart later in this run'; return }
. (Join-Path $PSScriptRoot 'Shell.ps1')
Stop-Shell; Start-Sleep 2
$e = "$env:LOCALAPPDATA\Microsoft\Windows\Explorer"
$n = 0
Get-ChildItem $e -Include 'iconcache*.db', 'thumbcache*.db' -Recurse | ForEach-Object { try { Remove-Item $_.FullName -Force -ErrorAction Stop; $n++ } catch { "locked: $($_.Exception.Message)" } }
Remove-Item "$env:LOCALAPPDATA\IconCache.db" -Force -ErrorAction SilentlyContinue
"removed $n cache files"
Start-ShellIfMissing
