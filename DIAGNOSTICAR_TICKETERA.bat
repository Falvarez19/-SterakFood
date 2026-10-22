@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0herramientas\diagnosticar_ticketera.ps1"
echo.
echo Copia el error que aparezca arriba (no compartas tokens).
pause
