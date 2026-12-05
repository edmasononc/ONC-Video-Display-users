@echo off
:: Puts "Start BMSC Display" and "Stop BMSC Display" shortcuts on this user's desktop.
:: Run it once after copying or moving the BMSCDisplay folder.
cd /d "%~dp0"
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$here = (Get-Location).Path;" ^
  "foreach ($s in @(@('Start BMSC Display', 'start_display.bat', 'Start the lobby video display'), @('Stop BMSC Display', 'stop_display.bat', 'Stop the lobby video display'))) {" ^
  "  $lnk = $ws.CreateShortcut((Join-Path $desktop ($s[0] + '.lnk')));" ^
  "  $lnk.TargetPath = (Join-Path $here $s[1]);" ^
  "  $lnk.WorkingDirectory = $here;" ^
  "  $lnk.Description = $s[2];" ^
  "  $lnk.Save();" ^
  "  Write-Host ('Created: ' + $s[0])" ^
  "}"
echo.
pause
