@echo off
setlocal
cd /d "%~dp0"
echo === STERAKFOOD 6F12F - COMPARAR CONFLICTO SQLITE / NEON ===
echo No procesa pagos ni modifica mesas. Respaldo en perfil Windows.
python "%~dp0comparar_conflicto.py"
if errorlevel 1 (
  echo.
  echo [BLOQUEADO] Comparacion incompleta. NO HABILITAR COBROS.
  pause
  exit /b 1
)
echo.
echo [FIN] Comparacion terminada. Pegar en ChatGPT solo el texto del CMD.
echo NO enviar archivos del resguardo porque pueden tener datos privados.
pause
endlocal
