@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.2 - PAQUETE CORREGIDO (TEST HTTP 403) ===
python "%~dp0instalar_r52.py"
if errorlevel 1 (
 echo [BLOQUEADO] Instalacion fallida. NO PUBLICAR NI ACTIVAR COBROS.
 pause
 exit /b 1
)
echo.
echo R5.2 INSTALADO PARA PRUEBAS. COBROS CONTINUAN DESHABILITADOS.
echo Pega el registro completo en el chat antes de publicar.
pause
endlocal
