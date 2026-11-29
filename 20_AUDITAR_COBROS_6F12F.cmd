@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "RAIZ=%~dp0"
if exist "%RAIZ%manage.py" (
    set "PROYECTO=%RAIZ%"
) else if exist "%RAIZ%..\manage.py" (
    set "PROYECTO=%RAIZ%.."
) else (
    echo ERROR: Extrae la carpeta Sterak_6F12F_R1 junto a manage.py.
    pause
    exit /b 2
)
cd /d "%PROYECTO%"
if errorlevel 1 (
    echo ERROR: No se pudo acceder a la carpeta del proyecto.
    pause
    exit /b 2
)
echo === STERAKFOOD 6F.12F R1 - AUDITORIA SIN COBROS ===
python "%RAIZ%auditar_cobros_6f12f.py"
set "RESULTADO=%errorlevel%"
echo.
if "%RESULTADO%"=="0" (
    echo Auditoria completada. Los cobros cruzados siguen BLOQUEADOS.
) else (
    echo Auditoria con observaciones ^(codigo %RESULTADO%^). No habilitar cobros.
)
echo.
pause
exit /b %RESULTADO%
