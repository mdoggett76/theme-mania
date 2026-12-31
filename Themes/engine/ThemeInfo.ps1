# Shared by the engine's PowerShell scripts: facts about a theme, from build\<theme>\theme.json
# (written by  python engine\theme.py  with THEME set; Build-Theme.ps1 does this).
function Get-ThemeInfo([Parameter(Mandatory)][string]$Theme) {
  $lib = Split-Path $PSScriptRoot -Parent
  $f = Join-Path $lib "build\$($Theme.ToLower())\theme.json"
  if (-not (Test-Path $f)) { throw "No build for theme '$Theme' ($f missing). Run Build-Theme.ps1 -Theme $Theme first." }
  $t = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json
  $t | Add-Member lib $lib
  $t.build = Join-Path $lib "build\$($t.slug)"                         # wherever the library is installed now
  $src = if ($env:THEME_ICON_SRC) { $env:THEME_ICON_SRC } else { Join-Path $lib 'shared\icons' }   # this PC's shortcuts
  $t | Add-Member shortcuts (Join-Path $src 'shortcuts.json')
  return $t
}
