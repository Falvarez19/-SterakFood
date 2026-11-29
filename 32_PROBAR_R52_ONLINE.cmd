@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R5.2 - TESTS AISLADOS ===
python "%~dp0verificar_r52.py"
if errorlevel 1 (
 echo [BLOQUEADO] No habilitar cobros. Compartir el error.
 pause
 exit /b 1
)
echo Pruebas R5.2 OK. Funcionalidad aun bloqueada.
pause
endlocal
