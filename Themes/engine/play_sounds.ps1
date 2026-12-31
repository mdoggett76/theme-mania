# Play every sound of a theme in turn, with its name shown, so you can audition the scheme.
#   .\play_sounds.ps1 -Theme reactor              all sounds
#   .\play_sounds.ps1 -Theme reactor Warning      only sounds whose name contains "Warning"
param([Parameter(Mandatory)][string]$Theme, [string]$Filter = '')
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
$dir = $t.soundsInstall
$files = Get-ChildItem $dir -Filter '*.wav' | Where-Object { $_.BaseName -like "*$Filter*" } | Sort-Object Name
$i = 0
foreach ($f in $files) {
  $i++
  Write-Host ('{0,2}/{1}  {2}' -f $i, $files.Count, ($f.BaseName -replace "^$($t.name) ", '')) -ForegroundColor Green
  (New-Object Media.SoundPlayer $f.FullName).PlaySync()
  Start-Sleep -Milliseconds 900
}
"Done. Replay one with:  .\engine\play_sounds.ps1 -Theme $Theme <part of its name>"
