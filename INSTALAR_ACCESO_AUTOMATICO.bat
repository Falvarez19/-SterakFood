@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title San Martin POS - instalador v149.2
color 0A
echo.
echo ===========================================
echo   SAN MARTIN POS - INSTALADOR V149.2
echo ===========================================
echo.
if not exist "%~dp0herramientas\instalar_acceso_ticketera_v1492.ps1" (
  echo ERROR: Falta la carpeta herramientas del ZIP.
  pause
  exit /b 1
)
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0herramientas\instalar_acceso_ticketera_v1492.ps1"
if errorlevel 1 (
  echo.
  echo La instalacion no se completo. Mira el error anterior.
  pause
  exit /b 1
)
echo.
echo Listo. Abri San Martin POS desde el escritorio.
pause
endlocal
