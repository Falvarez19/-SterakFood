@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F - DIAGNOSTICO DE GUARDADO DE MESAS ===
echo Este CMD solo lee datos locales. No cambia versiones ni procesa pagos.
python "%~dp0diagnosticar_guardado_mesas.py"
if errorlevel 1 (
  echo.
  echo [DIAGNOSTICO INCOMPLETO] Pegame el resultado para revisarlo.
) else (
  echo.
  echo [OK] Diagnostico de lectura finalizado.
)
echo No publicar ni activar cobros a partir de este diagnostico.
pause
endlocal
