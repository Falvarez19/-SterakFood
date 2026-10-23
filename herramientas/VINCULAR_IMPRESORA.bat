@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0vincular_impresora.ps1"
if errorlevel 1 (
 echo.
 echo No se completo la vinculacion.
 pause
)
