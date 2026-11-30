@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.4 - REVALIDAR SIN CAMBIOS ADICIONALES ===
python "%~dp0instalar_mesas200_r54.py"
if errorlevel 1 (
 echo [BLOQUEADO] R5.4 requiere revision.
 pause
 exit /b 1
)
pause
endlocal
