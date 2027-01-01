# Set the Windows accent to a theme's shades (ACCENT_SHADES in its theme.jsonc): bright shades for switches/links,
# dark ones for the Start/taskbar flyouts. Needs WindowBlinds' "Apply Windows accent colour based on the current
# theme" turned OFF, or WindowBlinds overwrites it.
#   .\set_accent.ps1 -Theme reactor
#   .\set_accent.ps1 -Restore -From <folder with accent_hkcu.reg and dwm_hkcu.reg>   (saved by Setup-Theme.ps1)
param([string]$Theme, [switch]$Restore, [string]$From)
$acc = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'
$dwm = 'HKCU:\Software\Microsoft\Windows\DWM'
if ($Restore) {
  reg import (Join-Path $From 'accent_hkcu.reg') 2>$null; reg import (Join-Path $From 'dwm_hkcu.reg') 2>$null
} else {
  . (Join-Path $PSScriptRoot 'ThemeInfo.ps1'); $t = Get-ThemeInfo $Theme
  $shades = @($t.accentShades)                                     # light 3..1, accent, dark 1..3
  $tail = @($t.accentPaletteTail)
  $p = New-Object byte[] 32
  for ($i = 0; $i -lt 7; $i++) { $p[$i*4] = $shades[$i][0]; $p[$i*4+1] = $shades[$i][1]; $p[$i*4+2] = $shades[$i][2]; $p[$i*4+3] = 0xFF }
  for ($i = 0; $i -lt 4; $i++) { $p[28 + $i] = $tail[$i] }
  function abgr($c) { [BitConverter]::ToInt32([byte[]]@($c[0], $c[1], $c[2], 0xFF), 0) }
  function argb($c, $a) { [BitConverter]::ToInt32([byte[]]@($c[2], $c[1], $c[0], $a), 0) }
  Set-ItemProperty $acc AccentPalette -Value $p -Type Binary
  Set-ItemProperty $acc AccentColorMenu -Value (abgr $shades[3]) -Type DWord
  Set-ItemProperty $acc StartColorMenu -Value (abgr $shades[4]) -Type DWord
  Set-ItemProperty $dwm AccentColor -Value (abgr $shades[3]) -Type DWord
  Set-ItemProperty $dwm ColorizationColor -Value (argb $shades[3] 0xC4) -Type DWord
  Set-ItemProperty $dwm ColorizationAfterglow -Value (argb $shades[3] 0xC4) -Type DWord
}
Add-Type -Namespace B -Name M -MemberDefinition '[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr h, uint m, UIntPtr w, string l, uint f, uint t, out UIntPtr r);'
$r = [UIntPtr]::Zero
[B.M]::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'ImmersiveColorSet', 2, 3000, [ref]$r) | Out-Null
& "$PSScriptRoot\show_accent.ps1"
