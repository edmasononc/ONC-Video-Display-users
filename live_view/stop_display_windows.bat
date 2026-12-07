@echo off
:: Windows: double-click to stop every display (browser windows, web servers and any download).
cd /d "%~dp0.."
if not exist ".venv\Scripts\pythonw.exe" exit /b 0
start "" ".venv\Scripts\pythonw.exe" "%~dp0launch.py" --stop
