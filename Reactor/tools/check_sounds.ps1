# Read-only: show the active sound scheme and the files behind each themed event.
'scheme: ' + (Get-ItemProperty 'HKCU:\AppEvents\Schemes').'(default)' + ' (' + (Get-ItemProperty 'HKCU:\AppEvents\Schemes\Names\Reactor').'(default)' + ')'
$bad = 0; $ok = 0
Get-ChildItem 'HKCU:\AppEvents\Schemes\Apps' | ForEach-Object { Get-ChildItem $_.PSPath } | ForEach-Object {
  $c = Join-Path $_.PSPath '.Current'
  if (Test-Path $c) { $v = (Get-ItemProperty $c).'(default)'
    if ($v -like '*Reactor Sounds*') { if (Test-Path $v) { $ok++ } else { $bad++; "MISSING FILE: $v" } } }
}
"themed events with valid files: $ok, missing: $bad"
