# Create the daily desktop shortcut, only after checks in the unified installer.
# Uses WScript.Shell for a normal .lnk file; preserves existing link if creation fails.
$ErrorActionPreference = 'Stop'
try {
    $base = Split-Path -Parent $PSScriptRoot
    $targetScript = Join-Path $PSScriptRoot 'iniciar_pos_unificado.ps1'
    $ps = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (!(Test-Path -LiteralPath $targetScript -PathType Leaf)) { throw 'Falta el lanzador principal.' }
    if (!(Test-Path -LiteralPath $ps -PathType Leaf)) { throw 'No encontre Windows PowerShell.' }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (!$desktop) { throw 'No pude localizar el escritorio.' }
    $appdir = Join-Path $env:LOCALAPPDATA 'SanMartinPOS'
    $backup = Join-Path $appdir 'Respaldos'
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    $principal = Join-Path $desktop 'San Martin POS.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $temp = Join-Path $appdir 'san_martin_pos_nuevo_temporal.lnk'
    $sc = $shell.CreateShortcut($temp)
    $sc.TargetPath = $ps
    $sc.Arguments = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $targetScript + '"'
    $sc.WorkingDirectory = $base
    $ico = Join-Path $PSScriptRoot 'san_martin.ico'
    if (Test-Path -LiteralPath $ico) { $sc.IconLocation = $ico + ',0' }
    $sc.Description = 'San Martin POS - abrir mesas y sincronizar cuando haya internet'
    $sc.Save()
    if (!(Test-Path -LiteralPath $temp -PathType Leaf)) { throw 'No se creo el acceso temporal.' }
    $created = $shell.CreateShortcut($temp)
    if ($created.Arguments -notmatch 'iniciar_pos_unificado[.]ps1') { throw 'El acceso temporal no es valido.' }
    $backupFile = $null
    if (Test-Path -LiteralPath $principal -PathType Leaf) {
        $backupFile = Join-Path $backup ('San Martin POS anterior ' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.lnk')
        Copy-Item -LiteralPath $principal -Destination $backupFile -ErrorAction Stop
        Write-Host ('Acceso anterior respaldado: ' + $backupFile)
    }
    try { Copy-Item -LiteralPath $temp -Destination $principal -Force -ErrorAction Stop }
    catch {
        if ($backupFile) { Copy-Item -LiteralPath $backupFile -Destination $principal -Force -ErrorAction SilentlyContinue }
        throw
    }
    Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
    Write-Host ('Acceso unico de escritorio creado: ' + $principal) -ForegroundColor Green
    exit 0
} catch {
    Write-Host ('ERROR creando acceso: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
