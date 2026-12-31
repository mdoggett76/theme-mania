# Extract the current icon of every shortcut (as Windows shows it) at 256 px, with alpha, into <Out>\src\<id>.png,
# plus <Out>\shortcuts.json describing each shortcut and its ORIGINAL icon setting (used for restore), and
# <Out>\machine.txt naming this PC. Read-only: changes nothing on the system.
# Setup-Theme.ps1 runs it on any PC other than the one shared\icons was made on.
# A shortcut that already shows a theme's icon (re-applying, or switching themes) is read from its ORIGINAL icon, as
# saved in <IconsRoot>\state_*.json when the icons were first applied - otherwise the theme would recolour its own
# recoloured icons.
param([string]$Out = "$PSScriptRoot\..\shared\icons", [string]$IconsRoot = 'C:\Users\Public\Documents\Theme Icons')

Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class ShellImg {
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItemImageFactory { void GetImage(SIZE size, int flags, out IntPtr phbm); }
  [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; }
  [StructLayout(LayoutKind.Sequential)] struct BITMAP { public int bmType, bmWidth, bmHeight, bmWidthBytes; public ushort bmPlanes, bmBitsPixel; public IntPtr bmBits; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr pbc, [MarshalAs(UnmanagedType.LPStruct)] Guid riid, out IShellItemImageFactory f);
  [DllImport("gdi32.dll")] static extern int GetObject(IntPtr h, int c, ref BITMAP b);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  public static bool Save(string path, string png, int px) {
    IShellItemImageFactory f;
    SHCreateItemFromParsingName(path, IntPtr.Zero, typeof(IShellItemImageFactory).GUID, out f);
    IntPtr hbm;
    f.GetImage(new SIZE { cx = px, cy = px }, 0x4 /*ICONONLY*/ | 0x1 /*BIGGERSIZEOK*/, out hbm);
    try {
      BITMAP b = new BITMAP(); GetObject(hbm, Marshal.SizeOf(b), ref b);
      if (b.bmBits == IntPtr.Zero || b.bmBitsPixel != 32) return false;
      int w = b.bmWidth, h = Math.Abs(b.bmHeight), stride = b.bmWidthBytes;
      byte[] src = new byte[stride * h]; Marshal.Copy(b.bmBits, src, 0, src.Length);
      var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb);
      var d = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
      byte[] dst = new byte[d.Stride * h];
      for (int y = 0; y < h; y++) {
        int sy = h - 1 - y;                      // DIB section is bottom-up
        for (int x = 0; x < w; x++) {
          int s = sy * stride + x * 4, t = y * d.Stride + x * 4;
          byte a = src[s + 3];
          for (int c = 0; c < 3; c++)             // premultiplied -> straight alpha
            dst[t + c] = a == 0 ? (byte)0 : (byte)Math.Min(255, src[s + c] * 255 / a);
          dst[t + 3] = a;
        }
      }
      Marshal.Copy(dst, 0, d.Scan0, dst.Length); bmp.UnlockBits(d);
      bmp.Save(png, ImageFormat.Png); bmp.Dispose();
      return true;
    } finally { DeleteObject(hbm); }
  }
}
'@

