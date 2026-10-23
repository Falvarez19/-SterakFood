# Codificacion UTF-8 sin BOM. Ejecutar via el acceso directo San Martin POS.
$ErrorActionPreference = 'Stop'
$proyecto = Split-Path -Parent $PSScriptRoot
$python = Join-Path $proyecto '.venv_pos_unificado\Scripts\python.exe'
$pythonw = Join-Path $proyecto '.venv_pos_unificado\Scripts\pythonw.exe'
$servicio = Join-Path $PSScriptRoot 'servidor_pos_unificado.py'
$worker = Join-Path $PSScriptRoot 'worker_pos_unificado.py'
$archivoClave = Join-Path $proyecto 'datos_locales\sync_pos_config.json'
$registro = Join-Path $proyecto 'datos_locales\logs'
New-Item -ItemType Directory -Path $registro -Force | Out-Null
function Aviso([string]$mensaje) {
  Add-Type -AssemblyName System.Windows.Forms
  [System.Windows.Forms.MessageBox]::Show($mensaje,'San Martín POS','OK','Warning') | Out-Null
}
try {
  if (!(Test-Path -LiteralPath $pythonw)) { throw 'Falta Python local. Ejecutá INSTALAR_SAN_MARTIN.bat primero.' }
  if (!(Test-Path -LiteralPath (Join-Path $proyecto 'datos_locales\sanmartin_local.sqlite3'))) { throw 'Falta la base de datos local. No se abrirá una caja vacía.' }
  $procesos = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction Stop)
  $servidorAbierto = @($procesos | Where-Object {$_.CommandLine -match 'servidor_pos_unificado[.]py'})
  # El servidor usa python.exe oculto con logs: pythonw.exe pierde el traceback.
  $salidaServidor = Join-Path $registro 'servidor_pos_stdout.log'
  $errorServidor = Join-Path $registro 'servidor_pos_stderr.log'
  if ($servidorAbierto.Count -eq 0) {
      if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Falta python.exe del POS unificado.' }
      Start-Process -FilePath $python -ArgumentList ('"'+$servicio+'"') -WorkingDirectory $proyecto -WindowStyle Hidden -RedirectStandardOutput $salidaServidor -RedirectStandardError $errorServidor | Out-Null
  }
  $listo=$false
  for($i=0;$i -lt 32;$i++) {
    $tcp=New-Object System.Net.Sockets.TcpClient
    try { $tcp.Connect('127.0.0.1',8080); $listo=$true;break }
    catch { Start-Sleep -Milliseconds 500 }
    finally { $tcp.Dispose() }
  }
  if (!$listo) {
      $detalle = ''
      if (Test-Path -LiteralPath $errorServidor) {
          $lineas = @(Get-Content -LiteralPath $errorServidor -Tail 11 -ErrorAction SilentlyContinue)
          $detalle = ($lineas -join [Environment]::NewLine).Trim()
      }
      if (!$detalle) {
          $detalle = 'No se detecto un traceback. Puede haber otro proceso ocupando el puerto 8080 o un servidor anterior bloqueado.'
      }
      if ($detalle.Length -gt 1500) { $detalle = $detalle.Substring($detalle.Length-1500) }
      throw ("No arranco el servidor local de mesas.`n`n" + $detalle + "`n`nLog: " + $errorServidor)
  }
  $procesos = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'")
  $workerAbierto = @($procesos | Where-Object {$_.CommandLine -match 'worker_pos_unificado[.]py'})
  if ((Test-Path $archivoClave) -and $workerAbierto.Count -eq 0) {
     Start-Process -FilePath $pythonw -ArgumentList ('"'+$worker+'"') -WorkingDirectory $proyecto -WindowStyle Hidden
  }
  # Única ticketera de las DOS colas: Render y SQLite local.
  # El BAT original continúa siendo el que utiliza el Python funcional de Windows.
  $procesos = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'")
  $ticketsAbiertos = @($procesos | Where-Object {$_.CommandLine -match 'ticketera[.]py'})
  if ($ticketsAbiertos.Count -eq 0) {
     $scriptTicketera = Join-Path $proyecto 'ticketera.py'
     $bat = Join-Path $proyecto 'iniciar_ticketera.bat'
     if ((Test-Path $scriptTicketera) -and (Test-Path $bat)) {
        $texto = Get-Content -LiteralPath $scriptTicketera -Raw
        if ($texto -notmatch 'SM_TICKETERA_DUAL_PRUEBA') { Aviso 'Esta ticketera no admite colas local y Render. No se inició; actualizá ticketera.py fuera de servicio.' }
        else {
          $info=New-Object System.Diagnostics.ProcessStartInfo
          $info.FileName=$env:ComSpec
          $info.Arguments='/d /s /c ""'+$bat+'""'
          $info.WorkingDirectory=$proyecto
          $info.UseShellExecute=$false
          $info.CreateNoWindow=$true
          $info.EnvironmentVariables['SM_TICKETERA_DUAL_PRUEBA']='1'
          $info.EnvironmentVariables['SM_TICKETERA_LOCAL_URL']='http://127.0.0.1:8080'
          $procesoTicket=[System.Diagnostics.Process]::Start($info)
          if (!$procesoTicket) { Aviso 'Windows no pudo iniciar la ticketera.' }
        }
     } else { Aviso 'No encontré iniciar_ticketera.bat y ticketera.py. El salón funcionará, pero no se imprimirá.' }
  }
  $destino='http://127.0.0.1:8080/salon/#grilla-mesas'
  $navegadores=@()
  if (${env:ProgramFiles(x86)}) {$navegadores+=Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'}
  if ($env:ProgramFiles) {$navegadores+=Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'}
  $edge=$navegadores | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
  if ($edge) {Start-Process -FilePath $edge -ArgumentList ('--app="'+$destino+'"')}
  else { Start-Process $destino }
} catch { Aviso ('No se inició San Martín: '+$_.Exception.Message) }
