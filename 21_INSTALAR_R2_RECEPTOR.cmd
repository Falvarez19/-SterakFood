@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo === SterakFood 6F.12F R2 - Receptor protegido ===
python "%~dp0instalar_6f12f_r2.py"
if errorlevel 1 (
    echo ERROR: R2 NO fue instalado. Revisa el mensaje anterior.
    pause
    exit /b 1
)
echo R2 preparado, SIN cobros activos.
pause
exit /b 0
