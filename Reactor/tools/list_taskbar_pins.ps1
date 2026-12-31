# Read-only: list taskbar pin files and what they point at.
$sh = New-Object -ComObject WScript.Shell
$root = "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch\User Pinned"
Get-ChildItem $root -Recurse -Filter *.lnk | ForEach-Object {
  $l = $sh.CreateShortcut($_.FullName)
  '{0} | target={1} | icon={2}' -f $_.FullName.Substring($root.Length), $l.TargetPath, $l.IconLocation
}
'--- Taskband favourites blob mentions:'
$b = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Taskband' -ErrorAction SilentlyContinue).Favorites
if ($b) { $t = [Text.Encoding]::Unicode.GetString($b); [regex]::Matches($t, '[A-Za-z0-9 _\.\-\\:{}!]{6,}') | ForEach-Object Value | Where-Object { $_ -match 'lnk|exe|!|Explorer|Steam' } | Select-Object -Unique }
