@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".git" (
  echo No hay .git en esta carpeta.
  pause
  exit /b 1
)
git diff --cached --quiet
if errorlevel 1 (
  echo Hay CAMBIOS YA PREPARADOS en Git. No mezclar commits.
  pause
  exit /b 1
)
set /p "CONF=Para publicar el piloto 6F12E escribe PUBLICAR: "
if /I not "%CONF%"=="PUBLICAR" exit /b 1
git add -- SisPedidos/settings.py SisPedidos/settings_desktop.py desktop6c/urls.py desktop6e/models.py desktop6e/migrations/0004_sync_pilot_6f12e.py desktop6e/bidirectional_6f12e.py desktop6e/bidirectional_client_6f12e.py desktop6e/mesas_6f12.py desktop6e/web_shared_salon_6f12d.py desktop6e/management/commands/desktop_mesas_sync_loop.py pedidos/views.py pedidos/templates/pedidos/salon.html pedidos/templates/pedidos/base.html pedidos/static/script/script.js
if errorlevel 1 goto ERROR
git commit -m "SterakFood 6F12E piloto: comandas bidireccionales protegidas"
if errorlevel 1 goto ERROR
git push
if errorlevel 1 goto ERROR
echo.
echo 6F12E_PUBLICADO_OK
pause
exit /b 0
:ERROR
echo Error de Git: verifica el mensaje antes de reintentar.
pause
exit /b 1
