# Re-pin every pinned Quick Access item (same order) so Explorer re-reads its icon,
# then restart Explorer with a fresh icon cache. Run from a normal terminal.
$sh = New-Object -ComObject Shell.Application
$qa = $sh.NameSpace('shell:::{679f85cb-0220-4080-b29b-5540cc05aab6}')
$pinned = @($qa.Items() | Where-Object { $_.ExtendedProperty('System.Home.IsPinned') -eq $true })
if (-not $pinned) { 'No pinned items found'; return }
$list = foreach ($i in $pinned) { [pscustomobject]@{ name = $i.Name; path = $i.Path } }
$list | ConvertTo-Json | Set-Content 'C:\Users\Public\Documents\Reactor Icons\quick_access_pins.json'
'Pinned (in order): ' + (($list | ForEach-Object name) -join ', ')
foreach ($i in $pinned) { $i.InvokeVerb('unpinfromhome') }
Start-Sleep 1
foreach ($p in $list) {
  $f = $sh.NameSpace($p.path)
  if ($f) { $f.Self.InvokeVerb('pintohome'); Start-Sleep -Milliseconds 300 } else { "could not re-pin: $($p.name) ($($p.path))" }
}
Stop-Process -Name explorer -Force; Start-Sleep 2
Remove-Item "$env:LOCALAPPDATA\IconCache.db" -Force -ErrorAction SilentlyContinue
Get-ChildItem "$env:LOCALAPPDATA\Microsoft\Windows\Explorer" -Filter 'iconcache*.db' | ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
if (-not (Get-Process explorer -ErrorAction SilentlyContinue)) { Start-Process explorer.exe }
Start-Sleep 6
'Now pinned: ' + ((@($sh.NameSpace('shell:::{679f85cb-0220-4080-b29b-5540cc05aab6}').Items() | Where-Object { $_.ExtendedProperty('System.Home.IsPinned') -eq $true }) | ForEach-Object Name) -join ', ')
