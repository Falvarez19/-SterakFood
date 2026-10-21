@echo off
setlocal
cd /d "%~dp0"
title San Martin - Extraer catalogo desde backup

echo ============================================
echo SAN MARTIN POS - EXTRAER CATALOGO DESDE BACKUP
echo ============================================
echo.
if not exist "manage.py" (
  echo ERROR: Copia los dos archivos del ZIP a la carpeta donde esta manage.py.
  goto :fallo
)
if not exist "crear_catalogo_desde_backup.py" (
  echo ERROR: Falta crear_catalogo_desde_backup.py
  goto :fallo
)
python --version
if errorlevel 1 goto :fallo
python "crear_catalogo_desde_backup.py" "%~1"
if errorlevel 1 goto :fallo

echo.
echo EXTRACCION TERMINADA. Ejecuta IMPORTAR_CATALOGO_LOCAL.bat.
pause
exit /b 0

:fallo
echo.
echo No se pudo preparar el catalogo. Copia el mensaje de error.
pause
exit /b 1
