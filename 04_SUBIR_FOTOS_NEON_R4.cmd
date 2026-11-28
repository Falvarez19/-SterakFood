@echo off
setlocal
cd /d "%~dp0"
echo.
echo STERAKFOOD R4 - GUARDAR FOTOS DEL MENU EN NEON
(echo No cambia Render ni la SQLite Desktop.)
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: No se encontro .venv. Ejecuta primero la herramienta Neon R3.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r4_importar_fotos.py
set "RESULTADO=%ERRORLEVEL%"
if not "%RESULTADO%"=="0" echo ERROR: no configurar DATABASE_URL de Render todavia.
echo.
pause
exit /b %RESULTADO%
