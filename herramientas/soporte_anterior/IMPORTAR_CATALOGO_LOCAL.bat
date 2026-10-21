@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if errorlevel 1 goto :error
set "SM_LOCAL_MODE=1"
set "SM_LOCAL_IP=127.0.0.1"
title San Martin - Catalogo POS local v138.4

echo ==========================================
echo   CATALOGO POS LOCAL - V138.4
echo ==========================================
echo Carpeta: %CD%
echo.

if not exist "manage.py" (
  echo ERROR: Este BAT debe estar junto a manage.py.
  goto :error
)
if not exist ".venv_local\Scripts\python.exe" (
  echo ERROR: Falta .venv_local. Ejecuta PREPARAR_POS_LOCAL.bat.
  goto :error
)
if not exist "datos_locales\catalogo_pos.json" (
  echo ERROR: Falta datos_locales\catalogo_pos.json.
  goto :error
)
if not exist "verificar_y_finalizar_catalogo_pos.py" (
  echo ERROR: Falta verificar_y_finalizar_catalogo_pos.py.
  goto :error
)

echo Comprobando si los registros ya quedaron importados...
echo Solo importa si la base local esta realmente vacia.
echo.
".venv_local\Scripts\python.exe" "verificar_y_finalizar_catalogo_pos.py"
if errorlevel 1 goto :error

echo.
echo LISTO: El catalogo local quedo validado.
echo Podes abrir INICIAR_POS_LOCAL.bat para revisar el POS.
echo ADVERTENCIA: no uses esta caja para ventas reales hasta tener sincronizacion.
echo.
pause
exit /b 0

:error
echo.
echo NO SE COMPLETO LA VALIDACION DEL CATALOGO.
echo No borres la base de datos ni repitas loaddata manualmente.
echo Copia el mensaje de error mostrado arriba.
echo.
pause
exit /b 1
