# Puts the portable tools this project expects back in D:\Tools (after a Windows reset or on a new PC).
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\restore_tools.ps1 -Tool Blender
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\restore_tools.ps1 -Tool Inno
# Each download comes from the publisher and is checked before it is used:
# Blender against blender.org's published SHA-256, Inno Setup by its digital signature.
param([Parameter(Mandatory)][ValidateSet('Blender', 'Inno')][string]$Tool)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Get-Download($url, $dest) {
  & "$env:SystemRoot\System32\curl.exe" -fL --retry 5 --silent --show-error -o $dest $url
  if ($LASTEXITCODE -ne 0) { throw "download failed ($LASTEXITCODE): $url" }
}

if ($Tool -eq 'Blender') {
  $name = 'blender-5.3.1-windows-x64'
  $root = 'D:\Tools\Blender'
  $exe = "$root\$name\blender.exe"
  if (Test-Path $exe) { "already there: $exe"; exit 0 }
  New-Item -ItemType Directory -Force "$root\_download" | Out-Null
  $zip = "$root\_download\$name.zip"
  $base = 'https://download.blender.org/release/Blender5.3'
  Get-Download "$base/blender-5.3.1.sha256" "$root\_download\blender-5.3.1.sha256"
  $line = Get-Content "$root\_download\blender-5.3.1.sha256" | Where-Object { $_ -match [regex]::Escape("$name.zip") } | Select-Object -First 1
  if (-not $line) { throw "no published SHA-256 for $name.zip" }
  $want = ($line -split '\s+')[0]
  if (-not (Test-Path $zip)) { Get-Download "$base/$name.zip" $zip }
  $got = (Get-FileHash $zip -Algorithm SHA256).Hash
  if ($got -ne $want) { throw "SHA-256 does not match: got $got, expected $want" }
  'SHA-256 matches blender.org'
  & "$env:SystemRoot\System32\tar.exe" -xf $zip -C $root
  if ($LASTEXITCODE -ne 0) { throw 'unzip failed' }
}
else {
  $dir = 'D:\Tools\InnoSetup\6.7.4'
  $exe = "$dir\ISCC.exe"
  if (Test-Path $exe) { "already there: $exe"; exit 0 }
  New-Item -ItemType Directory -Force 'D:\Tools\InnoSetup\_download' | Out-Null
  $setup = 'D:\Tools\InnoSetup\_download\innosetup-6.7.4.exe'
  if (-not (Test-Path $setup)) { Get-Download 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' $setup }
  $sig = Get-AuthenticodeSignature $setup
  "signature: $($sig.Status), $($sig.SignerCertificate.Subject)"
  if ($sig.Status -ne 'Valid') { throw 'Inno Setup installer is not validly signed' }
  Start-Process $setup -ArgumentList '/PORTABLE=1', '/CURRENTUSER', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/DIR=`"$dir`"" -Wait
}
if (-not (Test-Path $exe)) { throw "not found after installing: $exe" }
"RESTORED $exe"
