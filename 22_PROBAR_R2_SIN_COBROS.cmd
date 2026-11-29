@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo === Pruebas de R2 en base temporal (no base del negocio) ===
for %%A in ("%~dp0..") do set "PROJECT=%%~fA"
cd /d "%PROJECT%"
python manage.py test desktop6e.tests_6f12f_r2 --settings=SisPedidos.settings_desktop
if errorlevel 1 (
    echo Fallaron pruebas. NO PUBLICAR R2.
    pause
    exit /b 1
)
echo R2_PRUEBAS_LOCALES_OK
pause
exit /b 0
