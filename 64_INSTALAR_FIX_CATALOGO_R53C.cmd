@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo === STERAKFOOD R5.3C - FIX CATALOGO NEON / MESA 99 ===
echo SOLO codigo y pruebas aisladas. NO cobros ni cambios de bases operativas.
python "%~dp0instalar_fix_r53c.py"
if errorlevel 1 (
 echo.
 echo [BLOQUEADO] R5.3C requiere revision. NO COBRAR NI PUBLICAR.
 pause
 exit /b 1
)
echo.
echo [OK] R5.3C revisada. Pasar este registro antes de continuar.
pause
endlocal
