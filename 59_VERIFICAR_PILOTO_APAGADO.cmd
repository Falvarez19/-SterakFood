@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD R5.3B · 59_VERIFICAR_PILOTO_APAGADO ===
python "%~dp0piloto_r53b.py" verificar-apagado
if errorlevel 1 (
 echo [BLOQUEADO] No seguir sin revisar el resultado.
 pause
 exit /b 1
)
echo [OK] Tarea terminada.
pause
endlocal
