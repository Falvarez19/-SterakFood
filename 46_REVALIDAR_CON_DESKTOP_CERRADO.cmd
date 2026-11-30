@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.3 - REVALIDAR AISLAMIENTO Y MESA 2 ===
echo SIN CAMBIOS EN MESAS. Solo respaldos y GET.
python "%~dp0recuperar_mesa2.py" 
if errorlevel 1 (
 echo.
 echo [BLOQUEADO] NO REINTENTAR NI REABRIR DESKTOP. Pegame el error completo.
 pause
 exit /b 1
)
echo.
echo [OK] CMD finalizado correctamente.
pause
endlocal
