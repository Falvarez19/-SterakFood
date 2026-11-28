@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

echo ============================================================
echo  STERAKFOOD R6C - CORRECCION RUNTIMEERROR
echo  NO CAMBIA SQLITE LOCAL NI RENDER
echo ============================================================
echo.
echo 1. Neon ^> Connect ^> Database: SterakFood.
echo 2. Connection pooling: OFF.
echo 3. Copiar Connection string CON LA CLAVE NUEVA.
echo 4. No pegues ni muestres la cadena en esta ventana.
echo.
set "PYCMD=.venv\Scripts\python.exe"
if not exist "%PYCMD%" set "PYCMD=venv\Scripts\python.exe"
if not exist "%PYCMD%" (
 echo ERROR: no se encontro el Python del proyecto. Descomprimi junto a manage.py.
 pause
 exit /b 1
)
"%PYCMD%" -B sf_neon_r6_recuperar_vinculo.py
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" echo NO CAMBIES DATABASE_URL EN RENDER. Revisar diagnostico arriba. No reimportar catalogo.
echo.
pause
exit /b %ERR%
