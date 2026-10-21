@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title San Martin - Crear acceso de escritorio
if not exist "manage.py" (
 echo ERROR: Copia el paquete junto a manage.py.
 goto :error
)
if not exist ".venv_pos_esta_pc\Scripts\pythonw.exe" (
 echo Primero inicia SAN_MARTIN_POS.bat para preparar esta PC.
 goto :error
)
if not exist "herramientas\san_martin_lanzador.pyw" (
 echo ERROR: Falta la carpeta herramientas del ZIP.
 goto :error
)
echo =======================================
echo INSTALANDO ACCESO DIRECTO SAN MARTIN POS
echo =======================================
powershell -NoProfile -ExecutionPolicy Bypass -File "herramientas\crear_acceso_directo.ps1"
if errorlevel 1 goto :error
powershell -NoProfile -ExecutionPolicy Bypass -File "herramientas\ordenar_carpeta.ps1"
if errorlevel 1 (
 echo AVISO: acceso creado, pero no se pudo ordenar la carpeta.
 echo El panel funciona de todas formas.
)
echo.
echo LISTO. Usa el icono SAN MARTIN POS del escritorio desde ahora.
attrib +h "%~f0" >nul 2>&1
echo SAN_MARTIN_POS.bat queda disponible para reparaciones.
echo No se cambio Django, las ventas, Render ni la base de datos.
echo.
pause
exit /b 0
:error
echo.
echo No se completo el acceso directo. No se modificaron los datos.
pause
exit /b 1
