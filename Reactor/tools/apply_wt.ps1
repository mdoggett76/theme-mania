# Copy the Reactor-themed settings into Windows Terminal (it reloads them live).  -Restore puts the backup back.
param([switch]$Restore)
$dst = "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json"
$src = if ($Restore) { 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_windows_terminal\Microsoft.WindowsTerminal_8wekyb3d8bbwe_settings.json' }
       else { 'D:\Projects\Theme Mania\Reactor\build\wt\settings.json' }
Copy-Item $src $dst -Force
"copied $src -> $dst"
Select-String -Path $dst -Pattern '"theme"|"colorScheme"'
