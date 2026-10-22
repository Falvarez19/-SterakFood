$base = Split-Path -Parent $PSScriptRoot
$py=$null
$paths=@((Join-Path $base '.venv_pos_esta_pc\Scripts\python.exe'),(Join-Path $base '.venv_local\Scripts\python.exe'))
foreach($c in $paths) {
 if(Test-Path -LiteralPath $c -PathType Leaf) {
  try { & $c -c 'import sys' 2>$null; if($LASTEXITCODE -eq 0){$py=$c;break} } catch {}
 }
}
if(-not $py){Write-Host 'No hay entorno local utilizable. No instalamos nada.' -ForegroundColor Red; exit 1}
Write-Host ('Instalando solo librerias de impresion en '+$py)
& $py -m pip install 'pystray==0.19.5' 'pywin32>=306,<312' 'python-escpos==3.1' 'requests==2.32.3'
if($LASTEXITCODE -ne 0){Write-Host 'No se completo la instalacion' -ForegroundColor Red;exit 1}
Write-Host 'Dependencias instaladas. Volve a abrir San Martin POS.' -ForegroundColor Green
