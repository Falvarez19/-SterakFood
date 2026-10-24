$ErrorActionPreference = 'Stop'
$app = Join-Path $env:LOCALAPPDATA 'SanMartinPOS\WebTicketera'
$log = Join-Path $app 'inicio_web_ticketera.log'
$url = 'https://buffetclubsm.com.ar/salon/'
function Log([string]$message) {
  try { Add-Content -LiteralPath $log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' | ' + $message) -Encoding UTF8 } catch {}
}
function Alert([string]$message) {
  Log ('AVISO: ' + $message)
  try {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show($message,'San Martin - Ticketera','OK','Warning') | Out-Null
  } catch {}
}
$lock = $null
$owns = $false
try {
  $lock = [System.Threading.Mutex]::new($false, 'Local\SanMartinWebTicketeraAbrir')
  $owns = $lock.WaitOne(0)
  if (-not $owns) { exit 0 }
  # Abrir el Salon ONLINE. No inicia caja local ni hace migraciones.
  try {
    # Usar navegador real si esta disponible; evita accesos .url defectuosos.
    $browsers = @()
    if (${env:ProgramFiles(x86)}) {
      $browsers += (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe')
      $browsers += (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe')
    }
    if ($env:ProgramFiles) {
      $browsers += (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe')
      $browsers += (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe')
    }
    $browsers += (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
    $browser = $browsers | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if ($browser) {
      Start-Process -FilePath $browser -ArgumentList ('--app="' + $url + '"') -ErrorAction Stop
    } else {
      Start-Process -FilePath $url -ErrorAction Stop
    }
    Log 'Salon online solicitado al navegador.'
  } catch {
    Alert ('No pude abrir la web de San Martin: ' + $_.Exception.Message)
  }
  # No duplicar instancias, pues imprimirian comandas repetidas.
  try {
    $workers = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop | Where-Object {
      $_.CommandLine -match 'ticketera(_dual)?[.]py'
    })
  } catch {
    Alert 'No pude verificar las ticketeras ya abiertas. Por seguridad no inicio una segunda.'
    exit 1
  }
  $duals = @($workers | Where-Object { $_.CommandLine -match 'ticketera_dual[.]py' })
  if ($duals.Count -gt 0) {
    Alert 'Hay una ticketera DUAL abierta. Cerra esa ticketera antes de usar la original de la web; no voy a iniciar otra encima.'
    exit 1
  }
  if ($workers.Count -gt 0) {
    Log ('Ticketera ya funcionando. No se inicio una segunda. PID: ' + (($workers | ForEach-Object {$_.ProcessId}) -join ','))
    exit 0
  }
  $cfg = Join-Path $app 'ruta_ticketera.txt'
  if (-not (Test-Path -LiteralPath $cfg -PathType Leaf)) {
    Alert 'Falta la ruta de ticketera. Volve a ejecutar CONFIGURAR_ICONO_WEB_Y_TICKETERA.bat.'
    exit 1
  }
  $bat = (Get-Content -LiteralPath $cfg -Encoding UTF8 -TotalCount 1).Trim()
  if (-not (Test-Path -LiteralPath $bat -PathType Leaf)) {
    Alert 'No encuentro iniciar_ticketera.bat. No se inicio la impresora.'
    exit 1
  }
  $folder = Split-Path -Parent $bat
  if (-not (Test-Path -LiteralPath (Join-Path $folder 'ticketera.py') -PathType Leaf)) {
    Alert 'Falta ticketera.py junto al BAT. No se inicio la impresora.'
    exit 1
  }
  try {
    $process = New-Object System.Diagnostics.ProcessStartInfo
    $process.FileName = $env:ComSpec
    $process.Arguments = '/d /s /c ""' + $bat + '""'
    $process.WorkingDirectory = $folder
    $process.CreateNoWindow = $true
    $process.UseShellExecute = $false
    $started = [System.Diagnostics.Process]::Start($process)
    if (-not $started) { throw 'El BAT de la ticketera no arranco.' }
    Log ('BAT de ticketera ejecutado: ' + $bat)
    Start-Sleep -Seconds 2
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object {
      $_.CommandLine -match 'ticketera[.]py'
    })
    if ($running.Count -eq 0) {
      Alert ('La ticketera no sigue abierta. Ejecuta el BAT original manualmente para diagnosticarlo. Log: ' + $log)
    } else {
      Log ('Ticketera abierta. PID: ' + (($running | ForEach-Object {$_.ProcessId}) -join ','))
    }
  } catch {
    Alert ('No pude iniciar la ticketera: ' + $_.Exception.Message)
  }
} finally {
  if ($lock) {
    if ($owns) { try { $lock.ReleaseMutex() } catch {} }
    $lock.Dispose()
  }
}
