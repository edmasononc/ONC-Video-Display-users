@echo off
:: BMSC Display - double-click to stop the display (browser, web server and any download).
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" exit /b 0
start "" ".venv\Scripts\pythonw.exe" "%~dp0launch.py" --stop
