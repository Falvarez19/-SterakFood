$ErrorActionPreference = 'Stop'
$base = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$files = @(
  'APARTAR_ARCHIVOS_OBSOLETOS.bat',
  'APARTAR_ARCHIVOS_OBSOLETOS.ps1',
  'AUTORIZAR_POS_EN_RED_PRIVADA.bat',
  'CREAR_CATALOGO_DESDE_BACKUP.bat',
  'IMPORTAR_CATALOGO_LOCAL.bat',
  'INICIAR_POS_LOCAL.bat',
  'INICIAR_TICKETERA_LOCAL.bat',
  'PREPARAR_POS_LOCAL.bat',
  'QUITAR_ACCESO_POS_RED.bat',
  'QUITAR_TESTS_ANTERIORES.bat',
  'crear_catalogo_desde_backup.py',
  'crear_clave_local.py',
  'verificar_y_finalizar_catalogo_pos.py'
)
$count = 0
foreach ($f in $files) {
  $path = Join-Path $base $f
  if (Test-Path -LiteralPath $path -PathType Leaf) {
    $item = Get-Item -LiteralPath $path -Force
    if (-not ($item.Attributes -band [System.IO.FileAttributes]::Hidden)) {
      $item.Attributes = $item.Attributes -bor [System.IO.FileAttributes]::Hidden
      $count++
    }
  }
}
Write-Host "ARCHIVOS DE MANTENIMIENTO OCULTADOS: $count"
Write-Host 'NO se movio ni borro ningun archivo. El sistema conserva todas las herramientas.'
Write-Host 'Para deshacerlo, ejecuta herramientas\MOSTRAR_ARCHIVOS_TECNICOS.bat.'
