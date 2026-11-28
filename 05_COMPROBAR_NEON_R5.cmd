@echo off
setlocal
cd /d "%~dp0"
echo.
echo STERAKFOOD R5 - COMPROBACION DE NEON SIN MODIFICAR DATOS
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: no se encontro Python del proyecto.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r5_comprobar.py
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" echo NO PUBLIQUES RENDER: hay cosas pendientes.
echo.
pause
exit /b %ERR%
