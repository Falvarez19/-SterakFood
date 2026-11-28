@echo off
setlocal
cd /d "%~dp0"
echo.
echo STERAKFOOD R5 - PUBLICAR SOLO SOPORTE DE FOTOS R4
(echo NO incluye bases de datos ni credenciales.)
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: no se encontro Python del proyecto.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r5_publicar.py
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" echo PUBLICACION NO CONFIRMADA. Revisar el error.
echo.
pause
exit /b %ERR%
