@echo off
:: 1. Truco para auto-minimizarse
if not DEFINED IS_MINIMIZED set IS_MINIMIZED=1 && start "" /min "%~dpnx0" %* && exit

:: 2. FORZAR que la consola vaya a la carpeta donde está el .bat y el ticketera.py
cd /d "%~dp0"

:: 3. Título de la ventana (para identificarlo si lo maximizás)
title Ticketera Buffet San Martin

echo ==========================================
echo   Iniciando Vigilante de Impresiones...
echo ==========================================

:: 4. Iniciar el script de Python que vigila la nube e imprime
python ticketera.py