$base = Split-Path -Parent $PSScriptRoot
$cfg = Join-Path $env:LOCALAPPDATA 'SanMartinPOS\ticketera_python.txt'
Write-Host '=== COMPROBACION DE TICKETERA SAN MARTIN ===' -ForegroundColor Cyan
if (Test-Path -LiteralPath $cfg) {
    $py = (Get-Content -LiteralPath $cfg -TotalCount 1).Trim()
    Write-Host ('Python elegido: ' + $py)
    if (Test-Path -LiteralPath $py) { & $py (Join-Path $PSScriptRoot 'comprobar_dependencias_ticketera.py') }
    else { Write-Host 'ERROR: Python no existe.' -ForegroundColor Red }
} else { Write-Host 'No se configuro la ticketera v148 todavia.' -ForegroundColor Yellow }
Write-Host ''
Write-Host 'Ticketera abierta:'
try {
    $procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -match 'ticketera[.]py' })
    if ($procs.Count) { $procs | Select-Object ProcessId,CommandLine | Format-List }
    else { Write-Host 'No hay ticketera iniciada.' -ForegroundColor Yellow }
} catch { Write-Host ('Error consultando procesos: ' + $_.Exception.Message) }
Write-Host ''
Write-Host 'Impresoras Windows de caja:'
try { Get-Printer | Where-Object { $_.Name -in @('FACTURA_PYTHON','FACTURA') } | Select-Object Name, PrinterStatus | Format-Table -AutoSize }
catch { Write-Host ('No se pudo consultar: ' + $_.Exception.Message) }
Write-Host ''
Write-Host 'Rutas originales: caja FACTURA_PYTHON; cocina 192.168.200.250; barra 192.168.200.198'
Write-Host 'El diagnostico NO imprime ni confirma pedidos.'
$logs = Join-Path $base 'datos_locales\logs'
Write-Host ('Logs: ' + $logs)
if (Test-Path $logs) {
    Get-ChildItem -LiteralPath $logs -Filter 'ticketera_error_*.log' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { Write-Host ('Ultimo error: ' + $_.FullName); Get-Content -LiteralPath $_.FullName -Tail 20 }
    Get-ChildItem -LiteralPath $logs -Filter 'ticketera_salida_*.log' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { Write-Host ('Ultima salida: ' + $_.FullName); Get-Content -LiteralPath $_.FullName -Tail 20 }
}
