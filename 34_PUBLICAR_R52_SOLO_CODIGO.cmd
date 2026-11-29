@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.2 - PUBLICAR_R52_SOLO_CODIGO ===
python "%~dp0publicacion_r52.py" publicar
if errorlevel 1 (
 echo [BLOQUEADO] No continuar ni activar cobros.
 pause
 exit /b 1
)
echo.
echo [OK] Tarea finalizada.
pause
endlocal
