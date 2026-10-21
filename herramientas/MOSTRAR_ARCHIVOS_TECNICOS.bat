@echo off
setlocal
cd /d "%~dp0\.."
echo RESTAURANDO VISIBILIDAD DE HERRAMIENTAS - NO BORRA DATOS
for %%F in ("APARTAR_ARCHIVOS_OBSOLETOS.bat" "APARTAR_ARCHIVOS_OBSOLETOS.ps1" "AUTORIZAR_POS_EN_RED_PRIVADA.bat" "CREAR_CATALOGO_DESDE_BACKUP.bat" "IMPORTAR_CATALOGO_LOCAL.bat" "INICIAR_POS_LOCAL.bat" "INICIAR_TICKETERA_LOCAL.bat" "PREPARAR_POS_LOCAL.bat" "QUITAR_ACCESO_POS_RED.bat" "QUITAR_TESTS_ANTERIORES.bat" "crear_catalogo_desde_backup.py" "crear_clave_local.py" "verificar_y_finalizar_catalogo_pos.py") do if exist "%%~F" attrib -h "%%~F" >nul 2>&1
echo Archivos de mantenimiento visibles nuevamente.
pause
