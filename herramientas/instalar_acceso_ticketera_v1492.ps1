# San Martin POS - instalador v149.2
# Sin parametros de rutas: se localiza por su propia carpeta.
$ErrorActionPreference = 'Stop'
try {
    Write-Host ''
    Write-Host 'SAN MARTIN POS - INSTALADOR V149.2' -ForegroundColor Cyan
    Write-Host 'No cambia la ticketera original, Python, las impresoras ni Render.'
    Write-Host ''

    $ProjectDir = Split-Path -Parent $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($ProjectDir)) { throw 'No pude detectar la carpeta principal.' }
    $ProjectDir = (Resolve-Path -LiteralPath $ProjectDir -ErrorAction Stop).ProviderPath
    Write-Host ('Carpeta: ' + $ProjectDir)
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectDir 'manage.py') -PathType Leaf)) {
        throw 'El instalador y la carpeta herramientas deben estar en SisteMaSM, junto a manage.py.'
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
        return ($content -match 'ticketera[.]py')
    }

    $chosenBat = $null
    if (Test-TicketeraBat $rootBat) {
        $chosenBat = $rootBat
        Write-Host 'Encontrados juntos: iniciar_ticketera.bat y ticketera.py' -ForegroundColor Green
    } elseif (Test-Path -LiteralPath $cfgFile -PathType Leaf) {
        $saved = (Get-Content -LiteralPath $cfgFile -TotalCount 1 -Encoding UTF8).Trim().Trim([char]0xFEFF)
        if (Test-TicketeraBat $saved) {
            $chosenBat = $saved
            Write-Host ('Utilizando la ruta guardada: ' + $chosenBat) -ForegroundColor Green
        }
    }
    if (-not $chosenBat) {
        throw 'Faltan iniciar_ticketera.bat y/o ticketera.py juntos en la carpeta principal. No se abrio ningun selector y no se cambio el acceso.'
    }

    $launcherSource = Join-Path $PSScriptRoot 'abrir_web_y_ticketera_vieja.ps1'
    $iconSource = Join-Path $PSScriptRoot 'san_martin.ico'
    if (-not (Test-Path -LiteralPath $launcherSource -PathType Leaf)) {
        throw 'Falta herramientas\abrir_web_y_ticketera_vieja.ps1. Extrae el ZIP completo.'
    }
    $launcherDest = Join-Path $appdir 'abrir_web_y_ticketera_vieja.ps1'
    $iconDest = Join-Path $appdir 'san_martin.ico'
    Copy-Item -LiteralPath $launcherSource -Destination $launcherDest -Force
    if (Test-Path -LiteralPath $iconSource -PathType Leaf) {
        Copy-Item -LiteralPath $iconSource -Destination $iconDest -Force
    }

    $psExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psExe -PathType Leaf)) { throw 'No se encontro powershell.exe.' }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not (Test-Path -LiteralPath $desktop -PathType Container)) { throw 'No se encontro el escritorio de Windows.' }
    $shell = New-Object -ComObject WScript.Shell
    $mainShortcut = Join-Path $desktop 'San Martin POS.lnk'
    $newShortcut = Join-Path $appdir 'San Martin POS temporal.lnk'
    $sc = $shell.CreateShortcut($newShortcut)
    $sc.TargetPath = $psExe
    $sc.Arguments = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $launcherDest + '"'
    $sc.WorkingDirectory = $appdir
    if (Test-Path -LiteralPath $iconDest -PathType Leaf) { $sc.IconLocation = $iconDest + ',0' }
    $sc.Description = 'San Martin POS - panel Render y ticketera original'
    $sc.Save()
    $verify = $shell.CreateShortcut($newShortcut)
    if (-not (Test-Path -LiteralPath $verify.TargetPath -PathType Leaf) -or $verify.Arguments -notmatch 'abrir_web_y_ticketera_vieja[.]ps1') {
        throw 'No se pudo validar el acceso nuevo. El acceso anterior no se modifico.'
    }

    $backupdir = Join-Path $appdir 'Respaldos'
    New-Item -ItemType Directory -Path $backupdir -Force | Out-Null
    $timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    if (Test-Path -LiteralPath $mainShortcut -PathType Leaf) {
        Copy-Item -LiteralPath $mainShortcut -Destination (Join-Path $backupdir ('San Martin POS anterior ' + $timestamp + '.lnk')) -Force
    }
    # Guardar el acceso nuevo solo cuando se comprobo que el BAT original existe.
    Copy-Item -LiteralPath $newShortcut -Destination $mainShortcut -Force
    Remove-Item -LiteralPath $newShortcut -Force
    Set-Content -LiteralPath $cfgFile -Value $chosenBat -Encoding UTF8

    # Para evitar dos iconos iguales, respaldar el acceso .url anterior.
    $oldUrl = Join-Path $desktop 'San Martin POS.url'
    if (Test-Path -LiteralPath $oldUrl -PathType Leaf) {
        Move-Item -LiteralPath $oldUrl -Destination (Join-Path $backupdir ('San Martin POS anterior ' + $timestamp + '.url')) -Force
    }

    Write-Host ''
    Write-Host 'INSTALACION CORRECTA' -ForegroundColor Green
    Write-Host ('Ticketera: ' + $chosenBat)
    Write-Host 'No tenes que seleccionar el BAT otra vez.'
    Write-Host 'Cerra la ticketera abierta antes de probar el icono del escritorio.'
    Write-Host 'Este instalador NO ejecuta la ticketera ni imprime tickets.'
    exit 0
} catch {
    Write-Host ''
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No borres los archivos originales ni el acceso del escritorio.'
    exit 1
}
