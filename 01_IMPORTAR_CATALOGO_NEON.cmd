@echo off
setlocal
cd /d "%~dp0"
call "00_MOTOR_NEON.cmd"
set "RESULTADO=%ERRORLEVEL%"
echo.
if not "%RESULTADO%"=="0" echo No modifiques DATABASE_URL de Render.
pause
exit /b %RESULTADO%
