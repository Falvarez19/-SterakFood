@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.2 - REVISAR_R52_ANTES_PUBLICAR ===
python "%~dp0publicacion_r52.py" revisar
if errorlevel 1 (
 echo [BLOQUEADO] No continuar ni activar cobros.
 pause
 exit /b 1
)
echo.
echo [OK] Tarea finalizada.
pause
endlocal
