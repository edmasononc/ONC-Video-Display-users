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

set "VENV_PY=.venv\Scripts\python.exe"
set "VENV_PYW=.venv\Scripts\pythonw.exe"

if not exist "%VENV_PY%" goto :setup
fc /b requirements.txt .venv\requirements.installed >nul 2>&1 || goto :setup
goto :launch

:setup
echo.
echo   Setting up the BMSC Display (first run or after an update).
echo   This can take a few minutes. Please leave this window open...
echo.
if exist "%VENV_PY%" goto :install
set "BASE_PY="
where py >nul 2>&1 && set "BASE_PY=py -3"
if not defined BASE_PY (
    where python >nul 2>&1 && set "BASE_PY=python"
)
if not defined BASE_PY goto :nopython
%BASE_PY% -m venv .venv
if errorlevel 1 goto :failed

:install
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :failed
copy /y requirements.txt .venv\requirements.installed >nul

:launch
start "" "%VENV_PYW%" "%~dp0launch.py" --observatory "%OBS%"
exit /b 0

:nopython
echo   Python 3 is not installed on this computer.
echo   Install it from https://www.python.org/downloads/ then try again.
echo.
pause
exit /b 1

:failed
echo.
echo   Setup did not finish. Please take a photo of this window and
echo   email it to Ed Mason.
echo.
pause
exit /b 1
