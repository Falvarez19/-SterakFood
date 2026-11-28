@echo off
setlocal
cd /d "%~dp0"
call "00_MOTOR_NEON.cmd" --admin
set "RESULTADO=%ERRORLEVEL%"
echo.
pause
exit /b %RESULTADO%
