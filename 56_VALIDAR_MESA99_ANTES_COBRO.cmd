@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3B · 56_VALIDAR_MESA99_ANTES_COBRO ===
python "%~dp0piloto_r53b.py" precobro
if errorlevel 1 (
 echo [BLOQUEADO] No seguir sin revisar el resultado.
 pause
 exit /b 1
)
echo [OK] Tarea terminada.
pause
endlocal
