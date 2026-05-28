@echo off
:: Step 1: Navigate to your specific project folder
cd /d "C:\Users\edwardmason\Documents\BMSCDisplay"

:: Define the log file location
set LOGFILE=web_display\00_diagnosticLog.txt

:: Append startup milestones to the log
echo -------------------------------------------------- >> %LOGFILE%
echo [%date% %time%] SYSTEM BOOT: start_display.bat launched by staff >> %LOGFILE%

:: Step 2: Start the Python web server
echo [%date% %time%] BAT: Starting local web server on port 8000... >> %LOGFILE%
start /B python -m RangeHTTPServer 8000

:: Step 3: Wait 2 seconds to make sure the server is fully awake
timeout /t 2 /nobreak > NUL

:: Step 4: Open Chrome pointing to our local server
echo [%date% %time%] BAT: Launching Chrome player... >> %LOGFILE%
start chrome "http://localhost:8000"

:: Step 5: Start the daily downloader silently in the background!
echo [%date% %time%] BAT: Triggering background Python update script... >> %LOGFILE%
start /B python update_video.py