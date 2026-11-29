@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
title SterakFood 6F.12E R2 - Refresco automatico

echo =======================================================
echo SterakFood 6F.12E R2 - REFRESCO DE MESAS EN DESKTOP
echo =======================================================
echo.
echo ATENCION: Cerra el servidor Desktop antes de seguir.
echo El parche NO modifica bases de datos ni cobros.
echo.
if not exist "manage.py" goto WRONG_DIR
if not exist "sf12e_live_r2_patch.py" goto WRONG_DIR

set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist ".venv\Scripts\python.exe" if exist ".venv_local\Scripts\python.exe" set "PYTHON_EXE=.venv_local\Scripts\python.exe"

echo [1/3] Actualizando los archivos del frontend...
"%PYTHON_EXE%" "sf12e_live_r2_patch.py" --root "."
if errorlevel 1 goto ERROR

echo.
echo [2/3] Publicando CSS y JavaScript locales (collectstatic)...
"%PYTHON_EXE%" manage.py collectstatic --noinput --settings=SisPedidos.settings_desktop
if errorlevel 1 goto ERROR

echo.
echo [3/3] Comprobando Django Desktop...
"%PYTHON_EXE%" manage.py check --settings=SisPedidos.settings_desktop
if errorlevel 1 goto ERROR

echo.
echo ========================================
echo 6F12E_R2_DESKTOP_LISTO
echo ========================================
echo Inicia Desktop y recarga UNA SOLA VEZ con Ctrl+F5.
echo Luego la grilla y la comanda deben refrescarse solas.
pause
exit /b 0

:WRONG_DIR
echo ERROR: pone los 2 archivos del ZIP junto a manage.py.
pause
exit /b 1
:ERROR
echo 6F12E_R2_ERROR - No publicar. Copia el error de arriba.
pause
exit /b 1
