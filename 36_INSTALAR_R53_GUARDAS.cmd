@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3A CORREGIDA - TESTS WEB HTTP 404 ===
python "%~dp0instalar_guardas_r53.py"
if errorlevel 1 (
 echo [BLOQUEADO] R5.3A NO APTO. No publicar ni activar.
 pause
 exit /b 1
)
echo [OK] R5.3A comando finalizado.
pause
endlocal
