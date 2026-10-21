$ErrorActionPreference = "Stop"
$base = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath (Join-Path $base 'manage.py'))) {
    throw 'Esta herramienta debe quedar dentro de SisteMaSM\herramientas'
}
if (-not (Test-Path -LiteralPath (Join-Path $base '.venv_pos_esta_pc\Scripts\python.exe'))) {
    throw 'No se encuentra el entorno activo .venv_pos_esta_pc; no se movera nada.'
}
$old = @(Get-ChildItem -LiteralPath $base -Force -Directory |
    Where-Object { $_.Name -like '.venv_pos_copia_anterior_*' })
Write-Host ''
Write-Host 'SAN MARTIN - LIMPIEZA REVERSIBLE DE ENTORNOS VIEJOS'
Write-Host 'No se modifican bases, Git, codigo, catalogo ni el entorno activo.'
Write-Host "Copias antiguas encontradas: $($old.Count)"
if ($old.Count -eq 0) { Write-Host 'No hay nada que apartar.'; exit 0 }
$old | ForEach-Object { Write-Host ("  - " + $_.Name) }
Write-Host ''
Write-Host 'CERRA el POS, ticketera y cualquier ventana Python antes de continuar.'
$answer = Read-Host 'Para moverlas a una carpeta hermana, escribi APARTAR'
if ($answer -cne 'APARTAR') { Write-Host 'Cancelado. No se modifico nada.'; exit 0 }
$parent = Split-Path -Parent $base
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$dest = Join-Path $parent ("SisteMaSM_COPIAS_PYTHON_APARTADAS_" + $stamp)
New-Item -ItemType Directory -Path $dest -ErrorAction Stop | Out-Null
$ok = 0
foreach ($item in $old) {
  try {
    Move-Item -LiteralPath $item.FullName -Destination $dest -ErrorAction Stop
    Write-Host ("Apartada: " + $item.Name)
    $ok++
  } catch {
    Write-Warning ("No se pudo mover " + $item.Name + ": " + $_.Exception.Message)
  }
}
Write-Host ("Carpetas apartadas: " + $ok + " de " + $old.Count)
Write-Host ("Ubicacion recuperable: " + $dest)
Write-Host 'El entorno .venv_pos_esta_pc, .venv_local y datos_locales NO se tocaron.'
