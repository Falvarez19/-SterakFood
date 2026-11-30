@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3B · 54_VALIDAR_RENDER_AUTORIZADO ===
python "%~dp0piloto_r53b.py" validar-render
if errorlevel 1 (
 echo [BLOQUEADO] No seguir sin revisar el resultado.
 pause
 exit /b 1
)
echo [OK] Tarea terminada.
pause
endlocal
