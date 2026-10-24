@echo off
setlocal
cd /d "%~dp0"
title San Martin POS - Acceso Web y Ticketera
color 0A
echo.
echo ===============================================
echo  SAN MARTIN - UN ICONO: WEB + TICKETERA
echo ===============================================
echo.
echo No elimina archivos ni modifica el modo offline.
echo El acceso del escritorio anterior se respalda.
echo.
if not exist "%~dp0herramientas\instalar_web_ticketera.ps1" (
  echo ERROR: Falta la carpeta herramientas del ZIP.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0herramientas\instalar_web_ticketera.ps1"
if errorlevel 1 (
  echo.
  echo No se completo la configuracion.
  pause
  exit /b 1
)
echo.
echo INSTALACION COMPLETADA. Usa San Martin POS del escritorio.
pause
exit /b 0
