@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

echo ============================================================
echo  STERAKFOOD R6D - PEGAR URL EN UNA VENTANA
 echo  SQLITE LOCAL Y RENDER NO SE MODIFICAN
 echo ============================================================
echo.
echo 1. En Neon ^> Connect selecciona la base SterakFood.
echo 2. Deja Connection pooling OFF.
echo 3. Copia Connection string.
echo 4. Se abrira una VENTANA donde la podes PEGAR con Ctrl+V.
echo    La URL no aparecera en la consola.
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: no se encontro Python del proyecto. Extrae en la carpeta de manage.py.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r6_recuperar_vinculo.py
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" echo NO CONFIGURES DATABASE_URL EN RENDER. No reimportes catalogo ni fotos.
echo.
pause
exit /b %ERR%
