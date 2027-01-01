<#
  Builder.ps1 - finds ThemeManiaBuilder.exe, the parts of the theme engine that are C# (app\ThemeMania.Builder).
  Dot-source it after setting $Lib (the library) and $slug (the theme). The caller has a function that runs Python.

  In order: the one THEME_BUILDER names (the Theme Mania app sets it to its own copy), the one made here from the
  source when the source is here (needs the .NET 10 SDK), the one of the installed Theme Mania app.
#>
$BuilderProject = Join-Path $Lib 'app\ThemeMania.Builder'
$BuilderInstalled = "$env:LOCALAPPDATA\ThemeManiaApp\current\ThemeManiaBuilder.exe"
function Test-Builder {                         # can Get-Builder give one? Compiles nothing
  if ($env:THEME_BUILDER) { return (Test-Path $env:THEME_BUILDER) }
  if ((Test-Path $BuilderProject) -and (Get-Command dotnet -ErrorAction SilentlyContinue)) { return $true }
  return (Test-Path $BuilderInstalled)
}
function Get-Builder {
  if ($env:THEME_BUILDER) { return $env:THEME_BUILDER }
  if ((Test-Path $BuilderProject) -and (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    if (-not $script:builderMade) {
      $made = @(& dotnet build $BuilderProject -c Release -v quiet -nologo)
      if ($LASTEXITCODE) { $made | Out-Host; throw 'The C# builder could not be compiled (it needs the .NET 10 SDK).' }
      $script:builderMade = $true
    }
    return (Join-Path $BuilderProject 'bin\Release\net10.0\ThemeManiaBuilder.exe')
  }
  if (Test-Path $BuilderInstalled) { return $BuilderInstalled }
  throw 'This needs ThemeManiaBuilder.exe, which comes with the Theme Mania app, or the .NET 10 SDK to make it. THEME_BUILDER can name it.'
}
function Test-PaletteOld {                      # is the theme's palette.json missing, or older than what it is made from?
  $palette = Join-Path $Lib "build\$slug\palette.json"
  if (-not (Test-Path $palette)) { return $true }
  $made = (Get-Item $palette).LastWriteTime
  $from = @("themes\$slug\theme.py", 'engine\theme.py', 'engine\palette.py') | ForEach-Object { Join-Path $Lib $_ } | Where-Object { Test-Path $_ }
  return [bool]($from | Where-Object { (Get-Item $_).LastWriteTime -gt $made })
}
