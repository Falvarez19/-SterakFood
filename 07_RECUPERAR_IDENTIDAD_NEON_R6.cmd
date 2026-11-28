@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

echo ============================================================
echo  STERAKFOOD R6 - RECUPERAR IDENTIDAD EN NEON
echo  SIN MODIFICAR LA SQLITE LOCAL NI RENDER
echo ============================================================
echo.
echo ANTES DE INICIAR:
echo   1. Neon - Connect - Connection pooling OFF.
echo   2. Copia la nueva Connection string al portapapeles.
echo   3. NO pegues la URL ni la contrasena en esta ventana.
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: no se encontro Python del proyecto.
 echo Ejecuta el CMD desde la carpeta junto a manage.py.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r6_recuperar_vinculo.py
set "ERR=%ERRORLEVEL%"
echo.
if not "%ERR%"=="0" echo NO ACTIVES DATABASE_URL EN RENDER. Revisa el mensaje.
pause
exit /b %ERR%
