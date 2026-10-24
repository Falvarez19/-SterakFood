@echo off
cd /d "%~dp0"
set "TICKETERA_BASE_URL=https://buffetclubsm.com.ar"
start "" pythonw ticketera.py
exit