$src = Join-Path $Out "src"; New-Item -ItemType Directory -Force $src | Out-Null
$sh = New-Object -ComObject WScript.Shell
$locs = [ordered]@{
  user_desktop   = [Environment]::GetFolderPath('Desktop')
  taskbar        = "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch\User Pinned"
  user_start     = "$env:APPDATA\Microsoft\Windows\Start Menu"
  public_desktop = "C:\Users\Public\Desktop"
  all_start      = "C:\ProgramData\Microsoft\Windows\Start Menu"
}
$admin = @('public_desktop', 'all_start')
$md5 = [Security.Cryptography.MD5]::Create()
$before = @{}                                   # shortcut path -> its icon setting before any theme was applied
Get-ChildItem $IconsRoot -Filter 'state_*.json' -ErrorAction SilentlyContinue | ForEach-Object {
  try { foreach ($e in @((Get-Content $_.FullName -Raw | ConvertFrom-Json).shortcuts)) { if ($e.path) { $before[$e.path.ToLower()] = $e.before } } } catch { }
}
$themedRoot = $IconsRoot.TrimEnd('\').ToLower() + '\'
$fromOriginal = 0; $stillThemed = @()
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("theme_icons_" + [guid]::NewGuid().ToString('N')); New-Item -ItemType Directory $tmp | Out-Null
$list = foreach ($l in $locs.GetEnumerator()) {
  Get-ChildItem $l.Value -Recurse -Include *.lnk, *.url -ErrorAction SilentlyContinue | ForEach-Object {
    $id = -join ($md5.ComputeHash([Text.Encoding]::UTF8.GetBytes($_.FullName.ToLower()))[0..5] | ForEach-Object { $_.ToString('x2') })
    $orig = $null; $target = $null
    if ($_.Extension -eq '.lnk') { $s = $sh.CreateShortcut($_.FullName); $orig = $s.IconLocation; $target = $s.TargetPath }
    else {
      $ini = Get-Content $_.FullName
      $orig = (($ini | Where-Object { $_ -like 'IconFile=*' }) -replace '^IconFile=', '') + ',' + (($ini | Where-Object { $_ -like 'IconIndex=*' }) -replace '^IconIndex=', '')
      $target = ($ini | Where-Object { $_ -like 'URL=*' }) -replace '^URL=', ''
    }
    $from = $_.FullName                         # normally: the icon as Windows shows it for the shortcut
    if ($orig -and $orig.ToLower().StartsWith($themedRoot)) {
      if ($before.ContainsKey($_.FullName.ToLower())) {
        # a temporary copy of the shortcut with its original icon setting back on it (the real one is untouched)
        $orig = $before[$_.FullName.ToLower()]
        $copy = Join-Path $tmp ("$id" + $_.Extension)
        Copy-Item -LiteralPath $_.FullName $copy -Force
        if ($_.Extension -eq '.lnk') { $c = $sh.CreateShortcut($copy); $c.IconLocation = $(if ($orig) { $orig } else { ',0' }); $c.Save() }
        else {
          $f, $i = ($orig -split ',', 2)
          $ini = @(Get-Content -LiteralPath $copy | Where-Object { $_ -notlike 'IconFile=*' -and $_ -notlike 'IconIndex=*' })
          if ($f) { $ini += "IconFile=$f"; $ini += "IconIndex=$(if ($i) { $i } else { 0 })" }
          Set-Content -LiteralPath $copy $ini
        }
        $from = $copy; $fromOriginal++
      } else { $stillThemed += $_.FullName }
    }
    $ok = $false
    try { $ok = [ShellImg]::Save($from, (Join-Path $src "$id.png"), 256) } catch { }
    [pscustomobject]@{ id = $id; loc = $l.Key; admin = ($admin -contains $l.Key); path = $_.FullName
      name = $_.BaseName; kind = $_.Extension.TrimStart('.'); target = $target; original_icon = $orig; extracted = $ok }
  }
}
Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
$list | ConvertTo-Json -Depth 3 | Set-Content (Join-Path $Out "shortcuts.json") -Encoding UTF8
Set-Content (Join-Path $Out "machine.txt") $env:COMPUTERNAME
"{0} shortcuts, {1} icons extracted, {2} failed" -f $list.Count, ($list | Where-Object extracted).Count, ($list | Where-Object { -not $_.extracted }).Count
$list | Where-Object { -not $_.extracted } | ForEach-Object { "  failed: $($_.loc) $($_.name)" }
if ($fromOriginal) { "  $fromOriginal already-themed shortcuts read from their original icons" }
$stillThemed | ForEach-Object { "  note: no original icon found, read as it is now (themed): $_" }
