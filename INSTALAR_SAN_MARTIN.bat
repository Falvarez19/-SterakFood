@echo off
setlocal
cd /d "%~dp0"
title San Martin POS - Instalacion unica y reparacion
color 0A
set "PYTHON=%~dp0.venv_pos_unificado\Scripts\python.exe"
if not exist "%PYTHON%" (
 echo ERROR: No se encontro el Python del POS unificado.
 echo El instalador anterior prepara .venv_pos_unificado.
 echo No se modificaron archivos.
 pause
 exit /b 1
)
echo Revisando modulos faltantes de Django...
"%PYTHON%" "%~dp0herramientas\recuperar_modulos_pos.py"
if errorlevel 1 (
 echo ERROR: No se pudieron recuperar los modulos.
 pause
 exit /b 1
)
echo.
echo Comprobando Django antes de instalar...
"%PYTHON%" manage.py check
if errorlevel 1 (
 echo ERROR: Django aun tiene un problema. Revisar el mensaje anterior.
 echo No se ejecutaron migraciones ni se cambio el acceso del escritorio.
 pause
 exit /b 1
)
echo.
echo Codigo principal verificado. Continuando con el instalador unico...
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0herramientas\instalar_san_martin_todo.ps1"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
 echo INSTALACION INCOMPLETA. Lee el resultado anterior.
) else (
 echo Finalizo el asistente de instalacion.
)
echo.
pause
exit /b %RC%
