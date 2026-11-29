@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === REVERTIR STERAKFOOD R3 ===
echo Cerrá completamente Desktop antes de continuar.
echo.
python "%~dp0parche_r3.py" --revert
if errorlevel 1 (
 echo.
 echo NO SE PUDO REVERTIR AUTOMATICAMENTE. Lee el error anterior.
 pause
 exit /b 1
)
pause
