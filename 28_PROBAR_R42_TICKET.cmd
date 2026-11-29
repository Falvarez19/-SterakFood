@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R4.2 - VERIFICACION LOCAL ===
python "%~dp0verificar_historial_r42.py"
if errorlevel 1 (
 echo PRUEBAS FALLARON. NO PUBLICAR.
 pause
 exit /b 1
)
echo.
echo R4.2 PRUEBAS OK.
pause
endlocal
