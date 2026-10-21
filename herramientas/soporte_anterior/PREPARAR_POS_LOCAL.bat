@echo off
setlocal
cd /d "%~dp0"
title San Martin POS - Instalador local corregido
echo ==========================================
echo SAN MARTIN POS - INSTALADOR CORREGIDO V138.1
echo ==========================================
echo Carpeta actual: %CD%
echo.
if not exist "manage.py" (
  echo ERROR: No encontre manage.py en esta carpeta.
  echo Copia este archivo JUNTO A manage.py y ejecutalo desde ahi.
  goto :error
)
if not exist "requirements.txt" (
  echo ERROR: Falta requirements.txt en esta carpeta.
  goto :error
)
set "SM_LOCAL_MODE=1"
set "SM_LOCAL_IP=127.0.0.1"
echo Usando el comando python de Windows:
python --version
if errorlevel 1 goto :error
python -c "import sys; assert sys.version_info >= (3, 10), 'Se requiere Python 3.10 o superior'"
if errorlevel 1 goto :error
set "VENV_PYTHON=%CD%\.venv_local\Scripts\python.exe"
if not exist "%VENV_PYTHON%" (
  echo [1/6] Creando entorno virtual local...
  python -m venv ".venv_local"
  if errorlevel 1 goto :error
)
if not exist "%VENV_PYTHON%" (
  echo ERROR: No se creo el Python del entorno virtual.
  goto :error
)
echo [2/6] Instalando dependencias...
"%VENV_PYTHON%" -m pip install -r "requirements.txt"
if errorlevel 1 goto :error
"%VENV_PYTHON%" -m pip install "waitress==3.0.2"
if errorlevel 1 goto :error
echo [3/6] Preparando clave privada local...
"%VENV_PYTHON%" "crear_clave_local.py"
if errorlevel 1 goto :error
echo [4/6] Guardando libreria para ventanas sin internet...
if not exist "pedidos\static\vendor" mkdir "pedidos\static\vendor"
if not exist "pedidos\static\vendor\sweetalert2.all.min.js" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri 'https://cdn.jsdelivr.net/npm/sweetalert2@11.26.25/dist/sweetalert2.all.min.js' -OutFile 'pedidos/static/vendor/sweetalert2.all.min.js' -UseBasicParsing; if ((Get-Item 'pedidos/static/vendor/sweetalert2.all.min.js').Length -lt 40000) {throw 'Descarga incompleta'}"
  if errorlevel 1 goto :error
)
echo [5/6] Preparando base de datos LOCAL y archivos estaticos...
"%VENV_PYTHON%" "manage.py" migrate --noinput
if errorlevel 1 goto :error
"%VENV_PYTHON%" "manage.py" collectstatic --noinput
if errorlevel 1 goto :error
echo [6/6] Verificando configuracion...
"%VENV_PYTHON%" "manage.py" check
if errorlevel 1 goto :error
echo.
echo PREPARACION COMPLETA.
echo IMPORTANTE: Todavia falta importar el catalogo real del buffet.
echo NO usar como caja principal hasta completar la sincronizacion.
pause
exit /b 0
:error
echo.
echo ERROR: La preparacion no finalizo.
echo Copia o fotografia el error completo que aparezca mas arriba.
echo NO usar el POS local durante un servicio.
pause
exit /b 1
