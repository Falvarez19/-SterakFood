@echo off
setlocal
cd /d "%~dp0"
python "instalar_r3.py"
set "CODIGO=%errorlevel%"
echo.
if not "%CODIGO%"=="0" echo R3 NO INSTALADO: revisa el mensaje anterior.
if "%CODIGO%"=="0" echo R3 instalado con tests aprobados.
pause
exit /b %CODIGO%
