# San Martin POS v165.2: instalacion segura con Python separado del POS anterior.
# Compatible con Windows PowerShell 5.1. No requiere rutas elegidas manualmente.
$ErrorActionPreference = 'Stop'
try {
    $base = Split-Path -Parent $PSScriptRoot
    $db = Join-Path $base 'datos_locales\sanmartin_local.sqlite3'
    $key = Join-Path $base 'datos_locales\django_secret.txt'
    $envDir = Join-Path $base '.venv_pos_unificado'
    $py = Join-Path $envDir 'Scripts\python.exe'
    $legacyPy = Join-Path $base '.venv_pos_esta_pc\Scripts\python.exe'
    $check = Join-Path $PSScriptRoot 'comprobar_dependencias_pos.py'
    $makeEnv = Join-Path $PSScriptRoot 'crear_entorno_pos.py'
    $prepare = Join-Path $PSScriptRoot 'preparar_pos_unificado.py'

    Write-Host ''
    Write-Host '========================================================' -ForegroundColor Cyan
    Write-Host ' SAN MARTIN POS - PREPARACION INTERNA v165.2' -ForegroundColor Cyan
    Write-Host '========================================================' -ForegroundColor Cyan
    Write-Host ('Proyecto: ' + $base)
    Write-Host 'La base, la ticketera vieja y el acceso anterior se conservan.'
    Write-Host ''

    if (!(Test-Path -LiteralPath $db -PathType Leaf)) {
        throw 'No encuentro datos_locales\sanmartin_local.sqlite3. Se detuvo para no crear una caja vacia.'
    }
    if (!(Test-Path -LiteralPath $key -PathType Leaf)) {
        throw 'No encuentro datos_locales\django_secret.txt. Se detuvo para no usar una clave distinta.'
    }
    foreach ($file in @($check, $makeEnv, $prepare, (Join-Path $base 'requirements.txt'))) {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) {throw ('Falta un archivo del paquete: ' + $file)}
    }

    if (!(Test-Path -LiteralPath $py -PathType Leaf)) {
        Write-Host '[1/3] Preparando un entorno nuevo, sin modificar el Python viejo...' -ForegroundColor Yellow
        $sources = @()
        if (Test-Path -LiteralPath $legacyPy -PathType Leaf) { $sources += $legacyPy }
        foreach ($cmdName in @('python.exe', 'python')) {
            $found = Get-Command $cmdName -ErrorAction SilentlyContinue
            if ($found -and $found.Source -and !($sources -contains $found.Source)) {
                $sources += $found.Source
            }
        }
        if ($sources.Count -eq 0) {
            throw 'No encontre Python. Necesitas Python 3.12 de Windows; no se cambio la instalacion anterior.'
        }
        $created = $false
        foreach ($source in $sources) {
            Write-Host ('Intentando usar: ' + $source)
            & $source $makeEnv $envDir
            if (($LASTEXITCODE -eq 0) -and (Test-Path -LiteralPath $py -PathType Leaf)) {
                $created = $true
                break
            }
        }
        if (!$created) { throw 'No se pudo preparar el entorno. La base y el icono anterior siguen intactos.' }
    } else {
        Write-Host '[1/3] Entorno del POS encontrado.' -ForegroundColor Green
    }

    # Comprobacion SIN python -c (que tenia las comillas rotas en v165).
    Write-Host '[2/3] Comprobando pip...' -ForegroundColor Cyan
    & $py $check --pip-only
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'El entorno no tiene pip. Intentando recuperarlo con ensurepip...' -ForegroundColor Yellow
        & $py -m ensurepip --upgrade
        if ($LASTEXITCODE -ne 0) {
            throw 'No se pudo instalar pip con ensurepip. Reinstala Python 3.12 con pip habilitado, sin borrar datos_locales.'
        }
        & $py $check --pip-only
        if ($LASTEXITCODE -ne 0) { throw 'pip sigue sin estar disponible. No se reemplazo el acceso.' }
    }

    Write-Host '[3/3] Comprobando librerias del sistema...' -ForegroundColor Cyan
    & $py $check
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Instalando dependencias para el NUEVO entorno. Requiere internet...' -ForegroundColor Yellow
        & $py -m pip install --disable-pip-version-check --no-input -r (Join-Path $base 'requirements.txt')
        if ($LASTEXITCODE -ne 0) {
            throw 'Fallo la instalacion de dependencias. Revisa la conexion o el error anterior. No se reemplazo el icono.'
        }
        & $py $check
        if ($LASTEXITCODE -ne 0) { throw 'Faltan dependencias despues de instalar. No se reemplazo el icono.' }
    }

    Write-Host 'Preparando y respaldando la base local...' -ForegroundColor Cyan
    & $py $prepare
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar la base local. El acceso anterior sigue intacto.' }

    Write-Host 'PREPARACION LOCAL CORRECTA. Todavia no se modifico el acceso del escritorio.' -ForegroundColor Green
    exit 0
} catch {
    Write-Host ''
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No se borro ninguna base, venta ni ticketera.' -ForegroundColor Yellow
    exit 1
}
