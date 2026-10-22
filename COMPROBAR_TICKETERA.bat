@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0herramientas\comprobar_ticketera.ps1"
echo.
echo Si ves un ERROR pasame el texto, sin compartir tokens.
pause
