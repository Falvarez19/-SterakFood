$ErrorActionPreference = 'Stop'
$url = 'https://buffetclubsm.com.ar/dashboard/'
$nombre = 'San Martin POS'
try {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop -PathType Container)) {
        throw 'No se pudo encontrar la carpeta Escritorio de Windows.'
    }

    $carpetaApp = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'SanMartinPOS'
    New-Item -ItemType Directory -Path $carpetaApp -Force | Out-Null
    $iconSource = Join-Path $PSScriptRoot 'san_martin.ico'
    $iconTarget = Join-Path $carpetaApp 'san_martin.ico'
    if (Test-Path -LiteralPath $iconSource -PathType Leaf) {
        Copy-Item -LiteralPath $iconSource -Destination $iconTarget -Force
    }

    # Elegimos un navegador REAL instalado, nunca un destino vacio.
    $candidatos = @()
    if (${env:ProgramFiles(x86)}) {
        $candidatos += (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe')
        $candidatos += (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe')
    }
    if ($env:ProgramFiles) {
        $candidatos += (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe')
        $candidatos += (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe')
    }
    if ($env:LOCALAPPDATA) {
        $candidatos += (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
        $candidatos += (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe')
    }
    $browser = $candidatos | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

    if ($browser) {
        $target = [string]$browser
        $arguments = '--app="' + $url + '"'
        Write-Host ('Navegador encontrado: ' + $target)
    } else {
        # Explorer puede entregar la URL al navegador predeterminado.
        $target = Join-Path $env:WINDIR 'explorer.exe'
        $arguments = $url
        if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
            throw 'No se encontro Edge, Chrome ni el Explorador de Windows.'
        }
        Write-Host 'Sin Edge/Chrome en rutas habituales; se utilizara el navegador predeterminado.'
    }

    $final = Join-Path $desktop ($nombre + '.lnk')
    $temporal = Join-Path $desktop ($nombre + ' - NUEVO.lnk')
    if (Test-Path -LiteralPath $temporal) { Remove-Item -LiteralPath $temporal -Force }
    $shell = New-Object -ComObject WScript.Shell
    $atajo = $shell.CreateShortcut($temporal)
    $atajo.TargetPath = $target
    $atajo.Arguments = $arguments
    $atajo.WorkingDirectory = (Split-Path -Parent $target)
    if (Test-Path -LiteralPath $iconTarget -PathType Leaf) {
        $atajo.IconLocation = $iconTarget + ',0'
    }
    $atajo.Description = 'San Martin - panel central del buffet'
    $atajo.Save()

    # Validar ANTES de apartar el acceso viejo.
    if (-not (Test-Path -LiteralPath $temporal -PathType Leaf)) { throw 'No se creo el acceso .lnk.' }
    $verificar = $shell.CreateShortcut($temporal)
    if ([string]::IsNullOrWhiteSpace($verificar.TargetPath) -or -not (Test-Path -LiteralPath $verificar.TargetPath -PathType Leaf)) {
        throw 'El acceso nuevo no tiene un destino valido.'
    }
    if ($verificar.Arguments -notlike '*buffetclubsm.com.ar/dashboard/*') {
        throw 'El acceso nuevo no incluye la direccion correcta.'
    }

    if (Test-Path -LiteralPath $final -PathType Leaf) {
        $viejo = Join-Path $desktop ($nombre + ' - anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.lnk')
        Move-Item -LiteralPath $final -Destination $viejo -ErrorAction Stop
        Write-Host ('Acceso anterior conservado: ' + $viejo)
    }
    $urlViejo = Join-Path $desktop ($nombre + '.url')
    if (Test-Path -LiteralPath $urlViejo -PathType Leaf) {
        $viejo = Join-Path $desktop ($nombre + ' - anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.url')
        Move-Item -LiteralPath $urlViejo -Destination $viejo -ErrorAction Stop
        Write-Host ('Acceso .url anterior conservado: ' + $viejo)
    }
    Move-Item -LiteralPath $temporal -Destination $final -ErrorAction Stop

    Write-Host ''
    Write-Host 'INSTALACION CORRECTA: San Martin POS ya esta en tu escritorio.' -ForegroundColor Green
    Write-Host ('Destino: ' + $target)
    Write-Host ('Direccion web: ' + $url)
    Write-Host 'Abriendo el panel central...' -ForegroundColor Green
    Start-Process -FilePath $final -ErrorAction Stop
    Write-Host 'LISTO. Para el uso diario, usa el icono San Martin POS.' -ForegroundColor Green
    Write-Host 'La ticketera y el modo sin internet aun son tareas separadas.' -ForegroundColor Yellow
    exit 0
} catch {
    Write-Host ''
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No se modificaron Django, Render ni las bases de datos.' -ForegroundColor Yellow
    Write-Host 'Alternativa: copia ABRIR_SAN_MARTIN.url al escritorio y usalo.' -ForegroundColor Yellow
    exit 1
}
