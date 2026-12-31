# Apply (or undo) a theme's icons.   Every call needs -Theme <name>, e.g. -Theme reactor
#   .\apply_icons.ps1 -Part user              # your shortcuts, desktop icons, user folders (no admin)
#   .\apply_icons.ps1 -Part admin             # folder/drive icons + shared shortcuts (run elevated)
#   .\apply_icons.ps1 -Part user  -Restore    # put everything back from the saved state
#   .\apply_icons.ps1 -Part admin -Restore    # (elevated)
#   .\apply_icons.ps1 -Part shellitems [-Restore]    # This PC / Network / Recycle Bin per-user Classes (no admin)
#   .\apply_icons.ps1 -Part navpane [-Restore]       # This PC / Home entries for user folders (no admin)
#   .\apply_icons.ps1 -Part knownfolders [-Restore]  # Downloads/Music/Videos at their default location (elevated)
# -RegistryOnly: (re)write only the registry values of a part, with their own state file. Needed because
#   the Claude app's PowerShell sees a private copy of HKCU, so HKCU parts must also be run from a real terminal.
# Every value is recorded before it is changed, in
#   C:\Users\Public\Documents\Theme Icons\state_<part>.json   (one folder shared by all themes: switching theme
#   only swaps the .ico files there, see Setup-Theme.ps1)
param([Parameter(Mandatory)][string]$Theme, [ValidateSet('user', 'admin', 'knownfolders', 'navpane', 'shellitems', 'extra', 'extra2', 'extra3', 'extra4')][string]$Part = 'user', [switch]$Restore, [switch]$RegistryOnly)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
$dest = $t.iconsInstall
$statePath = Join-Path $dest ("state_$Part" + $(if ($RegistryOnly) { "_registry" } else { "" }) + ".json")
$log = Join-Path $dest "log_$Part.txt"
New-Item -ItemType Directory -Force $dest | Out-Null
function Log($m) { $m | Tee-Object -FilePath $log -Append }
"=== $(Get-Date) part=$Part restore=$Restore" | Out-File $log -Append

Add-Type -Namespace RI -Name N -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int e, uint f, IntPtr a, IntPtr b);'
$sh = New-Object -ComObject WScript.Shell
$shortcuts = Get-Content $t.shortcuts -Raw -Encoding UTF8 | ConvertFrom-Json
$mine = if ($RegistryOnly -or $Part -in 'knownfolders', 'navpane', 'shellitems', 'extra', 'extra2', 'extra3', 'extra4') { @() } else { $shortcuts | Where-Object { $_.admin -eq ($Part -eq 'admin') } }

function Get-RegVal($key, $name) {
  try { $v = Get-ItemProperty -Path $key -Name $name -ErrorAction Stop; return [string]$v.$name } catch { return $null }
}
function Set-RegVal($key, $name, $val) {
  if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
  Set-ItemProperty -Path $key -Name $name -Value $val
}
function Set-ShortcutIcon($s, $icon) {
  if ($s.kind -eq 'lnk') {
    $l = $sh.CreateShortcut($s.path); $l.IconLocation = $icon; $l.Save()
  } else {
    $file, $idx = $icon -split ',(?=[^,]*$)'
    $lines = [Collections.Generic.List[string]](Get-Content $s.path)
    foreach ($kv in @(@('IconFile', $file), @('IconIndex', $idx))) {
      $i = $lines.FindIndex({ param($x) $x -like "$($kv[0])=*" })
      if ($kv[1] -eq '' -and $i -ge 0) { $lines.RemoveAt($i) }
      elseif ($i -ge 0) { $lines[$i] = "$($kv[0])=$($kv[1])" }
      elseif ($kv[1] -ne '') { $lines.Add("$($kv[0])=$($kv[1])") }
    }
    Set-Content $s.path $lines -Encoding ASCII
  }
}

# ---------------------------------------------------------------- RESTORE
if ($Restore) {
  $st = Get-Content $statePath -Raw | ConvertFrom-Json
  foreach ($r in $st.registry) {
    if ($null -eq $r.before) { Remove-ItemProperty -Path $r.key -Name $r.name -ErrorAction SilentlyContinue }
    else { Set-RegVal $r.key $r.name $r.before }
    Log "reg restored $($r.key) [$($r.name)]"
  }
  foreach ($s in $st.shortcuts) {
    if (Test-Path $s.path) { Set-ShortcutIcon $s $s.before; Log "shortcut restored $($s.path)" }
  }
  foreach ($d in $st.desktopini) {
    attrib -s -h $d.path; Copy-Item $d.backup $d.path -Force; attrib +s +h $d.path
    Log "desktop.ini restored $($d.path)"
  }
  [RI.N]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
  Log "restore done"; return
}

