<#
  Overnight-Render.ps1 - unattended full renders, written 14 Dec 2026.
  1. waits for the Glacial sea test clip (and any running Blender) to finish
  2. Nightmare: build, render all frames, encode, loop check, flash/pop scans
  3. Glacial: old frames moved to backups\, then the same, then its backdrop/startup video and the installer rebuilt
  A render that stops early is retried (up to 3 times); it resumes from the frames already done.
  Progress: build\overnight_log.txt
#>
$ErrorActionPreference = 'Continue'
Set-Location 'D:\Projects\Theme Mania\Themes'
$Log   = 'D:\Projects\Theme Mania\Themes\build\overnight_log.txt'
$Check = 'C:\Users\markd\AppData\Local\Temp\claude\s\532007736309\scratchpad\loopcheck'
$Clip  = 'C:\Users\markd\AppData\Local\Temp\claude\s\532007736309\scratchpad\seaclip\sea_compare.mp4'

function Write-RunLog([string]$m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $m" | Tee-Object -FilePath $Log -Append }

function Invoke-Logged([string]$what, [scriptblock]$cmd) {
    Write-RunLog "START $what"
    & $cmd 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'HIPEW|^\s*$|Fra:\d+ .*\| (Sample|Rendering|Updating|Synchroniz|Loading|Building|Copying|Computing|Initializ)' } |
        Out-File -FilePath $Log -Append -Encoding utf8
    Write-RunLog "END   $what (exit $LASTEXITCODE)"
}

function Invoke-FullRender([string]$slug) {
    $frames = "build\$slug\blender\frames"
    for ($try = 1; $try -le 3; $try++) {
        Invoke-Logged "$slug render, attempt $try" { python engine\blender\run.py $slug render }
        $n = @(Get-ChildItem $frames -Filter 'frame_*.png' -ErrorAction SilentlyContinue).Count
        Write-RunLog "$slug frames on disk: $n"
        if ($n -ge 1200) { break }
    }
    Invoke-Logged "$slug loop check" { python engine\blender\run.py $slug check }
    Invoke-Logged "$slug flash scan" { python "$Check\flashscan.py" $frames }
    Invoke-Logged "$slug pop scan"   { python "$Check\popscan.py" $frames }
}

Write-RunLog '==== overnight render started ===='

# keep Windows from idle-sleeping while this script runs (released when it exits; no settings are changed)
Add-Type -Namespace Overnight -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[void][Overnight.Power]::SetThreadExecutionState([uint32]'0x80000001')     # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

# 1. let the sea test clip finish first (at most 3 hours)
$t0 = Get-Date
while (-not (Test-Path $Clip) -and ((Get-Date) - $t0).TotalMinutes -lt 180) { Start-Sleep -Seconds 60 }
while ((Get-Process blender -ErrorAction SilentlyContinue) -and ((Get-Date) - $t0).TotalMinutes -lt 200) { Start-Sleep -Seconds 30 }
Write-RunLog "sea test clip present: $(Test-Path $Clip)"

# 2. Nightmare
Invoke-FullRender 'nightmare'

# 3. Glacial: keep the old frames, then a complete re-render
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
if (Test-Path 'build\glacial\blender\frames') {
    Move-Item 'build\glacial\blender\frames' "backups\glacial_frames_$ts"
    Write-RunLog "old Glacial frames moved to backups\glacial_frames_$ts"
}
Copy-Item 'build\glacial\backdrop\Glacial Backdrop.mp4' "backups\glacial_frames_$ts\" -ErrorAction SilentlyContinue
Invoke-FullRender 'glacial'

$n = @(Get-ChildItem 'build\glacial\blender\frames' -Filter 'frame_*.png' -ErrorAction SilentlyContinue).Count
if ($n -ge 1200) {
    New-Item -ItemType Directory -Force "backups\installer_$ts" | Out-Null
    Copy-Item 'build\installer\Output\ThemeMania-Setup.exe' "backups\installer_$ts\" -ErrorAction SilentlyContinue
    Invoke-Logged 'Glacial backdrop and startup video' { powershell.exe -NoProfile -ExecutionPolicy Bypass -File Build-Theme.ps1 -Theme glacial -Only backdrop,startupvideo }
    Invoke-Logged 'installer' { python -I installer\make_package.py }
} else {
    Write-RunLog "Glacial has only $n frames: installer NOT rebuilt"
}
Write-RunLog '==== overnight render finished ===='
