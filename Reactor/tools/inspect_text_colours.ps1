# Read-only: dump accent / Start11 / WindowBlinds settings relevant to text colours and the tray flyout.
$out = 'D:\Projects\Theme Mania\Reactor\build\inspect_text_colours.txt'
& {
  '== Accent / personalise'
  foreach ($k in 'HKCU:\Software\Microsoft\Windows\DWM','HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent','HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') {
    "[$k]"; $p = Get-ItemProperty $k -ErrorAction SilentlyContinue
    if ($p) { $p.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object {
      $v = $_.Value; if ($v -is [byte[]]) { $v = ($v | ForEach-Object { $_.ToString('X2') }) -join ' ' }
      elseif ($v -is [int]) { $v = '{0} (0x{1:X8})' -f $v, $v }
      "  $($_.Name) = $v" } }
  }
  '== Stardock keys'
  Get-ChildItem 'HKCU:\Software\Stardock' -ErrorAction SilentlyContinue | ForEach-Object { '  ' + $_.PSChildName }
  foreach ($root in 'HKCU:\Software\Stardock\Start11','HKCU:\Software\Stardock\Start8') {
    if (Test-Path $root) {
      "== $root (all values)"
      Get-ChildItem $root -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $_ } | Out-Null
      @(Get-Item $root) + @(Get-ChildItem $root -Recurse -ErrorAction SilentlyContinue) | ForEach-Object {
        $key = $_; $props = Get-ItemProperty $key.PSPath -ErrorAction SilentlyContinue
        if ($props) { $props.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object {
          $v = $_.Value; if ($v -is [byte[]]) { $v = "bytes[$($v.Length)]" } elseif ($v -is [int]) { $v = '{0} (0x{1:X8})' -f $v, $v }
          $s = "$v"; if ($s.Length -gt 160) { $s = $s.Substring(0,160) + '...' }
          "  $($key.Name -replace '^HKEY_CURRENT_USER\\Software\\Stardock\\','')\$($_.Name) = $s" } }
      }
    }
  }
  '== Start11 files'
  foreach ($d in "$env:APPDATA\Stardock\Start11","$env:LOCALAPPDATA\Stardock\Start11","$env:ProgramData\Stardock\Start11") {
    if (Test-Path $d) { "[$d]"; Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 60 | ForEach-Object { '  ' + $_.FullName.Substring($d.Length) + '  ' + $_.Length } }
  }
  '== WindowBlinds current skin'
  Get-ItemProperty 'HKCU:\Software\Stardock\WindowBlinds\WindowBlinds' -ErrorAction SilentlyContinue | Select-Object * -ExcludeProperty PS* | Format-List | Out-String -Width 200
  '== processes'
  Get-Process | Where-Object { $_.Name -match 'Start11|wb|WindowBlinds|SkinStudio|Fences' } | ForEach-Object { "  $($_.Name) $($_.Id) $($_.Path)" }
} *>&1 | Out-File $out -Encoding utf8 -Width 300
"written $out"
