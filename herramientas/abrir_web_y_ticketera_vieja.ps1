$ErrorActionPreference = 'Stop'
$appdir = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
$log = Join-Path $appdir 'inicio_ticketera_vieja.log'
$cfgFile = Join-Path $appdir 'ticketera_funcional_bat.txt'
function Log([string]$message) {
    try { Add-Content -LiteralPath $log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' | ' + $message) -Encoding UTF8 } catch {}
}
function Alert([string]$message) {
    Log ('AVISO: ' + $message)
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show($message, 'San Martin - Ticketera', 'OK', 'Warning') | Out-Null
    } catch {}
}
# Abrir el mismo panel online de San Martin, sin iniciar una caja local.
$url = 'https://buffetclubsm.com.ar/salon/#grilla-mesas'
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
    if ($browser) { Start-Process -FilePath $browser -ArgumentList ('--app="' + $url + '"') }
    else { Start-Process -FilePath $url }
    Log 'Panel Render abierto.'
} catch { Alert ('No se pudo abrir el navegador: ' + $_.Exception.Message) }

# Nunca lanzar dos ticketeras a la vez: duplicarian comandas.
try {
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop | Where-Object { $_.CommandLine -match 'ticketera[.]py' })
    if ($running.Count -gt 0) {
        Log ('Ticketera ya abierta. No se duplica. PID: ' + (($running | ForEach-Object { $_.ProcessId }) -join ','))
        exit 0
    }
} catch {
    Alert 'No pude confirmar si hay otra ticketera abierta. Por seguridad no voy a iniciar una segunda.'
    exit 1
}

if (-not (Test-Path -LiteralPath $cfgFile -PathType Leaf)) { Alert 'No encuentro la ruta de la ticketera vieja. Volve a ejecutar el instalador v149.2.'; exit 1 }
$bat = (Get-Content -LiteralPath $cfgFile -TotalCount 1 -Encoding UTF8).Trim().Trim([char]0xFEFF)
if (-not (Test-Path -LiteralPath $bat -PathType Leaf)) { Alert 'El BAT viejo fue movido o borrado. Dejalo en su carpeta original o reinstala el acceso v149.2.'; exit 1 }
$folder = Split-Path -Parent $bat
if (-not (Test-Path -LiteralPath (Join-Path $folder 'ticketera.py') -PathType Leaf)) { Alert 'Falta ticketera.py junto al BAT viejo. No se inicio ninguna impresora.'; exit 1 }
try {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $env:ComSpec
    # Equivalente a hacer doble clic en el BAT viejo, pero ocultando la consola.
    $info.Arguments = '/d /s /c ""' + $bat + '""'
    $info.WorkingDirectory = $folder
    $info.CreateNoWindow = $true
    $info.UseShellExecute = $false
    $proc = [System.Diagnostics.Process]::Start($info)
    if (-not $proc) { throw 'Windows no inicio el BAT.' }
    Log ('BAT viejo ejecutado: ' + $bat)
    Start-Sleep -Seconds 2
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -match 'ticketera[.]py' })
    if ($running.Count -eq 0) { Alert ('No se detecta la ticketera funcionando despues de abrir el BAT viejo. Revisar: ' + $log) }
    else { Log ('Ticketera detectada. PID: ' + (($running | ForEach-Object { $_.ProcessId }) -join ',')) }
} catch { Alert ('Error iniciando BAT viejo: ' + $_.Exception.Message); exit 1 }
