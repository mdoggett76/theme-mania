# Play every Reactor sound in turn, with its name shown, so you can audition the scheme.
#   .\play_sounds.ps1              all sounds
#   .\play_sounds.ps1 Warning      only sounds whose name contains "Warning"
param([string]$Filter = '')
$dir = 'C:\Users\Public\Documents\Reactor Sounds'
$files = Get-ChildItem $dir -Filter '*.wav' | Where-Object { $_.BaseName -like "*$Filter*" } | Sort-Object Name
$i = 0
foreach ($f in $files) {
  $i++
  Write-Host ('{0,2}/{1}  {2}' -f $i, $files.Count, ($f.BaseName -replace '^Reactor ', '')) -ForegroundColor Green
  (New-Object Media.SoundPlayer $f.FullName).PlaySync()
  Start-Sleep -Milliseconds 900
}
'Done. Replay one with:  .\tools\play_sounds.ps1 <part of its name>'
