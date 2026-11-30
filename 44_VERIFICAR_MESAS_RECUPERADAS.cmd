@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F - RECUPERACION SEGURA MESA 2 ===
python "%~dp0recuperar_mesa2.py" --verificar
if errorlevel 1 (
 echo.
 echo [BLOQUEADO] No operar ni reintentar a ciegas. Pasame el resultado.
 pause
 exit /b 1
)
echo.
echo [FIN] Pegame el registro completo.
pause
endlocal
