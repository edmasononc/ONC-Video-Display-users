@echo off
:: Windows: puts start_china_creek, start_folger_pinnacle and stop_display shortcuts on
:: this user's desktop (and removes older ones from previous versions).
:: Run it once after copying or moving the BMSCDisplay folder.
cd /d "%~dp0"
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$here = (Get-Location).Path;" ^
  "foreach ($old in 'Start BMSC Display.lnk', 'Stop BMSC Display.lnk') { Remove-Item (Join-Path $desktop $old) -ErrorAction SilentlyContinue }" ^
  "foreach ($s in @(@('start_china_creek', 'Show the China Creek Observatory on the lobby display'), @('start_folger_pinnacle', 'Show the Folger Pinnacle Observatory on the lobby display'), @('stop_display', 'Stop the lobby video displays'))) {" ^
  "  $lnk = $ws.CreateShortcut((Join-Path $desktop ($s[0] + '.lnk')));" ^
  "  $lnk.TargetPath = (Join-Path $here ($s[0] + '_windows.bat'));" ^
  "  $lnk.WorkingDirectory = $here;" ^
  "  $lnk.Description = $s[1];" ^
  "  $lnk.Save();" ^
  "  Write-Host ('Created: ' + $s[0])" ^
  "}"
echo.
pause
