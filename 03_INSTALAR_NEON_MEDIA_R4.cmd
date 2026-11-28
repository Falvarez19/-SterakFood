@echo off
setlocal
cd /d "%~dp0"
echo.
echo STERAKFOOD R4 - PREPARAR ALMACENAMIENTO DE FOTOS EN NEON
echo (sin tocar bases de datos ni Render)
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=python"
"%PYCMD%" -B sf_neon_r4_instalar.py
set "RESULTADO=%ERRORLEVEL%"
if not "%RESULTADO%"=="0" echo ERROR: no continuar con la importacion.
echo.
pause
exit /b %RESULTADO%
