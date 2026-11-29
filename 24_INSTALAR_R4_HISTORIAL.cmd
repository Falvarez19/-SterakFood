@echo off
setlocal
echo === STERAKFOOD 6F12F R4 - HISTORIAL COMPARTIDO ===
python "%~dp0patch_historial_r4.py"
if errorlevel 1 (
 echo Fallo R4. NO PUBLICAR.
 pause
 exit /b 1
)
echo R4 preparado. Verifica el historial y publica despues de revisar.
pause
