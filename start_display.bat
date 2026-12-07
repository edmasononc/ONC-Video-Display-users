@echo off
:: ===================================================================
::  BMSC Display - starts the display for one observatory.
::  Staff use start_china_creek.bat or start_folger_pinnacle.bat, which
::  call this with the observatory's id (from web_display\observatories.json).
::  With no id it shows the default observatory (China Creek).
::  The first time (and after a software update) it installs what it
::  needs, which takes a few minutes. After that it opens straight away.
::  Your ONC API token goes in the .env file in this folder.
:: ===================================================================
setlocal
title BMSC Display
cd /d "%~dp0"

set "OBS=%~1"
if "%OBS%"=="" set "OBS=china_creek"

call "%~dp0setup_python.bat" || exit /b 1

start "" ".venv\Scripts\pythonw.exe" "%~dp0launch.py" --observatory "%OBS%"
exit /b 0
