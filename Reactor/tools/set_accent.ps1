# Reactor accent: bright greens for switches/links, dark Fences-green for the shades Windows uses on
# Start/taskbar flyouts (tray overflow etc). Needs WindowBlinds' "Apply Windows accent colour based on
# the current theme" turned OFF, or WindowBlinds overwrites it.     -Restore re-imports the backups.
param([switch]$Restore)
$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_before_text_colours'
$acc = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'
$dwm = 'HKCU:\Software\Microsoft\Windows\DWM'
if ($Restore) {
  reg import "$b\accent_hkcu_wb_generated.reg" 2>$null; reg import "$b\dwm_hkcu_wb_generated.reg" 2>$null
} else {
  $shades = @( @(0x29,0xAC,0x67), @(0x22,0x8F,0x56), @(0x1D,0x7B,0x4A), @(0x18,0x66,0x3D),   # light 3..accent
               @(12,54,33), @(8,40,24), @(4,22,13) )                                           # dark 1..3
  $p = New-Object byte[] 32
  for ($i = 0; $i -lt 7; $i++) { $p[$i*4] = $shades[$i][0]; $p[$i*4+1] = $shades[$i][1]; $p[$i*4+2] = $shades[$i][2]; $p[$i*4+3] = 0xFF }
  $p[28] = 0x88; $p[29] = 0x17; $p[30] = 0x98; $p[31] = 0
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
