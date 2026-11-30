@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo === STERAKFOOD R5.3B - COMPARAR CATALOGO SOLO LECTURA ===
echo Usar en la PC PRINCIPAL. NO modifica mesas ni registra pagos.
python "%~dp0diagnosticar_catalogo_mesa99.py"
if errorlevel 1 (
 echo.
 echo [BLOQUEADO] No realizar cobros. Pegame el registro del diagnostico.
 pause
 exit /b 1
)
echo.
echo [FIN] Pegame el registro antes de modificar productos o cobrar.
pause
endlocal
