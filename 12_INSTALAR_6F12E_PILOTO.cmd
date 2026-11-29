@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
echo --------------------------------------------------------
echo STERAKFOOD 6F12E - INSTALACION PILOTO (NO TOCA BASES)
echo --------------------------------------------------------
"%PYTHON_EXE%" "%~dp0sf12e_patch.py"
if errorlevel 1 (
  echo INSTALACION DETENIDA. NO HAGAS PUSH.
  pause
  exit /b 1
)
echo.
echo Ejecuta despues 13_COMPROBAR_6F12E.cmd
pause
