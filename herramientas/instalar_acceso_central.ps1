param([switch]$OpenAfterInstall)
$ErrorActionPreference = 'Stop'

try {
    $base = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
    $script = Join-Path $base 'herramientas\san_martin_central.pyw'
    $icon = Join-Path $base 'herramientas\san_martin.ico'
    if (-not (Test-Path -LiteralPath (Join-Path $base 'manage.py'))) {
        throw 'No se encontro manage.py. El paquete debe copiarse en la carpeta principal de SisteMaSM, no ejecutarse desde Descargas.'
    }
    if (-not (Test-Path -LiteralPath $script)) { throw 'Falta herramientas\san_martin_central.pyw.' }

    $candidates = @('.venv_pos_esta_pc','.venv_local','.venv')
    $python = $null
    $pythonw = $null
    foreach ($envFolder in $candidates) {
        $tryPython = Join-Path $base ($envFolder + '\Scripts\python.exe')
        $tryPythonw = Join-Path $base ($envFolder + '\Scripts\pythonw.exe')
        if ((Test-Path -LiteralPath $tryPython) -and (Test-Path -LiteralPath $tryPythonw)) {
            & $tryPython -c 'import tkinter; print("OK")' *> $null
            if ($LASTEXITCODE -eq 0) {
                $python = $tryPython
                $pythonw = $tryPythonw
                break
            }
        }
    }
    if (-not $pythonw) {
        throw 'No hay un entorno Python funcional en esta PC. Abri el proyecto y prepara Python local antes de usar la interfaz. No copies carpetas .venv desde otra computadora.'
    }

    # Check startup imports and Python syntax before creating or opening shortcut.
    & $python -c 'import ast,sys; ast.parse(open(sys.argv[1], encoding="utf-8").read()); print("GUI OK")' $script
    if ($LASTEXITCODE -ne 0) { throw 'El lanzador tiene un error de sintaxis. No se ha instalado.' }

    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) {
        $desktop = [Environment]::GetFolderPath('Desktop')
    }
    if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) {
        throw 'Windows no devolvio una ruta valida al Escritorio. Verifica la redireccion de OneDrive.'
    }
    $link = Join-Path $desktop 'San Martin POS.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $script + '"'
    $shortcut.WorkingDirectory = $base
    $shortcut.Description = 'San Martin - panel central en Render (no abre otra caja local)'
    if (Test-Path -LiteralPath $icon) { $shortcut.IconLocation = $icon + ',0' }
    $shortcut.Save()
    if (-not (Test-Path -LiteralPath $link)) { throw 'No se pudo guardar el acceso directo.' }
    Write-Host ''
    Write-Host 'INSTALACION CORRECTA' -ForegroundColor Green
    Write-Host ('Acceso directo creado en: ' + $link)
    Write-Host 'Este acceso abre el sistema de Render; no inicia una segunda caja local.'

    if ($OpenAfterInstall) {
        Write-Host ''
        Write-Host 'Abriendo San Martin POS...'
        $process = Start-Process -FilePath $pythonw -ArgumentList ('"' + $script + '"') -WorkingDirectory $base -PassThru
        Start-Sleep -Seconds 2
        $process.Refresh()
        if ($process.HasExited) {
            throw 'La interfaz se cerro al iniciarse. Revisa datos_locales\logs\error_lanzador_central.txt. Como alternativa abre https://buffetclubsm.com.ar/dashboard/'
        }
        Write-Host 'Ventana iniciada. El panel se abre en el navegador.' -ForegroundColor Green
    }
    exit 0
} catch {
    Write-Host ''
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No se modifico la base de datos ni la web publica.' -ForegroundColor Yellow
    exit 1
}
