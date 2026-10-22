$ErrorActionPreference = 'Stop'
try {
    Write-Host ''
    Write-Host 'SAN MARTIN POS - RESTAURAR TICKETERA QUE YA IMPRIME' -ForegroundColor Cyan
    Write-Host 'Este instalador NO cambia ticketera.py, Python, impresoras ni bases de datos.'
    Write-Host ''

    Add-Type -AssemblyName System.Windows.Forms
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = 'Elegi el iniciar_ticketera.bat VIEJO que SI imprime'
    $dialog.Filter = 'Archivo de inicio de ticketera (iniciar_ticketera.bat)|iniciar_ticketera.bat|Archivos BAT (*.bat)|*.bat'
    $dialog.InitialDirectory = $desktop
    $dialog.FileName = 'iniciar_ticketera.bat'
    $dialog.CheckFileExists = $true
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        Write-Host 'Cancelado. No se modifico el acceso del escritorio.' -ForegroundColor Yellow
        exit 2
    }
    $oldBat = $dialog.FileName
    $oldFolder = Split-Path -Parent $oldBat
    $oldPy = Join-Path $oldFolder 'ticketera.py'
    if (-not (Test-Path -LiteralPath $oldPy -PathType Leaf)) {
        throw 'En la misma carpeta del BAT elegido no encuentro ticketera.py. Selecciona el BAT viejo de la carpeta que te funciono.'
    }
    $batText = Get-Content -LiteralPath $oldBat -Raw
    if ($batText -notmatch 'ticketera[.]py') {
        throw 'El BAT seleccionado no parece abrir ticketera.py. No se modifico el acceso.'
    }
    # No copiar ni modificar los archivos originales. Solo guardar su ruta.
    $appdir = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
    New-Item -Path $appdir -ItemType Directory -Force | Out-Null
    $launcherSource = Join-Path $PSScriptRoot 'abrir_web_y_ticketera_vieja.ps1'
    $launcherDest = Join-Path $appdir 'abrir_web_y_ticketera_vieja.ps1'
    $configDest = Join-Path $appdir 'ticketera_funcional_bat.txt'
    Copy-Item -LiteralPath $launcherSource -Destination $launcherDest -Force
    Set-Content -LiteralPath $configDest -Value $oldBat -Encoding UTF8
    $iconSource = Join-Path $PSScriptRoot 'san_martin.ico'
    $iconDest = Join-Path $appdir 'san_martin.ico'
    if (Test-Path -LiteralPath $iconSource -PathType Leaf) { Copy-Item -LiteralPath $iconSource -Destination $iconDest -Force }

    $psExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psExe -PathType Leaf)) { throw 'No se encontro Windows PowerShell.' }
    $shell = New-Object -ComObject WScript.Shell
    $newShortcut = Join-Path $desktop 'San Martin POS - NUEVO.lnk'
    $mainShortcut = Join-Path $desktop 'San Martin POS.lnk'
    $sc = $shell.CreateShortcut($newShortcut)
    $sc.TargetPath = $psExe
    $sc.Arguments = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $launcherDest + '"'
    $sc.WorkingDirectory = $appdir
    if (Test-Path -LiteralPath $iconDest) { $sc.IconLocation = $iconDest + ',0' }
    $sc.Description = 'San Martin POS: Render + ticketera vieja que funciona'
    $sc.Save()
    $test = $shell.CreateShortcut($newShortcut)
    if (-not (Test-Path -LiteralPath $test.TargetPath -PathType Leaf) -or $test.Arguments -notmatch 'abrir_web_y_ticketera_vieja') {
        throw 'No se pudo verificar el acceso directo nuevo.'
    }
    if (Test-Path -LiteralPath $mainShortcut -PathType Leaf) {
        $oldShortcut = Join-Path $desktop ('San Martin POS - acceso anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.lnk')
        Move-Item -LiteralPath $mainShortcut -Destination $oldShortcut -ErrorAction Stop
        Write-Host ('Respaldo del acceso anterior: ' + $oldShortcut)
    }
    Move-Item -LiteralPath $newShortcut -Destination $mainShortcut -ErrorAction Stop
    # Versiones anteriores tambien creaban un .url con el mismo nombre visible.
    # Guardarlo sin borrarlo, para dejar un unico icono San Martin POS en el escritorio.
    $oldUrl = Join-Path $desktop 'San Martin POS.url'
    if (Test-Path -LiteralPath $oldUrl -PathType Leaf) {
        $oldUrlBackup = Join-Path $desktop ('San Martin POS - acceso web anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.url')
        Move-Item -LiteralPath $oldUrl -Destination $oldUrlBackup -ErrorAction Stop
        Write-Host ('Respaldo del acceso URL: ' + $oldUrlBackup)
    }
    Write-Host ''
    Write-Host 'INSTALACION CORRECTA.' -ForegroundColor Green
    Write-Host ('Ticketera probada que se usara: ' + $oldBat) -ForegroundColor Green
    Write-Host 'Desde ahora, San Martin POS abrira Render y ese BAT viejo.'
    Write-Host 'IMPORTANTE: no muevas ni borres los 2 archivos viejos de esa carpeta.' -ForegroundColor Yellow
    Write-Host 'La instalacion no imprime ni procesa pedidos. Antes del primer uso cierra cualquier ticketera abierta.' -ForegroundColor Yellow
    exit 0
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No borres el BAT viejo. Conserva los accesos de respaldo.'
    exit 1
}
