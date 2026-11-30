@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.3 - RECUPERAR MESA 2 CON ESCRITURA CONTROLADA ===
echo SOLO si 46 fue OK y las otras cajas no editan. Requiere RECUPERAR.
python "%~dp0recuperar_mesa2.py" --aplicar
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
