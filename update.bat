@echo off
REM Pull the latest from ESPN, rebuild the site, and open it.
cd /d "%~dp0"
python build.py --open
pause
