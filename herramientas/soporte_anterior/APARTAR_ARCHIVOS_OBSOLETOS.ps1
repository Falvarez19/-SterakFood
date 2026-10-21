# San Martin POS - limpieza conservadora y reversible.
$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Test-Path -LiteralPath (Join-Path $raiz 'manage.py') -PathType Leaf)) {
    Write-Host 'ERROR: Ejecuta esta herramienta junto a manage.py.' -ForegroundColor Red
    exit 1
}
$respaldoPadre = Split-Path -Parent $raiz
$marca = Get-Date -Format 'yyyyMMdd_HHmmss'
$destino = Join-Path $respaldoPadre ("SisteMaSM_archivos_apartados_" + $marca)
# NUNCA mover: .git, .venv_local, datos_locales, db.sqlite3, staticfiles, imágenes ni backups.
$archivos = @(
    'views.py', 'models.py', 'urls.py', 'admin.py', 'exit',
    'iniciar_ticketera.bat', 'QUITAR_TESTS_ANTERIORES.bat',
    'LEEME_PRIMERO_v138.txt', 'LEEME_PASOS_RED_LOCAL.txt',
    'pedidos/tests.py', 'pedidos/tests_arca_homologacion.py',
    'pedidos/tests_arca_lectura_segura.py',
    'pedidos/tests_pedidos_manuales_v136.py',
    'pedidos/tests_separacion_salon.py',
    'pedidos/management/commands/probar_arca_dtmax.py',
    'pedidos/management/commands/probar_arca_homologacion.py'
)
Write-Host 'SAN MARTIN - LIMPIEZA REVERSIBLE' -ForegroundColor Cyan
Write-Host 'Carpeta del proyecto:' $raiz
Write-Host 'Los archivos no se borran, se mueven a una carpeta hermana.'
$migrados = 0
foreach ($rel in $archivos) {
    $origen = Join-Path $raiz $rel
    if (Test-Path -LiteralPath $origen -PathType Leaf) {
        $objetivo = Join-Path $destino $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $objetivo) | Out-Null
        Move-Item -LiteralPath $origen -Destination $objetivo -ErrorAction Stop
        Write-Host ('Apartado: ' + $rel)
        $migrados++
    }
}
if ($migrados -eq 0) {
    Write-Host 'Nada que apartar: ya estaba limpio.' -ForegroundColor Green
} else {
    Write-Host ("Archivos apartados: $migrados") -ForegroundColor Green
    Write-Host ('RESGUARDO (NO BORRAR): ' + $destino) -ForegroundColor Yellow
}
Write-Host 'Conservados: Git, base de datos, catálogo, claves locales, estáticos e imágenes.'
Write-Host 'No se ejecutó git push ni se conectó con Render.'
