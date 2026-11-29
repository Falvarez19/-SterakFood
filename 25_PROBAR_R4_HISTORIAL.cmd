@echo off
setlocal
echo === STERAKFOOD 6F12F R4 - PRUEBAS SIN COBROS ===
python "%~dp0verificar_historial_r4.py"
if errorlevel 1 (
 echo PRUEBAS FALLARON. NO PUBLICAR.
 pause
 exit /b 1
)
echo Tests completados.
pause
