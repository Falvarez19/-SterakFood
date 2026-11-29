@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.3A - PUBLICAR_R53_SOLO_CODIGO ===
python "%~dp0publicar_r53.py"
if errorlevel 1 (
 echo [BLOQUEADO] R5.3A NO APTO. No publicar ni activar.
 pause
 exit /b 1
)
echo [OK] R5.3A comando finalizado.
pause
endlocal
