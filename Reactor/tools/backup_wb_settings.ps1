$b = 'D:\Projects\Theme Mania\Reactor\backups\2026-12-11_before_text_colours'
reg export 'HKCU\Software\Stardock\WindowBlinds' "$b\windowblinds_hkcu.reg" /y | Out-Null
reg export 'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent' "$b\accent_hkcu_wb_generated.reg" /y | Out-Null
reg export 'HKCU\Software\Microsoft\Windows\DWM' "$b\dwm_hkcu_wb_generated.reg" /y | Out-Null
Get-ChildItem $b -Filter *.reg | ForEach-Object { "$($_.Name) $($_.Length)" }
