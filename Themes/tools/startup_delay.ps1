# Let startup apps load straight away at sign-in instead of waiting for Windows to be idle (this user only).
#   .\startup_delay.ps1          set StartupDelayInMSec and WaitForIdleState to 0
#   .\startup_delay.ps1 -Undo    remove both values (the Windows default: neither existed on 23 Dec 2026)
# Run from a real terminal; takes effect at the next sign-in.
param([switch]$Undo)
$k = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize'
foreach ($n in 'StartupDelayInMSec', 'WaitForIdleState') {
  $old = (Get-ItemProperty $k -ErrorAction SilentlyContinue).$n
  "before: $n = $(if ($null -eq $old) { 'not set' } else { $old })"
  if ($Undo) { Remove-ItemProperty $k $n -ErrorAction SilentlyContinue }
  else {
    if (-not (Test-Path $k)) { New-Item $k -Force | Out-Null }
    Set-ItemProperty $k $n 0 -Type DWord
  }
}
reg.exe query 'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize'
'DELAY-FINISHED'
