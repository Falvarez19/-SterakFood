@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo  STERAKFOOD 6F.12D - INSTALAR MESAS WEB NEON
 echo ==============================================
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" instalar_6f12d.py
) else (
  python instalar_6f12d.py
)
echo.
echo Revisar resultado antes de publicar.
pause
