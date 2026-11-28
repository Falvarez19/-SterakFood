@echo off
setlocal
cd /d "%~dp0"
title SterakFood - Recuperador de PIN POS
where powershell.exe >nul 2>&1
if errorlevel 1 (
  echo No se encontro Windows PowerShell.
  echo Esta herramienta requiere Windows 10 u 11.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Ver_PIN_POS_SterakFood.ps1"
if errorlevel 1 (
  echo.
  echo No se pudo abrir la herramienta. Comproba que extraiste ambos archivos del ZIP.
  pause
)
endlocal
