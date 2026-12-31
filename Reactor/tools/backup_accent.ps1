$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_before_text_colours'
reg export 'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent' "$b\accent_hkcu.reg" /y | Out-Null
reg export 'HKCU\Software\Microsoft\Windows\DWM' "$b\dwm_hkcu.reg" /y | Out-Null
reg export 'HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' "$b\personalize_hkcu.reg" /y | Out-Null
reg export 'HKCU\Software\Stardock\Start8' "$b\start11_hkcu.reg" /y | Out-Null
Get-ChildItem $b -Filter *.reg | ForEach-Object { "$($_.Name) $($_.Length)" }
