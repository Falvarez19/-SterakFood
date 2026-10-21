@echo off
setlocal
cd /d "%~dp0"
title San Martin POS - limpieza reversible
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0APARTAR_ARCHIVOS_OBSOLETOS.ps1"
if errorlevel 1 (
  echo ERROR: revisa el mensaje mostrado arriba.
)
echo.
echo El proceso termino. NO hagas git push sin revisar los cambios.
pause
