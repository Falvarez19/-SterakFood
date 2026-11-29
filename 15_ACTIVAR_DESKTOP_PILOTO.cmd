@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"
echo.
echo ATENCION: piloto 6F12E NO admite COBROS ni cuentas en Desktop.
echo Solo pruebas de agregados, edicion y refresco de comandas.
echo Cerra por completo SterakFood Desktop antes de continuar.
set /p "CONF=Para activar, escribe PRUEBA: "
if /I not "%CONF%"=="PRUEBA" exit /b 1
"%PYTHON_EXE%" "%~dp0sf12e_desktop_toggle.py" on
if errorlevel 1 exit /b 1
pause
