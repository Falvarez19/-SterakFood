@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.3A - VALIDAR_R53_RENDER_GET ===
python "%~dp0validar_r53_render.py"
if errorlevel 1 (
 echo [BLOQUEADO] R5.3A NO APTO. No publicar ni activar.
 pause
 exit /b 1
)
echo [OK] R5.3A comando finalizado.
pause
endlocal
