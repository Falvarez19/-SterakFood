@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
echo === STERAKFOOD 6F12F R5.1 - AUDITORIA SEGURA ===
python "%~dp0auditar_cobros_r51.py"
if errorlevel 1 (
  echo.
  echo R5.1 NO APTO. No se hicieron cobros ni cambios de bases.
  echo No habilites STERAK_6F12F_COBROS_SERVIDOR.
  pause
  exit /b 1
)
echo.
echo R5.1 APTO PARA CONTINUAR DESARROLLO - COBROS SIGUEN BLOQUEADOS.
pause
endlocal
