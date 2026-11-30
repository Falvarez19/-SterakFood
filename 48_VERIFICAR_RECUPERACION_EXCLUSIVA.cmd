@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.3 - VERIFICAR SINCRONIZACION FINAL ===
echo Verifica checkpoint y las cinco mesas SIN hacer POST.
python "%~dp0recuperar_mesa2.py" --verificar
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
