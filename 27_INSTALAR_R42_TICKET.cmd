@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F R4.2 - INSTALAR HISTORIAL CON TICKETS ===
python "%~dp0instalar_historial_r42.py"
if errorlevel 1 (
 echo ERROR R4.2. NO PUBLICAR. Pegame el registro completo.
 pause
 exit /b 1
)
echo.
echo R4.2 OK. Proba historial y ticket en Desktop. NO PUBLICAR aun.
pause
endlocal
