# Restarting Explorer safely (dot-source this file).
#
# Fences and Start11 load into Explorer 11-13 seconds after it starts. If Explorer is stopped again before that, Windows
# stops restarting it normally and Fences stays away until the next clean start (tested 23 Dec 2026: two stops 4 s apart
# do it, stops 16 s apart don't). So: wait for the running Explorer to settle before stopping it, and check afterwards.

function Get-Shell { Get-Process explorer -ErrorAction SilentlyContinue | Sort-Object StartTime | Select-Object -First 1 }

function Wait-ShellSettled([int]$Seconds = 20) {
  for ($i = 0; $i -lt 60; $i++) {
    $p = Get-Shell
    if (-not $p) { return }                                   # nothing running: nothing to interrupt
    if (((Get-Date) - $p.StartTime).TotalSeconds -ge $Seconds) { return }
    Start-Sleep -Milliseconds 500
  }
}

function Stop-Shell { Wait-ShellSettled; Stop-Process -Name explorer -Force -ErrorAction SilentlyContinue }

function Start-ShellIfMissing([int]$Seconds = 6) {            # Windows normally starts it again by itself
  for ($i = 0; $i -lt ($Seconds * 2); $i++) { if (Get-Shell) { return }; Start-Sleep -Milliseconds 500 }
  Start-Process explorer.exe
}

function Test-FencesLoaded {                                  # $true / $false, or $null when Explorer can't be read
  $any = $false
  foreach ($p in Get-Process explorer -ErrorAction SilentlyContinue) {
    try { $m = @($p.Modules | ForEach-Object { $_.FileName }) } catch { continue }
    if ($m.Count) { $any = $true }
    if ($m -match '\\DesktopDock(64|ARM64)?\.dll$') { return $true }
  }
  if ($any) { return $false }
  return $null
}

function Confirm-Fences([int]$Seconds = 30) {
  # wait for Fences to load; if it doesn't, restart Explorer once more, cleanly. Returns the final Test-FencesLoaded.
  foreach ($try in 1, 2) {
    for ($i = 0; $i -lt $Seconds; $i++) {
      if (Test-FencesLoaded) { return $true }
      Start-Sleep -Seconds 1
    }
    $r = Test-FencesLoaded
    if ($null -eq $r -or $try -eq 2) { return $r }
    Write-Host '    Fences has not loaded yet - restarting Explorer once more' -ForegroundColor Yellow
    Stop-Shell
    Start-ShellIfMissing
  }
}
