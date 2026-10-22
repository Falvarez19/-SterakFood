param([string]$ProjectDir = '')
$ErrorActionPreference = 'Stop'
try {
    Write-Host ''
    Write-Host 'SAN MARTIN POS - INICIO AUTOMATICO DE TICKETERA' -ForegroundColor Cyan
    Write-Host 'Este instalador NO modifica ticketera.py ni las impresoras.'
    Write-Host ''

    if ([string]::IsNullOrWhiteSpace($ProjectDir)) {
        $ProjectDir = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    }
    $ProjectDir = [System.IO.Path]::GetFullPath($ProjectDir)
    Write-Host ('Carpeta principal: ' + $ProjectDir)
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectDir 'manage.py') -PathType Leaf)) {
        throw 'Ejecuta el instalador desde la carpeta SisteMaSM, junto a manage.py.'
    }

    $appdir = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
    New-Item -ItemType Directory -Path $appdir -Force | Out-Null
    $cfgFile = Join-Path $appdir 'ticketera_funcional_bat.txt'
    $rootBat = Join-Path $ProjectDir 'iniciar_ticketera.bat'

    function Test-TicketeraBat([string]$path) {
        if ([string]::IsNullOrWhiteSpace($path)) { return $false }
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
        $folder = Split-Path -Parent $path
        if (-not (Test-Path -LiteralPath (Join-Path $folder 'ticketera.py') -PathType Leaf)) { return $false }
        $content = Get-Content -LiteralPath $path -Raw -ErrorAction Stop
        if ($content -notmatch 'ticketera[.]py') { return $false }
        return $true
    }

    $chosenBat = $null
    if (Test-TicketeraBat $rootBat) {
        $chosenBat = $rootBat
        Write-Host ('Detectado automaticamente: ' + $chosenBat) -ForegroundColor Green
    }
    if (-not $chosenBat -and (Test-Path -LiteralPath $cfgFile -PathType Leaf)) {
        $saved = (Get-Content -LiteralPath $cfgFile -TotalCount 1 -Encoding UTF8).Trim().Trim([char]0xFEFF)
        if (Test-TicketeraBat $saved) {
            $chosenBat = $saved
            Write-Host ('Usando ruta ya guardada: ' + $chosenBat) -ForegroundColor Green
        }
    }
    if (-not $chosenBat) {
        # Solo aparece esta ventana cuando el BAT no esta en SisteMaSM y no hay una ruta anterior valida.
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.OpenFileDialog
        $dialog.Title = 'No encuentro iniciar_ticketera.bat junto a ticketera.py. Busca el BAT que funciona.'
        $dialog.Filter = 'iniciar_ticketera.bat|iniciar_ticketera.bat|Archivos BAT (*.bat)|*.bat'
        $dialog.InitialDirectory = $ProjectDir
        $dialog.FileName = 'iniciar_ticketera.bat'
        $dialog.CheckFileExists = $true
        if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
            Write-Host 'Cancelado; no se cambio el acceso.' -ForegroundColor Yellow
            exit 2
        }
        if (-not (Test-TicketeraBat $dialog.FileName)) {
            throw 'El archivo elegido debe ejecutar ticketera.py y tener ese ticketera.py en su misma carpeta.'
        }
        $chosenBat = $dialog.FileName
    }

    $launcherSource = Join-Path $PSScriptRoot 'abrir_web_y_ticketera_vieja.ps1'
    $launcherDest = Join-Path $appdir 'abrir_web_y_ticketera_vieja.ps1'
    if (-not (Test-Path -LiteralPath $launcherSource -PathType Leaf)) { throw 'Falta el lanzador. Descomprime el ZIP entero.' }
    Copy-Item -LiteralPath $launcherSource -Destination $launcherDest -Force
    Set-Content -LiteralPath $cfgFile -Value $chosenBat -Encoding UTF8

    $iconSource = Join-Path $PSScriptRoot 'san_martin.ico'
    $iconDest = Join-Path $appdir 'san_martin.ico'
    if (Test-Path -LiteralPath $iconSource -PathType Leaf) {
        Copy-Item -LiteralPath $iconSource -Destination $iconDest -Force
    }

    $psExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psExe -PathType Leaf)) { throw 'No se encontro PowerShell de Windows.' }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shell = New-Object -ComObject WScript.Shell
    $mainShortcut = Join-Path $desktop 'San Martin POS.lnk'
    $newShortcut = Join-Path $appdir 'San Martin POS - NUEVO.lnk'
    $sc = $shell.CreateShortcut($newShortcut)
    $sc.TargetPath = $psExe
    $sc.Arguments = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $launcherDest + '"'
    $sc.WorkingDirectory = $appdir
    if (Test-Path -LiteralPath $iconDest -PathType Leaf) { $sc.IconLocation = $iconDest + ',0' }
    $sc.Description = 'San Martin POS: Render y ticketera de siempre'
    $sc.Save()
    $check = $shell.CreateShortcut($newShortcut)
    if (-not (Test-Path -LiteralPath $check.TargetPath -PathType Leaf) -or $check.Arguments -notmatch 'abrir_web_y_ticketera_vieja[.]ps1') {
        throw 'No se pudo comprobar el acceso nuevo; el anterior se conserva.'
    }
    $backupdir = Join-Path $appdir 'Respaldos'
    New-Item -ItemType Directory -Path $backupdir -Force | Out-Null
    if (Test-Path -LiteralPath $mainShortcut -PathType Leaf) {
        $oldShortcut = $shell.CreateShortcut($mainShortcut)
        if ($oldShortcut.Arguments -notmatch 'abrir_web_y_ticketera_vieja[.]ps1') {
            $destBackup = Join-Path $backupdir ('San Martin POS anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.lnk')
            Copy-Item -LiteralPath $mainShortcut -Destination $destBackup -Force
            Write-Host ('Respaldo del acceso anterior: ' + $destBackup)
        }
    }
    Move-Item -LiteralPath $newShortcut -Destination $mainShortcut -Force
    $oldUrl = Join-Path $desktop 'San Martin POS.url'
    if (Test-Path -LiteralPath $oldUrl -PathType Leaf) {
        $urlBackup = Join-Path $backupdir ('San Martin POS antiguo ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.url')
        Move-Item -LiteralPath $oldUrl -Destination $urlBackup -Force
    }

    Write-Host ''
    Write-Host 'INSTALACION CORRECTA: ya no tenes que elegir el BAT cada vez.' -ForegroundColor Green
    Write-Host ('Ticketera configurada: ' + $chosenBat)
    Write-Host 'Ahora cerra cualquier ticketera abierta antes de probar el icono San Martin POS.'
    Write-Host 'No muevas el BAT ni su ticketera.py. El instalador no arranca impresoras ni reimprime pedidos.'
    exit 0
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No borres el BAT que funciona. Si es necesario usa el acceso anterior respaldado.'
    exit 1
}
