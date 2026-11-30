@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo === STERAKFOOD 6F12F - BORRADO CONFIRMADO de mesas ficticias en Neon y ESTA PC ===
echo Ejecuta en el proyecto que contiene manage.py.
python "%~dp0vaciar_mesas_ficticias.py" principal
if errorlevel 1 (
  echo.
  echo [BLOQUEADO] No reintentar a ciegas ni reabrir las cajas. Pegar el registro en ChatGPT.
  pause
  exit /b 1
)
echo.
echo [OK] Finalizado. Guardar el registro y seguir el LEEME.
pause
endlocal
