# Copy Windows Terminal's settings.json (every install flavour found) into the backups folder. Read-only otherwise.
$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_windows_terminal'
New-Item -ItemType Directory -Force $b | Out-Null
$cands = @(
  "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json",
  "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe\LocalState\settings.json",
  "$env:LOCALAPPDATA\Microsoft\Windows Terminal\settings.json")
foreach ($c in $cands) { if (Test-Path $c) { $n = ($c -split '\\')[-3] + '_settings.json'; Copy-Item $c (Join-Path $b $n) -Force; "found: $c -> $n ($((Get-Item $c).Length) bytes)" } }
Get-AppxPackage *WindowsTerminal* | ForEach-Object { "package: $($_.Name) $($_.Version)" }
