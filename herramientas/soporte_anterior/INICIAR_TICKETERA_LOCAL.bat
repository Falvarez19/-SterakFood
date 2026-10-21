@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if errorlevel 1 goto :error
set "TICKETERA_BASE_URL=http://127.0.0.1:8080"
title San Martin - Ticketera local
echo ======================================
echo     TICKETERA LOCAL
 echo ======================================
echo.
if not exist "ticketera.py" (
  echo ERROR: Falta ticketera.py. Revisa la carpeta del proyecto.
  goto :error
)
if not exist ".venv_local\Scripts\python.exe" (
  echo ERROR: Primero ejecuta PREPARAR_POS_LOCAL.bat.
  goto :error
)
if not exist "datos_locales\catalogo_importado.txt" (
  echo AVISO: el catalogo aun no fue importado.
  echo Antes de imprimir, tenes que preparar los productos reales.
  goto :error
)
echo Buscando el componente local de la ticketera...
".venv_local\Scripts\python.exe" -c "import pystray" >nul 2>&1
if errorlevel 1 (
  echo Falta instalar pystray. Instalando por unica vez ^(necesita internet^)...
  ".venv_local\Scripts\python.exe" -m pip install "pystray==0.19.5"
  if errorlevel 1 goto :error
)
echo Iniciando ticketera. Asegurate de que INICIAR_POS_LOCAL.bat este abierto.
".venv_local\Scripts\python.exe" ticketera.py
echo Ticketera detenida.
goto :fin
:error
echo.
echo TICKETERA NO INICIADA. Lee el mensaje anterior.
:fin
echo.
pause
exit /b 0
