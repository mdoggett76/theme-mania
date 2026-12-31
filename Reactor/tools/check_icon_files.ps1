# Shows which icon style the live apps\ folder holds, as seen outside the Claude app.
$d = 'C:\Users\Public\Documents\Reactor Icons'
$live = (Get-FileHash "$d\apps\5d99ab0ab6d7.ico").Hash
'live = option 2 (recoloured): ' + ($live -eq (Get-FileHash "$d\apps_option2_recolour\5d99ab0ab6d7.ico").Hash)
'live = option 1 (tiles):      ' + ($live -eq (Get-FileHash "$d\apps_option1_tiles\5d99ab0ab6d7.ico").Hash)
'apps\ last written: ' + (Get-Item "$d\apps\5d99ab0ab6d7.ico").LastWriteTime
