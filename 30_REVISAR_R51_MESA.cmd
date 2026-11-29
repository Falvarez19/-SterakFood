@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
echo === STERAKFOOD 6F12F R5.1 - PREFLIGHT DE MESA (SIN COBRAR) ===
set "MESA=%~1"
if not defined MESA (
  set /p "MESA=Numero de mesa ABIERTA a comprobar [1-100]: "
)
if not defined MESA (
  echo No se ingreso mesa. Diagnostico cancelado sin cambios.
  pause
  exit /b 1
)
python "%~dp0auditar_cobros_r51.py" --mesa "%MESA%"
if errorlevel 1 (
  echo.
  echo Mesa no apta o auditoria fallida. No se cobro nada.
  pause
  exit /b 1
)
echo.
echo Mesa conciliada. No se cobro nada.
pause
endlocal
