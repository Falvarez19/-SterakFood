@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo STERAKFOOD 6F.12D - PUBLICAR SOLO ARCHIVOS DE ESTA ACTUALIZACION
if not exist .git (echo ERROR: No se encontro Git. & pause & exit /b 1)
if not exist desktop6e\web_shared_salon_6f12d.py (echo Instalalo primero. & pause & exit /b 1)
for /f "delims=" %%B in ('git branch --show-current') do set "RAMA=%%B"
if /i not "%RAMA%"=="main" (echo ERROR: Ramas distintas de main requieren publicacion manual. & pause & exit /b 1)
echo.
echo Archivos previamente preparados para commit:
git diff --cached --name-only
for /f "delims=" %%L in ('git diff --cached --name-only') do (
    echo ERROR: Ya hay archivos staged. Despreparalos y volve a ejecutar.
    pause
    exit /b 1
)
echo.
echo Esta publicacion puede desplegar Render automaticamente.
echo La funcion de mesas compartidas sigue APAGADA por defecto.
set /p "CONFIRMACION=Para publicar, escribe PUBLICAR: "
if not "%CONFIRMACION%"=="PUBLICAR" (echo Cancelado. & pause & exit /b 1)
git add -- desktop6e/models.py desktop6e/migrations/0003_web_shared_salon_6f12d.py desktop6e/web_shared_salon_6f12d.py pedidos/views.py pedidos/urls.py pedidos/templates/pedidos/salon.html pedidos/templates/pedidos/base.html pedidos/static/script/script.js pedidos/static/script/mesas_remotas_6f12.js SisPedidos/settings.py
if errorlevel 1 (echo Error en git add. & pause & exit /b 1)
git diff --cached --check
if errorlevel 1 (echo Error en git diff. & pause & exit /b 1)
git commit -m "SterakFood 6F12D: mesas web persistentes, CAS y cobros versionados"
if errorlevel 1 (echo Error o sin cambios en git commit. & pause & exit /b 1)
git push origin main
if errorlevel 1 (echo ERROR: no se pudo publicar. & pause & exit /b 1)
echo.
echo PUBLICACION_OK - Verifica Render antes de habilitar la variable.
pause
