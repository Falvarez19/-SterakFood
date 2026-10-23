# SINGLE installer entry point for Windows. Does not manipulate transactions.
# Everything else runs from this wizard, including optional cloud and printer linking.
$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $PSScriptRoot
$ps = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$py = Join-Path $base '.venv_pos_unificado\Scripts\python.exe'
$syncFile = Join-Path $base 'datos_locales\sync_pos_config.json'
$printerFile = Join-Path $base 'datos_locales\impresoras_config.json'
$prepare = Join-Path $PSScriptRoot 'instalar_pos_unificado.ps1'
$verify = Join-Path $PSScriptRoot 'verificar_conexion_render.py'
$syncGui = Join-Path $PSScriptRoot 'configurar_conexion_pos.py'
$printerGui = Join-Path $PSScriptRoot 'vincular_impresora.ps1'
$shortcut = Join-Path $PSScriptRoot 'crear_acceso_pos_unificado.ps1'
try {
    Write-Host ''
    Write-Host '========================================================' -ForegroundColor Cyan
    Write-Host ' SAN MARTIN POS - INSTALADOR UNICO v165.2' -ForegroundColor Cyan
    Write-Host '========================================================' -ForegroundColor Cyan
    Write-Host ('Proyecto: ' + $base)
    Write-Host 'No borra bases, cobros, archivos locales ni la ticketera vieja.'
    Write-Host 'No modifica la configuracion de Render en la nube.'
    Write-Host ''
    foreach ($file in @($ps, $prepare, $syncGui, $verify, $printerGui, $shortcut)) {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw ('Falta archivo de instalacion: ' + $file) }
    }

    Write-Host 'PASO 1/4 - Preparar POS local, dependencias y respaldos' -ForegroundColor Cyan
    & $ps -NoProfile -ExecutionPolicy Bypass -File $prepare
    if ($LASTEXITCODE -ne 0) { throw 'La preparacion local fallo. No se instalo un acceso nuevo.' }
    if (!(Test-Path -LiteralPath $py -PathType Leaf)) { throw 'No se encontro el Python nuevo despues de preparar el POS.' }

    Write-Host ''
    Write-Host 'PASO 2/4 - Conexion con Render' -ForegroundColor Cyan
    if (!(Test-Path -LiteralPath $syncFile -PathType Leaf)) {
        Write-Host 'Todavia no vinculaste esta PC con Render.' -ForegroundColor Yellow
        Write-Host 'La clave debe ser la MISMA variable SM_POS_PUSH_TOKEN de Render.'
        Write-Host 'Se abre un formulario privado. Podes cerrarlo si no la tenes.'
        & $py $syncGui
        if ($LASTEXITCODE -ne 0) { Write-Host 'No pude abrir el asistente de vinculacion.' -ForegroundColor Yellow }
    } else {
        Write-Host 'Ya existe una vinculacion. No se reemplazara la clave guardada.' -ForegroundColor Green
    }
    $linked = $false
    if (Test-Path -LiteralPath $syncFile -PathType Leaf) {
        & $py $verify
        $verifyCode = $LASTEXITCODE

        # A stale token in datos_locales is common after updating Render.
        # Ask once, never print it, never change it unless the operator agrees.
        if ($verifyCode -eq 5 -or $verifyCode -eq 2) {
            Write-Host 'La clave local no coincide con Render o no es valida.' -ForegroundColor Yellow
            Write-Host 'Verifica que SM_POS_PUSH_TOKEN exista en Render Environment.'
            $answerToken = Read-Host 'Queres volver a pegar la clave de Render ahora? [s/N]'
            if ($answerToken -match '^(s|si|s[ií]|y|yes)$') {
                & $py $syncGui
                if ($LASTEXITCODE -ne 0) {
                    Write-Host 'No se pudo abrir el formulario de vinculacion.' -ForegroundColor Yellow
                }
                if (Test-Path -LiteralPath $syncFile -PathType Leaf) {
                    & $py $verify
                    $verifyCode = $LASTEXITCODE
                }
            }
        }
        if ($verifyCode -eq 0) {
            $linked = $true
        } else {
            Write-Host 'La conexion remota NO esta verificada. No se enviaron ventas.' -ForegroundColor Yellow
        }
    } else {
        Write-Host 'Todavia no hay clave de sincronizacion. La caja local NO esta validada para servicio.' -ForegroundColor Yellow
    }

    Write-Host ''
    Write-Host 'PASO 3/4 - Impresoras (opcional)' -ForegroundColor Cyan
    if (Test-Path -LiteralPath $printerFile -PathType Leaf) {
        Write-Host 'Ya existe configuracion local de impresoras. No se cambiara.' -ForegroundColor Green
    } else {
        Write-Host 'Si ya imprimis con la configuracion original, podes omitir este paso.'
        $answer = Read-Host 'Tenes un archivo JSON de vinculacion descargado del panel y queres importarlo? [s/N]'
        if ($answer -match '^(s|si|sí|y|yes)$') {
            & $ps -NoProfile -STA -ExecutionPolicy Bypass -File $printerGui
            if ($LASTEXITCODE -ne 0) { Write-Host 'No se completo la vinculacion de impresoras; se conserva lo que funcionaba.' -ForegroundColor Yellow }
        }
    }
    # Do not alter printer drivers, its Python environment or old running process.
    $oldBat = Join-Path $base 'iniciar_ticketera.bat'
    $ticketpy = Join-Path $base 'ticketera.py'
    if (!(Test-Path -LiteralPath $oldBat -PathType Leaf) -or !(Test-Path -LiteralPath $ticketpy -PathType Leaf)) {
        Write-Host 'AVISO: no encontre los dos archivos de la ticketera. No se comprobo la impresion.' -ForegroundColor Yellow
    } else {
        $ticketContents = [System.IO.File]::ReadAllText($ticketpy)
        if ($ticketContents -notmatch 'SM_TICKETERA_DUAL_PRUEBA') {
            Write-Host 'AVISO: la ticketera encontrada no soporta aun colas local+Render.' -ForegroundColor Yellow
            Write-Host 'El instalador NO la reemplaza automaticamente.'
        } else {
            Write-Host 'Ticketera dual presente. Falta prueba fisica y revisar impresoras.' -ForegroundColor Green
        }
    }

    Write-Host ''
    Write-Host 'PASO 4/4 - Acceso unico de escritorio' -ForegroundColor Cyan
    if ($linked) {
        & $ps -NoProfile -ExecutionPolicy Bypass -File $shortcut
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo instalar el acceso directo.' }
        Write-Host ''
        Write-Host 'INSTALACION COMPLETA A NIVEL DE SOFTWARE.' -ForegroundColor Green
        Write-Host 'El unico icono San Martin POS abre directamente Mesas en la PC.' -ForegroundColor Green
        # Keep one installer visible in the project root. Archive only known old installers.
        $oldNames = @(
            'INSTALAR_POS_UNIFICADO.bat', 'INSTALAR_ACCESO_AUTOMATICO.bat',
            'INSTALAR_ACCESO_CON_TICKETERA.bat', 'INSTALAR_ACCESO_CON_TICKETERA_VIEJA.bat',
            'INSTALAR_SAN_MARTIN_CENTRAL.bat', 'INSTALAR_TICKETERA_AUTOMATICA.bat',
            'INSTALAR_CORRECCIONES_SALON_V150.bat',
            'INSTALAR_V151_DISENO_COMPACTO.bat', 'INSTALAR_V152_COMPACTO_Y_PRECIOS.bat'
        )
        $archive = Join-Path $env:LOCALAPPDATA 'SanMartinPOS\Respaldos\Instaladores_anteriores'
        foreach ($oldName in $oldNames) {
            $oldPath = Join-Path $base $oldName
            if (Test-Path -LiteralPath $oldPath -PathType Leaf) {
                try {
                    New-Item -ItemType Directory -Path $archive -Force | Out-Null
                    $dest = Join-Path $archive ((Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '_' + $oldName)
                    Move-Item -LiteralPath $oldPath -Destination $dest -ErrorAction Stop
                    Write-Host ('Instalador antiguo archivado: ' + $oldName)
                } catch {
                    Write-Host ('No pude archivar ' + $oldName + '. No se borro.') -ForegroundColor Yellow
                }
            }
        }
        Write-Host 'Antes de vender: verificar 1 cobro de prueba, Render e impresion fisica.' -ForegroundColor Yellow
    } else {
        Write-Host 'POS local preparado, pero Render aun no esta verificado.' -ForegroundColor Yellow
        Write-Host 'POR SEGURIDAD no se reemplazo el acceso directo del escritorio.' -ForegroundColor Yellow
        Write-Host 'Configura SM_POS_PUSH_TOKEN en Render y volve a ejecutar este MISMO instalador.' -ForegroundColor Yellow
        exit 2
    }
    exit 0
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No se borraron pedidos, base de datos ni ticketera.' -ForegroundColor Yellow
    exit 1
}
