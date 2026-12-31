# Record Steam's top-level files (name, size, hash) before Millennium, and copy any wsock32/version/winhttp DLL already there.
$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_before_millennium'
New-Item -ItemType Directory -Force $b | Out-Null
$s = 'D:\Steam'
Get-ChildItem $s -File | ForEach-Object { [pscustomobject]@{ Name = $_.Name; Length = $_.Length; SHA256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash } } |
  Export-Csv "$b\steam_root_files.csv" -NoTypeInformation
Get-ChildItem $s -Directory | Select-Object Name | Export-Csv "$b\steam_root_dirs.csv" -NoTypeInformation
foreach ($d in 'wsock32.dll','version.dll','winhttp.dll','user32.dll') { if (Test-Path "$s\$d") { Copy-Item "$s\$d" $b; "existing $d copied" } }
"root files: " + (Import-Csv "$b\steam_root_files.csv").Count + ", dirs: " + (Import-Csv "$b\steam_root_dirs.csv").Count
"millennium folder present: " + (Test-Path "$s\millennium")
