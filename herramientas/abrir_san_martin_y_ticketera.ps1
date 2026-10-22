$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $PSScriptRoot
$web = 'https://buffetclubsm.com.ar/dashboard/'
$cfg = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
$logdir = Join-Path $base 'datos_locales\logs'
try { New-Item -ItemType Directory -Path $logdir -Force | Out-Null }
catch { $logdir = Join-Path $env:TEMP 'SanMartinPOS'; New-Item -ItemType Directory -Path $logdir -Force | Out-Null }
$logfile = Join-Path $logdir 'inicio_ticketera_v148.log'
function Log([string]$value) {
    try { Add-Content -LiteralPath $logfile -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' | ' + $value) -Encoding UTF8 }
    catch {}
}
function Alert([string]$value) {
    Log $value
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show($value, 'San Martin - Ticketera', 'OK', 'Warning') | Out-Null
    } catch {}
}

# Primero abrir el panel central como aplicacion.
try {
    $browsers = @()
    if (${env:ProgramFiles(x86)}) {
        $browsers += (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe')
        $browsers += (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe')
    }
    if ($env:ProgramFiles) {
        $browsers += (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe')
        $browsers += (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe')
    }
    if ($env:LOCALAPPDATA) { $browsers += (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe') }
    $browser = $browsers | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if ($browser) { Start-Process -FilePath $browser -ArgumentList ('--app="' + $web + '"') }
    else { Start-Process -FilePath $web }
    Log 'Panel central abierto.'
} catch { Alert ('No se pudo abrir el panel de Render: ' + $_.Exception.Message) }

$ticketera = Join-Path $base 'ticketera.py'
if (-not (Test-Path -LiteralPath $ticketera -PathType Leaf)) { Alert 'No encuentro ticketera.py. La impresion NO esta funcionando.'; exit 1 }

# Si ya hay una ticketera, no iniciar otra que pueda duplicar comandas.
try {
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop | Where-Object { $_.CommandLine -match 'ticketera[.]py' })
    if ($running.Count -gt 0) {
        Log ('Se detecto una ticketera iniciada, PID: ' + (($running | ForEach-Object { $_.ProcessId }) -join ', '))
        # No cambiar la instancia existente ni lanzar otra.
        exit 0
    }
} catch { Alert 'No se pudo verificar si la ticketera ya esta abierta. Por seguridad no iniciamos una segunda.'; exit 1 }

$pythonFile = Join-Path $cfg 'ticketera_python.txt'
if (-not (Test-Path -LiteralPath $pythonFile -PathType Leaf)) { Alert 'Falta configurar la ticketera. Ejecuta INSTALAR_TICKETERA_AUTOMATICA.bat.'; exit 1 }
$py = (Get-Content -LiteralPath $pythonFile -TotalCount 1 -Encoding UTF8).Trim()
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { Alert 'El Python de la ticketera ya no existe. Repite la instalacion.'; exit 1 }

$env:TICKETERA_BASE_URL = 'https://buffetclubsm.com.ar'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$outfile = Join-Path $logdir ('ticketera_salida_' + $stamp + '.log')
$errfile = Join-Path $logdir ('ticketera_error_' + $stamp + '.log')
try {
    $process = Start-Process -FilePath $py -ArgumentList @('-u', ('"' + $ticketera + '"')) -WorkingDirectory $base -WindowStyle Hidden -RedirectStandardOutput $outfile -RedirectStandardError $errfile -PassThru
    Start-Sleep -Seconds 2
    $process.Refresh()
    if ($process.HasExited) {
        Alert ('La ticketera se cerro al iniciar. Revisa los logs en: ' + $logdir)
        exit 1
    }
    Log ('Ticketera iniciada. PID ' + $process.Id + '. Log: ' + $outfile)
} catch { Alert ('No se pudo iniciar ticketera.py: ' + $_.Exception.Message); exit 1 }
