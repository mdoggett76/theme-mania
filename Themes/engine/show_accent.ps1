foreach ($k in 'HKCU:\Software\Microsoft\Windows\DWM','HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent') {
  $p = Get-ItemProperty $k
  foreach ($n in 'AccentColor','ColorizationColor','ColorizationAfterglow','AccentColorMenu','StartColorMenu','ColorPrevalence') {
    if ($p.PSObject.Properties[$n]) { $v = [uint32]([int64]$p.$n -band 0xFFFFFFFF); '{0,-22} 0x{1:X8}' -f $n, $v } }
}
$p = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent').AccentPalette
'AccentPalette          ' + (($p | ForEach-Object { $_.ToString('X2') }) -join ' ')
