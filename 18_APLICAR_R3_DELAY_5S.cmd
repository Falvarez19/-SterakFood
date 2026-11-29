@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F.12E R3 - LATENCIA REDUCIDA ===
echo Cerrá completamente Desktop antes de continuar.
echo Proyecto esperado: %~dp0..
echo.
python "%~dp0parche_r3.py"
if errorlevel 1 (
 echo.
 echo NO SE APLICO R3. Lee el error anterior.
 pause
 exit /b 1
)
echo.
echo Ahora iniciá SterakFood Desktop y probá una mesa desde la web.
pause
