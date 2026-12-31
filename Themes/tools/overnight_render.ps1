# Overnight: full Aqua render (new shark, manta, tangs, smooth clownfish turns), then the full Jungle render
# (snake, small life, hummingbird at the flower). Each step's output goes to build\overnight_<time>.log.
# The previous frames and videos are moved to backups\ first, so nothing is lost.
$ErrorActionPreference = "Continue"
$lib = "D:\Projects\Theme Mania\Themes"
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$log = "$lib\build\overnight_$ts.log"
$bak = "$lib\backups\before_overnight_$ts"
New-Item -ItemType Directory -Force $bak | Out-Null
Set-Location $lib

function Note($msg) { $line = "$(Get-Date -Format 'HH:mm:ss')  $msg"; Write-Host $line; Out-File -FilePath $log -Append -Encoding utf8 -InputObject $line }
function Step($title, $exe, $argList) {
    Note "START $title"
    & $exe @argList *>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Append -Encoding utf8
    Note "END $title (exit $LASTEXITCODE)"
}

# ---- back up the old results (frames are moved, videos and stills copied)
foreach ($t in "aqua", "jungle") {
    $f = "$lib\build\$t\blender\frames"
    if (Test-Path $f) { Move-Item $f "$bak\${t}_frames"; Note "moved old $t frames to $bak\${t}_frames" }
    Copy-Item "$lib\build\$t\backdrop" "$bak\${t}_backdrop" -Recurse
}

$env:THEME = "aqua"
# ---- Aqua: build at 2560x1440, render 1,800 frames, encode, stills; then the loop check
Step "Aqua render" "python" @("themes\aqua\backdrop.py", "render")
Step "Aqua loop check" "python" @("themes\aqua\backdrop.py", "check")

$env:THEME = "jungle"
# ---- Jungle: build at 2560x1440, render 1,200 frames, encode, stills; then the loop check
Step "Jungle render" "python" @("engine\blender\run.py", "jungle", "render")
Step "Jungle loop check" "python" @("engine\blender\run.py", "jungle", "check")

Note "ALL DONE"
