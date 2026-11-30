@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo === STERAKFOOD R5.3B - DIAGNOSTICO HTTP 500 SOLO GET ===
echo No activa cobros, no modifica mesas, no registra ventas.
python "%~dp0diagnosticar_get_http500_r53b.py"
if errorlevel 1 (
  echo.
  echo [BLOQUEADO] NO EJECUTAR CMD 55 NI REALIZAR COBROS. Copiar el diagnostico.
  pause
  exit /b 1
)
echo.
echo [OK] Consultas GET satisfactorias. Pasar el resultado ANTES de CMD 55.
pause
endlocal
