# Restart Explorer with empty icon and thumbnail caches (Windows rebuilds them). Run from a normal terminal.
Stop-Process -Name explorer -Force; Start-Sleep 2
$e = "$env:LOCALAPPDATA\Microsoft\Windows\Explorer"
$n = 0
Get-ChildItem $e -Include 'iconcache*.db', 'thumbcache*.db' -Recurse | ForEach-Object { try { Remove-Item $_.FullName -Force -ErrorAction Stop; $n++ } catch { "locked: $($_.Exception.Message)" } }
Remove-Item "$env:LOCALAPPDATA\IconCache.db" -Force -ErrorAction SilentlyContinue
"removed $n cache files"
Start-Process explorer.exe
