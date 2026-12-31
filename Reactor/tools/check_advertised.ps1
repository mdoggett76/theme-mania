# Read-only: for every themed .lnk, report whether it is an MSI "advertised" shortcut and still carries
# its installer link (Darwin data block, signature 0xA0000006), which is what actually launches the app.
$d = 'C:\Users\Public\Documents\Reactor Icons'
$roots = "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch\User Pinned", "$env:APPDATA\Microsoft\Windows\Start Menu",
  'C:\ProgramData\Microsoft\Windows\Start Menu', 'C:\Users\Public\Desktop', [Environment]::GetFolderPath('Desktop')
$sig = [byte[]](0x06, 0x00, 0x00, 0xA0)
foreach ($f in Get-ChildItem $roots -Recurse -Filter *.lnk -ErrorAction SilentlyContinue) {
  $b = [IO.File]::ReadAllBytes($f.FullName)
  $flags = [BitConverter]::ToUInt32($b, 0x14)
  $hasDarwinFlag = ($flags -band 0x1000) -ne 0
  $hasBlock = $false
  for ($i = 0; $i -lt $b.Length - 4; $i++) { if ($b[$i] -eq 6 -and $b[$i+1] -eq 0 -and $b[$i+2] -eq 0 -and $b[$i+3] -eq 0xA0) { $hasBlock = $true; break } }
  if ($hasDarwinFlag -or $hasBlock) { '{0,-5} flag={1} block={2}  {3}' -f ($(if ($hasDarwinFlag -and $hasBlock) { 'OK' } else { 'CHECK' })), $hasDarwinFlag, $hasBlock, $f.FullName }
}
