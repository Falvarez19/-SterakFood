@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title SterakFood 6F12E - Corregir IDs de modelos
set "PYTHON_EXE="
if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
if not defined PYTHON_EXE if exist ".venv_local\Scripts\python.exe" set "PYTHON_EXE=.venv_local\Scripts\python.exe"
if not defined PYTHON_EXE if exist "venv\Scripts\python.exe" set "PYTHON_EXE=venv\Scripts\python.exe"
if not defined PYTHON_EXE set "PYTHON_EXE=python"
echo =============================================
echo SterakFood 6F12E - Correccion ID BigAutoField
echo Solo desktop6e\models.py. Sin migrar bases.
echo =============================================
"%PYTHON_EXE%" sf12e_corregir_ids.py
if errorlevel 1 goto ERROR

echo.
echo Ahora comprobando si quedan migraciones pendientes por cambio de modelos...
"%PYTHON_EXE%" manage.py makemigrations desktop6e --check --dry-run --settings=SisPedidos.settings_desktop
if errorlevel 1 goto ERROR

echo.
echo 6F12E_IDS_COMPROBADOS_OK
echo Ejecuta 13_COMPROBAR_6F12E.cmd. Publica solo si termina 6F12E_CHECK_OK.
pause
exit /b 0
:ERROR
echo.
echo NO PUBLICAR. No ejecutar makemigrations ni migrate manualmente.
echo Enviame la salida de esta ventana (sin claves).
pause
exit /b 1
