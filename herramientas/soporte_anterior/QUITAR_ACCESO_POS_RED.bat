@echo off
setlocal
 echo REVOCAR ACCESO LAN DEL POS (NO BORRA DATOS)
net session >nul 2>&1
if errorlevel 1 (
    echo Ejecuta como administrador.
    pause
    exit /b 1
)
netsh advfirewall firewall delete rule name="San Martin POS LAN 8080"
echo.
echo Se intento quitar la regla de acceso al puerto 8080.
echo Los datos del POS quedan intactos.
pause
