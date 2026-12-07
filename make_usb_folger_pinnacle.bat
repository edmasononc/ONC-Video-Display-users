@echo off
:: ===================================================================
::  Double-click to make a Folger Pinnacle video for a TV with no
::  computer attached. It ends up in the "usb" folder (which opens at
::  the end), ready to copy to a USB stick and play on a loop.
::  The clock, observatory name, logo and map are part of the picture.
:: ===================================================================
setlocal
title BMSC - Make USB video (Folger Pinnacle)
cd /d "%~dp0"

call "%~dp0setup_python.bat" || exit /b 1

echo.
echo   Making the Folger Pinnacle video for USB.
echo   It downloads the newest clips, then adds the clock, logo and map.
echo   This can take a while: please leave this window open until it
echo   says Done.
echo.
".venv\Scripts\python.exe" make_usb_video.py --observatory folger_pinnacle
echo.
pause
