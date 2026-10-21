@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title San Martin POS - Panel unico LAN
set "SM_LOCAL_MODE=1"
set "SM_LOCAL_IP=192.168.200.139"
set "URL_LOCAL=http://192.168.200.139:8080"

echo =====================================================
echo SAN MARTIN POS - PANEL LOCAL POR ETHERNET
 echo IP principal: %SM_LOCAL_IP%
echo =====================================================
echo.
if not exist "manage.py" (
    echo ERROR: este archivo debe estar junto a manage.py
    goto :error
)
if not exist ".venv_local\Scripts\waitress-serve.exe" (
    echo ERROR: falta Waitress local. La instalacion no esta completa.
    goto :error
)
if not exist "datos_locales\catalogo_importado.txt" (
    echo ERROR: no se encontro catalogo_importado.txt.
    echo No repitas la importacion sin revisar la base local.
    goto :error
)
if not exist "datos_locales\sanmartin_local.sqlite3" (
    echo ERROR: falta la base local sanmartin_local.sqlite3.
    goto :error
)
powershell -NoProfile -Command "if (-not (Get-NetIPAddress -IPAddress '192.168.200.139' -ErrorAction SilentlyContinue)) { exit 1 }"
if errorlevel 1 (
    echo ERROR: esta PC ya no tiene la IP 192.168.200.139.
    echo Verifica ipconfig. Si el router cambio la IP, hay que ajustar este archivo.
    goto :error
)
echo.
echo Abrir EN ESTA PC o en otra PC del buffet:
echo   %URL_LOCAL%/dashboard/login/
echo   %URL_LOCAL%/salon/
echo.
echo No cambia Render, la web publica ni los QR existentes.
echo No hay sincronizacion de ventas/precios con Render aun.
echo IMPORTANTE: no editar mesas desde dos terminales a la vez.
echo NO usar para ventas reales hasta terminar la sincronizacion.
echo.
echo Si ya tenias otro POS local abierto en el puerto 8080,
echo cerra esa ventana primero con Ctrl+C.
echo.
echo Iniciando servidor LAN. DEJA ABIERTA ESTA VENTANA.
".venv_local\Scripts\waitress-serve.exe" --listen=192.168.200.139:8080 PedidosSM.wsgi:application
if errorlevel 1 echo ERROR: el servidor no pudo abrir la red. Puede estar ocupado el puerto 8080.
echo Servidor detenido.
pause
exit /b 0
:error
echo.
echo No se realizaron cambios en productos, precios ni ventas.
pause
exit /b 1
