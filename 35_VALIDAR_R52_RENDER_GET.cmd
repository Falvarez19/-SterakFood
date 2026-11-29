@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.2 - VALIDAR_R52_RENDER_GET ===
python "%~dp0validar_r52_render.py" 
if errorlevel 1 (
 echo [BLOQUEADO] No continuar ni activar cobros.
 pause
 exit /b 1
)
echo.
echo [OK] Tarea finalizada.
pause
endlocal
