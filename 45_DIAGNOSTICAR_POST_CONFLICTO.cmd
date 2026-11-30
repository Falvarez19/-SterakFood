@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F - POST CONFLICTOSYNC - SOLO LECTURA ===
python "%~dp0diagnosticar_post_conflicto.py"
if errorlevel 1 (
 echo [BLOQUEADO] No reintentar recuperacion ni activar cobros.
 pause
 exit /b 1
)
echo.
echo [FIN] Diagnostico sin escrituras. Pasame el resultado completo.
pause
endlocal
