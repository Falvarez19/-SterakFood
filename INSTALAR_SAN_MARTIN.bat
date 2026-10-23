@echo off
setlocal
cd /d "%~dp0"
title San Martin POS - Instalacion unica
color 0A
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0herramientas\instalar_san_martin_todo.ps1"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
  echo INSTALACION INCOMPLETA. Lee el resultado anterior.
) else (
  echo Finalizo el asistente de instalacion.
)
echo.
pause
exit /b %RC%
