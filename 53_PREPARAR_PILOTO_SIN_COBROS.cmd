@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3B CORREGIDO · 53_PREPARAR_PILOTO_SIN_COBROS ===
python "%~dp0piloto_r53b.py" preparar
if errorlevel 1 (
 echo [BLOQUEADO] No seguir sin revisar el resultado.
 pause
 exit /b 1
)
echo [OK] Tarea terminada.
pause
endlocal
