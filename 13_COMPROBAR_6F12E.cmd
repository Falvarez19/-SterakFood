@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
echo ------------------------------
echo COMPROBAR DJANGO 6F12E
"%PYTHON_EXE%" -m compileall -q desktop6e\bidirectional_6f12e.py desktop6e\bidirectional_client_6f12e.py desktop6e\migrations\0004_sync_pilot_6f12e.py
if errorlevel 1 goto ERROR
"%PYTHON_EXE%" manage.py check --settings=SisPedidos.settings_desktop
if errorlevel 1 goto ERROR
"%PYTHON_EXE%" manage.py makemigrations desktop6e --check --dry-run --settings=SisPedidos.settings_desktop
if errorlevel 1 goto ERROR
where node >nul 2>nul
if not errorlevel 1 (
  node --check pedidos\static\script\script.js
  if errorlevel 1 goto ERROR
)
echo.
echo 6F12E_CHECK_OK
pause
exit /b 0
:ERROR
echo 6F12E_CHECK_ERROR: NO PUBLICAR
pause
exit /b 1