# ---------------------------------------------------------------- APPLY
if (Test-Path $statePath) { throw "Already applied ($statePath exists). Run with -Restore first." }
robocopy (Join-Path $t.build 'icons\out\system') (Join-Path $dest 'system') /E /NFL /NDL /NJH /NJS | Out-Null
# app icons: only on first install - afterwards use_icon_style.ps1 / Setup-Theme.ps1 put the live set in place
if (-not (Test-Path (Join-Path $dest 'apps'))) { robocopy (Join-Path $t.build 'icons\out\recolor') (Join-Path $dest 'apps') /E /NFL /NDL /NJH /NJS | Out-Null }
$sys = Join-Path $dest 'system'
$state = @{ registry = @(); shortcuts = @(); desktopini = @() }
function Reg($key, $name, $val) {
  $script:state.registry += [pscustomobject]@{ key = $key; name = $name; before = (Get-RegVal $key $name) }
  Set-RegVal $key $name $val; Log "reg $key [$name] = $val"
}

if ($Part -eq 'user') {
  $clsid = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID'
  Reg "$clsid\{20D04FE0-3AEA-1069-A2D8-08002B30309D}\DefaultIcon" '(default)' "$sys\this_pc.ico,0"
  Reg "$clsid\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}\DefaultIcon" '(default)' "$sys\network.ico,0"
  Reg "$clsid\{59031a47-3f72-44a7-89c5-5595fe6b30ee}\DefaultIcon" '(default)' "$sys\user.ico,0"
  Reg "$clsid\{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}\DefaultIcon" '(default)' "$sys\control_panel.ico,0"
  $bin = "$clsid\{645FF040-5081-101B-9F08-00AA002F954E}\DefaultIcon"
  Reg $bin '(default)' "$sys\bin_full.ico,0"
  Reg $bin 'empty' "$sys\bin_empty.ico,0"
  Reg $bin 'full' "$sys\bin_full.ico,0"

  # user folders: icon via desktop.ini (original copied first)
  $dl = (New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path
  $folders = @{ desktop = [Environment]::GetFolderPath('Desktop'); documents = [Environment]::GetFolderPath('MyDocuments')
    downloads = $dl; music = [Environment]::GetFolderPath('MyMusic'); pictures = [Environment]::GetFolderPath('MyPictures')
    videos = [Environment]::GetFolderPath('MyVideos') }
  $bk = Join-Path $dest 'desktop_ini_backup'; New-Item -ItemType Directory -Force $bk | Out-Null
  foreach ($f in $folders.GetEnumerator()) {
    if ($RegistryOnly) { break }
    $ini = Join-Path $f.Value 'desktop.ini'
    if (-not (Test-Path $ini)) { continue }
    $b = Join-Path $bk "$($f.Key).ini"; Copy-Item $ini $b -Force
    $state.desktopini += [pscustomobject]@{ path = $ini; backup = $b }
    $txt = [Collections.Generic.List[string]](Get-Content $ini)
    $txt = [Collections.Generic.List[string]]($txt | Where-Object { $_ -notlike 'IconResource=*' })
    $i = $txt.FindIndex({ param($x) $x -eq '[.ShellClassInfo]' })
    if ($i -lt 0) { $txt.Insert(0, '[.ShellClassInfo]'); $i = 0 }
    $txt.Insert($i + 1, "IconResource=$sys\folder_$($f.Key).ico,0")
    attrib -s -h $ini; Set-Content $ini $txt -Encoding Unicode; attrib +s +h $ini
    # (Explorer only reads desktop.ini on read-only folders; all user folders already are)
    Log "desktop.ini $ini -> folder_$($f.Key).ico"
  }
} elseif ($Part -eq 'extra4') {
  # Home, Gallery, and the known folders' own shell classes (their ParsingName ids)
  $cl = 'HKCU:\Software\Classes\CLSID'
  Reg "$cl\{f874310e-b6b7-47dc-bc84-b9e6b38f5903}\DefaultIcon" '(default)' "$sys\home.ico,0"
  Reg "$cl\{e88865ea-0e1c-4e20-9aa6-edcd0212c87c}\DefaultIcon" '(default)' "$sys\gallery.ico,0"
  Reg "$cl\{3ADD1653-EB32-4CB0-BBD7-DFA0ABB5ACCA}\DefaultIcon" '(default)' "$sys\folder_pictures.ico,0"
  Reg "$cl\{A0953C92-50DC-43BF-BE83-3742FED03C9C}\DefaultIcon" '(default)' "$sys\folder_videos.ico,0"
  Reg "$cl\{1CF1260C-4DD0-4EBB-811F-33C572699FDE}\DefaultIcon" '(default)' "$sys\folder_music.ico,0"
  Reg "$cl\{A8CDFF1C-4878-43be-B5FD-F8091C1C60D0}\DefaultIcon" '(default)' "$sys\folder_documents.ico,0"
} elseif ($Part -eq 'extra3') {
  # Windows 11 This PC delegate ids for Pictures / Videos
  Reg "HKCU:\Software\Classes\CLSID\{0ddd015d-b06c-45d5-8c4c-f59713854639}\DefaultIcon" '(default)' "$sys\folder_pictures.ico,0"
  Reg "HKCU:\Software\Classes\CLSID\{35286a68-3c57-41a1-bbb1-0eae73d76c95}\DefaultIcon" '(default)' "$sys\folder_videos.ico,0"
} elseif ($Part -eq 'extra2') {
  Reg "HKCU:\Software\Classes\CLSID\{33E28130-4E1E-4676-835A-98395C3BC3BB}\DefaultIcon" '(default)' "$sys\folder_pictures.ico,0"
  Reg "HKCU:\Software\Classes\CLSID\{18989B1D-99B5-455B-841C-AB7C74E4DDFC}\DefaultIcon" '(default)' "$sys\folder_videos.ico,0"
} elseif ($Part -eq 'extra') {
  # Downloads also exists as a shell class under its known-folder id (Quick Access pins use it)
  Reg "HKCU:\Software\Classes\CLSID\{374DE290-123F-4565-9164-39C4925E467B}\DefaultIcon" '(default)' "$sys\folder_downloads.ico,0"
} elseif ($Part -eq 'shellitems') {
  # Explorer on this build reads these from the per-user Classes view rather than Explorer\CLSID
  $cl = 'HKCU:\Software\Classes\CLSID'
  Reg "$cl\{20D04FE0-3AEA-1069-A2D8-08002B30309D}\DefaultIcon" '(default)' "$sys\this_pc.ico,0"
  Reg "$cl\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}\DefaultIcon" '(default)' "$sys\network.ico,0"
  Reg "$cl\{59031a47-3f72-44a7-89c5-5595fe6b30ee}\DefaultIcon" '(default)' "$sys\user.ico,0"
  $b = "$cl\{645FF040-5081-101B-9F08-00AA002F954E}\DefaultIcon"
  Reg $b '(default)' "$sys\bin_full.ico,0"; Reg $b 'empty' "$sys\bin_empty.ico,0"; Reg $b 'full' "$sys\bin_full.ico,0"
} elseif ($Part -eq 'navpane') {
  # This PC / Home / navigation-pane entries for the user folders (per user, no admin)
  $nav = @{ '{088e3905-0323-4b02-9826-5d99428e115f}' = 'downloads'; '{3dfdf296-dbec-4fb4-81d1-6a3438bcf4de}' = 'music'
    '{f86fa3ab-70d2-4fc7-9c99-fcbf05467f3a}' = 'videos'; '{24ad3ad4-a569-4530-98e1-ab02f9417aa8}' = 'pictures'
    '{d3162b92-9365-467a-956b-92703aca08af}' = 'documents'; '{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}' = 'desktop' }
  foreach ($g in $nav.GetEnumerator()) { Reg "HKCU:\Software\Classes\CLSID\$($g.Key)\DefaultIcon" '(default)' "$sys\folder_$($g.Value).ico,0" }
} elseif ($Part -eq 'knownfolders') {
  # folders still at their default location take their icon from the known-folder definition
  $fd = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\FolderDescriptions'
  $kf = @{ '{374DE290-123F-4565-9164-39C4925E467B}' = 'downloads'; '{4BD8D571-6D19-48D3-BE97-422220080E43}' = 'music'
    '{18989B1D-99B5-455B-841C-AB7C74E4DDFC}' = 'videos'; '{33E28130-4E1E-4676-835A-98395C3BC3BB}' = 'pictures'
    '{FDD39AD0-238F-46AF-ADB4-6C85480369C7}' = 'documents'; '{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}' = 'desktop' }
  foreach ($g in $kf.GetEnumerator()) { Reg "$fd\$($g.Key)" 'Icon' "$sys\folder_$($g.Value).ico,0" }
} else {
  $si = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Shell Icons'
  Reg $si '3' "$sys\folder.ico,0"
  Reg $si '4' "$sys\folder_open.ico,0"
  Reg $si '8' "$sys\drive.ico,0"
  foreach ($d in (Get-CimInstance Win32_LogicalDisk | Where-Object DriveType -eq 3)) {
    Reg "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\DriveIcons\$($d.DeviceID.TrimEnd(':'))\DefaultIcon" '(default)' "$sys\drive.ico,0"
  }
}

foreach ($s in $mine) {
  $ico = Join-Path $dest "apps\$($s.id).ico"
  if (-not (Test-Path $ico) -or -not (Test-Path $s.path)) { continue }
  try {
    Set-ShortcutIcon $s "$ico,0"
    $state.shortcuts += [pscustomobject]@{ path = $s.path; kind = $s.kind; before = $s.original_icon }
  } catch { Log "FAILED shortcut $($s.path): $_" }
}
Log "$($state.shortcuts.Count) shortcuts updated"
$state | ConvertTo-Json -Depth 4 | Set-Content $statePath -Encoding UTF8
[RI.N]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)   # SHCNE_ASSOCCHANGED: refresh icons
Log "done"
