# Read-only backup of the Windows sound settings, plus a summary of which events have sounds now.
$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-10_before_cursor_icons\registry'
reg export 'HKCU\AppEvents' "$b\appevents_hkcu_before_sounds.reg" /y | Out-Null
'backup: ' + (Get-Item "$b\appevents_hkcu_before_sounds.reg").Length + ' bytes'
'current scheme: ' + (Get-ItemProperty 'HKCU:\AppEvents\Schemes').'(default)'
Get-ChildItem 'HKCU:\AppEvents\Schemes\Apps' | ForEach-Object {
  $app = $_.PSChildName
  Get-ChildItem $_.PSPath | ForEach-Object {
    $cur = Join-Path $_.PSPath '.Current'
    if (Test-Path $cur) { $v = (Get-ItemProperty $cur).'(default)'; if ($v) { "$app\$($_.PSChildName) = $v" } }
  }
}
