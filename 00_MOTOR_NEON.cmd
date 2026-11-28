@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "SF_RESULT=1"
echo.
echo ============================================================
echo  STERAKFOOD - NEON R3: URL DESDE PORTAPAPELES (SIN PEGAR)
echo  SIN CAMBIOS EN RENDER NI EN LA SQLITE DEL RESTAURANTE
echo ============================================================
echo.
if not exist "manage.py" (
    echo ERROR: Extrae los archivos directamente donde esta manage.py
    goto FIN
)
if not exist "migrar_catalogo_neon.py" (
    echo ERROR: Falta migrar_catalogo_neon.py. Extrae el ZIP completo.
    goto FIN
)
if not exist "requirements.txt" (
    echo ERROR: No se encontro requirements.txt del proyecto.
    goto FIN
)

rem Esta herramienta siempre apunta a Neon mediante la URL solicitada.
rem Nunca utilizar settings_desktop ni la SQLite local.
set "DJANGO_SETTINGS_MODULE=SisPedidos.settings"
set "SF_VENV=%CD%\.venv\Scripts\python.exe"

if exist "%SF_VENV%" goto VENV_EXISTENTE
if exist "%CD%\venv\Scripts\python.exe" (
    set "SF_VENV=%CD%\venv\Scripts\python.exe"
    goto VENV_EXISTENTE
)

rem Windows a veces no tiene el comando py, pero SI tiene python.
set "SF_SYSTEM_PY="
set "SF_SYSTEM_ARGS="
where python >nul 2>&1
if not errorlevel 1 (
    python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] < (3,14) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "SF_SYSTEM_PY=python"
        goto CREAR_VENV
    )
)
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] < (3,14) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "SF_SYSTEM_PY=py"
        set "SF_SYSTEM_ARGS=-3"
        goto CREAR_VENV
    )
)
echo ERROR: No se detecto Python compatible en esta laptop.
echo Instala Python 3.12 o 3.13 desde https://www.python.org/downloads/windows/
echo Durante la instalacion marca: Add python.exe to PATH.
echo Cierra esta ventana y volve a ejecutar este CMD.
goto FIN

:CREAR_VENV
echo Se encontro Python: %SF_SYSTEM_PY% %SF_SYSTEM_ARGS%
echo Creando entorno aislado .venv del proyecto...
"%SF_SYSTEM_PY%" %SF_SYSTEM_ARGS% -m venv ".venv"
if errorlevel 1 (
    echo ERROR: No se pudo crear .venv. Revisar instalacion de Python.
    goto FIN
)
if not exist "%SF_VENV%" (
    echo ERROR: .venv no contiene python.exe
    goto FIN
)
goto PREPARAR

:VENV_EXISTENTE
echo Utilizando Python del proyecto: %SF_VENV%
"%SF_VENV%" -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] < (3,14) else 1)" >nul 2>&1
if errorlevel 1 (
    echo ERROR: El Python de este entorno no funciona o es incompatible.
    echo No se modifica el entorno para proteger el proyecto.
    goto FIN
)

:PREPARAR
rem Evitar descargar paquetes si todas las dependencias ya funcionan.
"%SF_VENV%" -c "import django, dj_database_url, psycopg2, requests, cryptography, PIL, mercadopago" >nul 2>&1
if errorlevel 1 (
    echo Faltan dependencias. Instalando requirements.txt en el entorno local...
    "%SF_VENV%" -m pip install -r "requirements.txt"
    if errorlevel 1 (
        echo ERROR: Fallo la instalacion de dependencias.
        echo Revisa que la laptop tenga Internet y que Python tenga pip.
        goto FIN
    )
)

rem Comprobar nuevamente antes de solicitar credenciales de Neon.
"%SF_VENV%" -c "import django, dj_database_url, psycopg2, requests, cryptography, PIL, mercadopago" >nul 2>&1
if errorlevel 1 (
    echo ERROR: El entorno no puede importar los modulos necesarios.
    goto FIN
)

echo.
echo Python listo. Iniciando herramienta segura de Neon...
"%SF_VENV%" -B "migrar_catalogo_neon.py" %*
set "SF_RESULT=%ERRORLEVEL%"
if "%SF_RESULT%"=="0" (
    echo.
    echo OK: La herramienta finalizo correctamente.
) else (
    echo.
    echo ERROR: El proceso termino con codigo %SF_RESULT%.
    echo No configures DATABASE_URL en Render hasta revisar el error.
)
:FIN
exit /b %SF_RESULT%
