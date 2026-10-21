@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title San Martin POS - Inicio automatico
set "VENV=.venv_pos_esta_pc"
set "VENV_PY=%VENV%\Scripts\python.exe"
set "VENV_PYW=%VENV%\Scripts\pythonw.exe"

echo ========================================================
echo SAN MARTIN POS - INICIO PARA ESTA COMPUTADORA [v143]
echo ========================================================
echo Carpeta: %CD%
echo.
if not exist "manage.py" (
  echo ERROR: Coloca este BAT junto a manage.py.
  goto :error
)
if not exist "herramientas\san_martin_lanzador.pyw" (
  echo ERROR: Falta herramientas\san_martin_lanzador.pyw.
  echo Copia la carpeta herramientas incluida en el ZIP.
  goto :error
)
if not exist "requirements.txt" (
  echo ERROR: Falta requirements.txt en el proyecto.
  goto :error
)

rem .venv_local se deja intacto, aunque se haya copiado de otra PC.
rem Siempre se crea un entorno nuevo e independiente en esta computadora.
if exist "%VENV_PY%" (
  "%VENV_PY%" -c "import sys; assert sys.prefix != sys.base_prefix" >nul 2>&1
  if errorlevel 1 (
    echo Se encontro un entorno copiado que no funciona en esta PC.
    echo Lo aparto sin borrarlo para crear uno nuevo.
    ren "%VENV%" ".venv_pos_copia_anterior_%RANDOM%"
    if errorlevel 1 (
      echo ERROR: No pude apartar el entorno anterior. Cierra sus procesos.
      goto :error
    )
  )
)

if not exist "%VENV_PY%" (
  echo [1/3] Buscando Python instalado en esta PC...
  set "PY_SYSTEM="
  rem Preferir Python 3.12 por compatibilidad con dependencias ancladas.
  py -3.12 -c "import sys; assert sys.prefix == sys.base_prefix" >nul 2>&1
  if not errorlevel 1 set "PY_SYSTEM=py -3.12"
  if not defined PY_SYSTEM (
    python -c "import sys; assert sys.version_info.major == 3 and sys.version_info.minor in (10,11,12,13) and sys.prefix == sys.base_prefix" >nul 2>&1
    if not errorlevel 1 set "PY_SYSTEM=python"
  )
  if not defined PY_SYSTEM (
    py -3 -c "import sys; assert sys.version_info.major == 3 and sys.version_info.minor in (10,11,12,13) and sys.prefix == sys.base_prefix" >nul 2>&1
    if not errorlevel 1 set "PY_SYSTEM=py -3"
  )
  if not defined PY_SYSTEM (
    echo ERROR: No se encontro una instalacion valida de Python en esta PC.
    echo Instala Python 3.12 de python.org, marcando Add Python to PATH.
    echo Luego volve a ejecutar este mismo SAN_MARTIN_POS.bat.
    goto :error
  )
  echo Instalando entorno de esta PC con !PY_SYSTEM! ...
  !PY_SYSTEM! -m venv "%VENV%"
  if errorlevel 1 goto :error
)
if not exist "%VENV_PY%" goto :error

echo [2/3] Verificando dependencias de San Martin...
"%VENV_PY%" -c "import django, waitress, pystray, requests, PIL, escpos, tkinter" >nul 2>&1
if errorlevel 1 (
  echo Es la primera ejecucion. Se descargaran dependencias. Necesitas internet solo ahora.
  "%VENV_PY%" -m pip install --disable-pip-version-check -r "requirements.txt"
  if errorlevel 1 goto :error
  "%VENV_PY%" -m pip install --disable-pip-version-check "waitress==3.0.2" "pystray==0.19.5"
  if errorlevel 1 goto :error
)
"%VENV_PY%" -c "import django, waitress, pystray, requests, PIL, escpos, tkinter"
if errorlevel 1 goto :error

rem Aplicar solamente la migracion de replica QR en SQLite LOCAL.
rem Esta variable aisla el acceso: nunca conectar a PostgreSQL de Render.
set "SM_LOCAL_MODE=1"
set "SM_LOCAL_IP=192.168.200.139"
if not exist "datos_locales\sanmartin_local.sqlite3" (
  echo ERROR: Falta base LOCAL; no crear una caja nueva vacia.
  goto :error
)
echo Preparando estructura de pedidos QR en base LOCAL...
"%VENV_PY%" manage.py migrate --noinput
if errorlevel 1 goto :error
"%VENV_PY%" manage.py collectstatic --noinput
if errorlevel 1 goto :error
rem Nunca ejecuta loaddata, ni modifica productos, pedidos existentes o PostgreSQL.
echo [3/3] Abriendo la ventana de San Martin POS...
if exist "%VENV_PYW%" (
  start "" /D "%~dp0" "%CD%\%VENV_PYW%" "herramientas\san_martin_lanzador.pyw"
) else (
  start "San Martin POS" /D "%~dp0" "%CD%\%VENV_PY%" "herramientas\san_martin_lanzador.pyw"
)
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo No se completo la preparacion de este equipo.
echo No se modificaron datos_locales, db.sqlite3 ni Render.
echo Deja esta ventana abierta y envia una captura del error.
pause
exit /b 1
