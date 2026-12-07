@echo off
:: ===================================================================
::  Makes sure this folder's Python environment (.venv) is set up and
::  has the packages in requirements.txt. Used by start_display.bat and
::  make_usb_folger_pinnacle.bat. The first time (and after a software
::  update) it installs what's needed, which takes a few minutes.
::  Exits with 1 if it couldn't.
:: ===================================================================
setlocal
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto :setup
fc /b requirements.txt .venv\requirements.installed >nul 2>&1 || goto :setup
exit /b 0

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
