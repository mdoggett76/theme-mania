<#
  Lock screen picture: report how it is set, set it, or put the previous one back. Used by the LockScreen part of
  Setup-Theme.ps1 (the choice of picture and the wording are made by engine\win_install.py).

      .\set_lockscreen.ps1 -Report                          what is set now, as JSON (changes nothing)
      .\set_lockscreen.ps1 -Image <jpg> -BackupDir <dir>    save the current picture to <dir>, then set <jpg>
      .\set_lockscreen.ps1 -Restore -From <dir>             set the picture saved in <dir> again

  How it is set: Windows' own per-user call, Windows.System.UserProfile.LockScreen.SetImageFileAsync, which needs no
  administrator rights and works on every edition of Windows 10 and 11. (The other way, the PersonalizationCSP /
  "Force a specific default lock screen image" registry values, needs administrator rights, is only honoured on
  Enterprise and Education editions, and stops the owner changing the picture in Settings: not used.)
  Windows copies the picture into its own storage, so the file given here may be moved or deleted afterwards.

  -Image saves two files in <dir> first:  lockscreen_previous.jpg (the picture that was showing, when Windows lets it
  be read) and lockscreen_previous.json (where it came from, and whether Windows Spotlight was on).
  Nothing else is changed: the "Show the lock screen background picture on the sign-in screen" switch is only reported.
#>
param([switch]$Report, [string]$Image, [string]$BackupDir, [switch]$Restore, [string]$From)
$ErrorActionPreference = 'Stop'

function Get-Value($key, $name) {
  try { (Get-ItemProperty -Path $key -Name $name -ErrorAction Stop).$name } catch { $null }
}

$script:AsTask = $null
function Initialize-WinRT {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  [void][Windows.System.UserProfile.LockScreen, Windows.System.UserProfile, ContentType = WindowsRuntime]
  [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
  [void][Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
  $script:AsTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
}
function Wait-Result($operation, [type]$type) {      # a WinRT call that gives something back
  $m = $script:AsTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
  $task = $m.MakeGenericMethod($type).Invoke($null, @($operation))
  if (-not $task.Wait(30000)) { throw 'Windows did not answer within 30 seconds' }
  $task.Result
}
function Wait-Done($action) {                        # a WinRT call that gives nothing back
  $m = $script:AsTask | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
  $task = $m.Invoke($null, @($action))
  if (-not $task.Wait(30000)) { throw 'Windows did not answer within 30 seconds' }
}

function Get-LockScreenState {
  $s = [ordered]@{ available = $false; error = ''; original = ''; spotlight = $null; policyImage = ''; policyNoChange = $false
                   noLockScreen = $false; signinHidden = $null; signinPolicyOff = $false }
  try {
    Initialize-WinRT
    $s.available = $true
    $u = [Windows.System.UserProfile.LockScreen]::OriginalImageFile
    if ($u) { $s.original = $u.ToString() }
  } catch { $s.error = $_.Exception.Message }
  # Windows Spotlight on the lock screen ("Personalise your lock screen": Windows spotlight)
  $cdm = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'
  $rot = Get-Value $cdm 'RotatingLockScreenEnabled'
  if ($null -ne $rot) { $s.spotlight = ([int]$rot -ne 0) }
  # policies that fix the picture or switch the lock screen off (set by an organisation, or by hand as administrator)
  $pol = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization'
  $img = Get-Value $pol 'LockScreenImage'
  if (-not $img) { $img = Get-Value 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP' 'LockScreenImagePath' }
  if ($img) { $s.policyImage = [string]$img }
  $s.policyNoChange = ((Get-Value $pol 'NoChangingLockScreen') -eq 1)
  $s.noLockScreen = ((Get-Value $pol 'NoLockScreen') -eq 1)
  # the sign-in screen shows the lock screen picture unless the owner's switch, or a policy, turns that off
  $s.signinPolicyOff = ((Get-Value 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System' 'DisableLogonBackgroundImage') -eq 1)
  try {
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $hide = Get-Value "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\SystemProtectedUserData\$sid\AnyoneRead\LockScreen" 'HideLogonBackgroundImage'
    if ($null -ne $hide) { $s.signinHidden = ([int]$hide -ne 0) }
  } catch { }
  $s
}

function Save-CurrentPicture($file) {                # the picture showing now, as Windows hands it out. $true when saved
  try {
    $stream = [Windows.System.UserProfile.LockScreen]::GetImageStream()
    if (-not $stream) { return $false }
    # PowerShell sees the stream as a plain COM object, so the conversion is asked for by its exact signature
    $convert = [System.IO.WindowsRuntimeStreamExtensions].GetMethod('AsStream', [type[]]@([Windows.Storage.Streams.IRandomAccessStream]))
    $net = $convert.Invoke($null, @($stream))
    $out = [IO.File]::Create($file)
    try { $net.CopyTo($out) } finally { $out.Dispose(); $net.Dispose() }
    if ((Get-Item $file).Length -eq 0) { Remove-Item $file -Force; return $false }
    return $true
  } catch { if (Test-Path $file) { Remove-Item $file -Force -ErrorAction SilentlyContinue }; return $false }
}

function Set-Picture($path) {
  $path = (Resolve-Path -LiteralPath $path).Path
  $file = Wait-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
  Wait-Done ([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($file))
}

if ($Report) { Get-LockScreenState | ConvertTo-Json -Compress; return }

if ($Restore) {
  if (-not $From) { throw 'Give -From <the backup folder that holds lockscreen_previous.jpg>' }
  $old = Join-Path $From 'lockscreen_previous.jpg'
  $info = Join-Path $From 'lockscreen_previous.json'
  $was = if (Test-Path $info) { Get-Content $info -Raw | ConvertFrom-Json } else { $null }
  if (-not (Test-Path $old)) {
    Write-Host "No saved picture in $From (Windows did not hand the old one out). Choose one in Settings > Personalisation > Lock screen."
    if ($was -and $was.spotlight) { Write-Host 'Windows Spotlight was on before: choose "Windows spotlight" there to have it back.' }
    exit 1
  }
  Initialize-WinRT
  Set-Picture $old
  Write-Host "Lock screen picture put back from $old"
  if ($was -and $was.spotlight) { Write-Host 'Windows Spotlight was on before: to have it back, choose "Windows spotlight" in Settings > Personalisation > Lock screen > Personalise your lock screen.' }
  return
}

if (-not $Image) { throw 'Give -Report, -Image <picture> -BackupDir <folder>, or -Restore -From <folder>' }
if (-not (Test-Path -LiteralPath $Image)) { throw "Picture not found: $Image" }
$state = Get-LockScreenState
if (-not $state.available) { throw "Windows' lock screen call is not available here: $($state.error)" }
$saved = $false
if ($BackupDir) {
  New-Item -ItemType Directory -Force $BackupDir | Out-Null
  $saved = Save-CurrentPicture (Join-Path $BackupDir 'lockscreen_previous.jpg')
  [ordered]@{ original = $state.original; spotlight = $state.spotlight; pictureSaved = $saved; when = (Get-Date -Format s) } |
    ConvertTo-Json | Set-Content (Join-Path $BackupDir 'lockscreen_previous.json') -Encoding UTF8
}
Set-Picture $Image
$after = Get-LockScreenState
[ordered]@{ set = $true; previousSaved = $saved; spotlightBefore = $state.spotlight; spotlightAfter = $after.spotlight } | ConvertTo-Json -Compress
