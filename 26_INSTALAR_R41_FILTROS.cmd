@echo off
setlocal
echo === STERAKFOOD 6F12F R4.1 - HISTORIAL FLOTANTE CON FILTROS ===
python "%~dp0instalar_historial_r41.py"
if errorlevel 1 (
 echo Instalacion detenida. NO PUBLICAR.
 pause
 exit /b 1
)
echo.
echo R4.1 preparado. Sin cambios de cobros ni de bases de datos.
pause
endlocal
