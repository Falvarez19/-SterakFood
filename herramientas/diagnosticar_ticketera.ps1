$base = Split-Path -Parent $PSScriptRoot
Write-Host '== SAN MARTIN - DIAGNOSTICO DE TICKETERA ==' -ForegroundColor Cyan
Write-Host ('Carpeta: '+$base)
$py = $null
$candidates = @((Join-Path $base '.venv_pos_esta_pc\Scripts\python.exe'),(Join-Path $base '.venv_local\Scripts\python.exe'),(Join-Path $base '.venv\Scripts\python.exe'))
$cmd = Get-Command python.exe -ErrorAction SilentlyContinue
if ($cmd -and $cmd.Source) { $candidates += $cmd.Source }
foreach ($exe in $candidates) {
 if (-not (Test-Path $exe -PathType Leaf)) { continue }
 try { $result = & $exe -c 'import sys; print(sys.version)' 2>&1; if ($LASTEXITCODE -eq 0) {$py=$exe; Write-Host ('Python: '+$exe); break } } catch {}
}
if (-not $py) { Write-Host 'ERROR: Python no utilizable en esta PC.' -ForegroundColor Red }
else {
 Write-Host 'Comprobando dependencias de ticketera...'
 $checkFile = Join-Path $PSScriptRoot 'comprobar_dependencias_ticketera.py'
 if (-not (Test-Path -LiteralPath $checkFile)) { Write-Host 'ERROR: falta comprobar_dependencias_ticketera.py' -ForegroundColor Red }
 else { & $py $checkFile }
 if ($LASTEXITCODE -ne 0) { Write-Host 'ATENCION: la comprobacion no termino correctamente. Si informa modulos ausentes, usa REPARAR_DEPENDENCIAS_TICKETERA.bat' -ForegroundColor Yellow }
}
Write-Host ''
Write-Host 'Procesos ticketera actuales:'
try {
 Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" | Where-Object { $_.CommandLine -match 'ticketera[.]py' } | Select-Object ProcessId,CommandLine | Format-List
} catch { Write-Host ('No se pudo consultar: '+$_.Exception.Message) }
Write-Host ''
Write-Host 'Impresoras instaladas en Windows:'
try { Get-Printer | Select-Object Name,PrinterStatus | Format-Table -AutoSize } catch { Write-Host ('No se pudo consultar: '+$_.Exception.Message) }
Write-Host ''
Write-Host 'Nombres y destinos por defecto de ticketera.py:'
Write-Host ('Caja: '+$(if($env:IMPRESORA_CAJA){$env:IMPRESORA_CAJA}else{'FACTURA_PYTHON'}))
Write-Host ('Cocina TCP/9100: '+$(if($env:IP_COCINA){$env:IP_COCINA}else{'192.168.200.250'}))
Write-Host ('Barra TCP/9100: '+$(if($env:IP_BARRA){$env:IP_BARRA}else{'192.168.200.198'}))
Write-Host 'AVISO: que figure en Windows no garantiza que haya papel ni conexion.'
Write-Host ''
$logs = Join-Path $base 'datos_locales\logs'
Write-Host ('Logs locales: '+$logs)
if(Test-Path $logs) {
 Get-ChildItem -Path $logs -File | Where-Object {$_.Name -match 'ticketera_(inicio_nube|error_|run_)'} | Sort-Object LastWriteTime -Descending | Select-Object -First 4 | ForEach-Object {
    Write-Host ('-- '+$_.Name+' --'); Get-Content -Path $_.FullName -Tail 12 -ErrorAction SilentlyContinue
 }
}
Write-Host '\nNo se crearon pedidos ni se marcaron tickets como impresos.'

Write-Host ''
Write-Host 'Red local: comprobacion TCP sin imprimir ni enviar datos:'
foreach ($entry in @(@('Cocina', $(if ($env:IP_COCINA) {$env:IP_COCINA} else {'192.168.200.250'})), @('Barra', $(if ($env:IP_BARRA) {$env:IP_BARRA} else {'192.168.200.198'})))) {
 $client = New-Object System.Net.Sockets.TcpClient
 try {
   $ar = $client.BeginConnect([string]$entry[1], 9100, $null, $null)
   if ($ar.AsyncWaitHandle.WaitOne(1100, $false)) {
     $client.EndConnect($ar)
     Write-Host ($entry[0]+': puerto 9100 accesible ('+$entry[1]+')') -ForegroundColor Green
   } else { Write-Host ($entry[0]+': no responde al puerto 9100 ('+$entry[1]+')') -ForegroundColor Yellow }
 } catch { Write-Host ($entry[0]+': sin conexion a '+$entry[1]) }
 finally { $client.Close() }
}
try {
 $nombre = if ($env:IMPRESORA_CAJA) {$env:IMPRESORA_CAJA} else {'FACTURA_PYTHON'}
 $printer = Get-Printer -Name $nombre -ErrorAction SilentlyContinue
 if (-not $printer) { Write-Host ('ALERTA: no existe la impresora de caja '+$nombre) -ForegroundColor Yellow }
 elseif ($printer.PrinterStatus -ne 'Normal') { Write-Host ('ALERTA: '+$nombre+' aparece como '+$printer.PrinterStatus+'. Revisar impresora USB, cola y driver.') -ForegroundColor Yellow }
} catch {}
