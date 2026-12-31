# Prints the 16 ANSI colours so the Reactor scheme can be checked.
$e = [char]27
"Reactor colour test"
$names = 'black','red','green','yellow','blue','purple','cyan','white'
for ($i = 0; $i -lt 8; $i++) { Write-Host -NoNewline ("$e[{0}m {1,-8}$e[0m" -f (30+$i), $names[$i]) }; ""
for ($i = 0; $i -lt 8; $i++) { Write-Host -NoNewline ("$e[{0}m {1,-8}$e[0m" -f (90+$i), $names[$i]) }; ""
for ($i = 0; $i -lt 8; $i++) { Write-Host -NoNewline ("$e[{0}m        $e[0m " -f (40+$i)) }; ""
Get-ChildItem 'D:\Projects\Theme Mania\Reactor' | Select-Object -First 6 | Format-Table Mode, LastWriteTime, Name
Write-Host "Warning sample" -ForegroundColor Yellow; Write-Error "Error sample" 2>&1 | Out-Host
