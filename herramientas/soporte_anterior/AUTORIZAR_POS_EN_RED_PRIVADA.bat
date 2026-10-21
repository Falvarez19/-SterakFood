@echo off
setlocal EnableExtensions
title San Martin POS - Autorizar acceso LAN
 echo =====================================================
echo  PERMITIR POS 8080 SOLO EN RED PRIVADA DEL BUFFET
echo =====================================================
echo.
net session >nul 2>&1
if errorlevel 1 (
    echo ERROR: ejecuta este archivo con boton derecho
    echo y elegi "Ejecutar como administrador".
    goto :endfail
)
rem Solo eliminamos/recreamos nuestra propia regla para no duplicarla.
netsh advfirewall firewall delete rule name="San Martin POS LAN 8080" >nul 2>&1
netsh advfirewall firewall add rule name="San Martin POS LAN 8080" dir=in action=allow enable=yes profile=private protocol=TCP localport=8080 localip=192.168.200.139 remoteip=localsubnet
if errorlevel 1 (
    echo ERROR: no se pudo agregar la regla del firewall.
    goto :endfail
)
echo.
echo LISTO: puerto 8080 autorizado en la red privada local.
echo Solo a la IP 192.168.200.139 y origenes de la misma subred.
echo NO se abrieron puertos en el router ni en internet.
echo Verifica que Ethernet este en perfil de red PRIVADA.
pause
exit /b 0
:endfail
pause
exit /b 1
