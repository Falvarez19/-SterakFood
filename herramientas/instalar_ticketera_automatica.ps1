$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $PSScriptRoot
$check = Join-Path $PSScriptRoot 'comprobar_dependencias_ticketera.py'
$source = Join-Path $PSScriptRoot 'ticketera_segura.py'
$dest = Join-Path $base 'ticketera.py'
$browserUrl = 'https://buffetclubsm.com.ar/dashboard/'

function Fail([string]$message) { throw $message }
function ValidPython([string]$path) {
    if (-not $path -or -not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    try {
        $out = & $path -c 'import sys; print(sys.version_info.major)' 2>$null
        return ($LASTEXITCODE -eq 0 -and ($out | Out-String).Trim() -eq '3')
    } catch { return $false }
}
function HasDeps([string]$path) {
    try { & $path $check; return ($LASTEXITCODE -eq 0) }
    catch { return $false }
}
try {
    Write-Host ''
    Write-Host '=== SAN MARTIN v148: RESTAURAR TICKETERA Y ARRANQUE AUTOMATICO ===' -ForegroundColor Cyan
    Write-Host ('Proyecto: ' + $base)
    if (-not (Test-Path -LiteralPath (Join-Path $base 'manage.py') -PathType Leaf)) { Fail 'Pon el contenido de este ZIP en SisteMaSM, donde esta manage.py.' }
    if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) { Fail 'No existe ticketera.py en esta carpeta. No se cambia nada.' }
    if (-not (Test-Path -LiteralPath $check -PathType Leaf) -or -not (Test-Path -LiteralPath $source -PathType Leaf)) { Fail 'Falta la carpeta herramientas del paquete.' }

    $candidates = @()
    foreach ($cmd in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) { if ($cmd.Source) { $candidates += $cmd.Source } }
    foreach ($dirname in @('.venv_pos_esta_pc', '.venv_local', '.venv', '.venv_ticketera')) {
        $candidates += (Join-Path $base ($dirname + '\Scripts\python.exe'))
    }
    $candidates = @($candidates | Select-Object -Unique)
    $working = @()
    foreach ($candidate in $candidates) { if (ValidPython $candidate) { $working += $candidate } }
    if ($working.Count -eq 0) { Fail 'No se encontro Python funcional. El acceso anterior no fue reemplazado.' }

    Write-Host ''
    Write-Host 'Buscando el Python que ya usabas con ticketera.py...' -ForegroundColor Cyan
    $selected = $null
    foreach ($candidate in $working) {
        Write-Host ('Revisando: ' + $candidate)
        if (HasDeps $candidate) { $selected = $candidate; break }
    }
    if (-not $selected) {
        # Solo instalamos librerias en un entorno virtual, nunca en Python global.
        $vdir = Join-Path $base '.venv_ticketera'
        $localPy = Join-Path $vdir 'Scripts\python.exe'
        if (-not (ValidPython $localPy)) {
            $globalPy = @($working | Where-Object { $_ -notmatch '\\.venv' }) | Select-Object -First 1
            if (-not $globalPy) { $globalPy = $working[0] }
            Write-Host 'Creando entorno aislado de la ticketera (solo en esta PC)...' -ForegroundColor Yellow
            & $globalPy -m venv $vdir
            if ($LASTEXITCODE -ne 0 -or -not (ValidPython $localPy)) { Fail 'No se pudo preparar .venv_ticketera.' }
        }
        Write-Host 'Faltan dependencias. Instalando en .venv_ticketera (requiere internet)...' -ForegroundColor Yellow
        & $localPy -m pip install -r (Join-Path $PSScriptRoot 'requirements_ticketera.txt')
        if ($LASTEXITCODE -ne 0) { Fail 'No se pudieron instalar las librerias. No se modifico el acceso del escritorio.' }
        if (-not (HasDeps $localPy)) { Fail 'La verificacion de librerias fallo despues de instalarlas. No se cambio el acceso.' }
        $selected = $localPy
    }

    Write-Host ('Python elegido: ' + $selected) -ForegroundColor Green
    $desk = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not (Test-Path -LiteralPath $desk -PathType Container)) { Fail 'No se encuentra el escritorio de Windows.' }
    $powershellExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $powershellExe -PathType Leaf)) { Fail 'No se encontro Windows PowerShell.' }

    $cfg = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
    New-Item -ItemType Directory -Path $cfg -Force | Out-Null
    $previousCfg = Join-Path $cfg 'ticketera_python.txt'
    if (Test-Path -LiteralPath $previousCfg) {
        Copy-Item -LiteralPath $previousCfg -Destination (Join-Path $cfg ('ticketera_python_anterior_' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')) -Force
    }
    Set-Content -LiteralPath $previousCfg -Value $selected -Encoding UTF8

    # Conservar copia del archivo real antes de sustituirlo por el original corregido.
    $backupFolder = Join-Path $base 'datos_locales\respaldos_ticketera'
    New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
    $backup = Join-Path $backupFolder ('ticketera_antes_v148_' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.py')
    Copy-Item -LiteralPath $dest -Destination $backup -ErrorAction Stop
    Copy-Item -LiteralPath $source -Destination $dest -Force -ErrorAction Stop
    Write-Host ('Respaldo del ticketera.py anterior: ' + $backup) -ForegroundColor Gray

    # El acceso apunta al script de inicio que abre Render y vigila la ticketera.
    $launcher = Join-Path $PSScriptRoot 'abrir_san_martin_y_ticketera.ps1'
    $argumentos = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $launcher + '"'
    $shell = New-Object -ComObject WScript.Shell
    $tmp = Join-Path $desk 'San Martin POS - NUEVO.lnk'
    $final = Join-Path $desk 'San Martin POS.lnk'
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
    $shortcut = $shell.CreateShortcut($tmp)
    $shortcut.TargetPath = $powershellExe
    $shortcut.Arguments = $argumentos
    $shortcut.WorkingDirectory = $base
    $ico = Join-Path $PSScriptRoot 'san_martin.ico'
    if (Test-Path -LiteralPath $ico -PathType Leaf) { $shortcut.IconLocation = $ico + ',0' }
    $shortcut.Description = 'San Martin POS: panel central y ticketera original'
    $shortcut.Save()
    $validation = $shell.CreateShortcut($tmp)
    if (-not (Test-Path -LiteralPath $validation.TargetPath -PathType Leaf) -or $validation.Arguments -notlike '*abrir_san_martin_y_ticketera.ps1*') { Fail 'No se pudo crear un acceso directo valido. El anterior sigue intacto.' }
    if (Test-Path -LiteralPath $final -PathType Leaf) {
        $old = Join-Path $desk ('San Martin POS - respaldo ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.lnk')
        Move-Item -LiteralPath $final -Destination $old -ErrorAction Stop
        Write-Host ('Acceso anterior guardado: ' + $old)
    }
    Move-Item -LiteralPath $tmp -Destination $final -ErrorAction Stop
    Write-Host ''
    Write-Host 'LISTO: Un doble clic en San Martin POS abre Render y la ticketera.' -ForegroundColor Green
    Write-Host 'No se iniciara durante la instalacion para evitar imprimir trabajos pendientes por sorpresa.' -ForegroundColor Yellow
    Write-Host 'Antes de abrir el acceso verifica que ninguna ticketera anterior siga funcionando.' -ForegroundColor Yellow
    Write-Host 'No se modificaron los pedidos, Django, Render ni las bases de datos.'
    exit 0
} catch {
    Write-Host ''
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'En caso de error, conserva el icono anterior y consulta este mensaje.' -ForegroundColor Yellow
    exit 1
}
