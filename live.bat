@echo off
REM Live score watcher: keeps this window open while you watch. Close it (or Ctrl+C) to stop.
cd /d "%~dp0"
python live_server.py
pause
