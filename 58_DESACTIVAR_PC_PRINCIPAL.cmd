@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3B · 58_DESACTIVAR_PC_PRINCIPAL ===
python "%~dp0piloto_r53b.py" desactivar
if errorlevel 1 (
 echo [BLOQUEADO] No seguir sin revisar el resultado.
 pause
 exit /b 1
)
echo [OK] Tarea terminada.
pause
endlocal
