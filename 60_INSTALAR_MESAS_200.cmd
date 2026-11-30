@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.4 - HABILITAR 1 A 200 MESAS ===
python "%~dp0instalar_mesas200_r54.py"
if errorlevel 1 (
 echo [BLOQUEADO] R5.4 no instalada. Revisar y pasar el error. NO PUBLICAR.
 pause
 exit /b 1
)
echo [OK] Instalador R5.4 finalizado. NO PUBLICAR hasta revisar el registro.
pause
endlocal
