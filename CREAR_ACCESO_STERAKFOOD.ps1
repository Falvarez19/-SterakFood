$ErrorActionPreference='Stop'
$root=$PSScriptRoot
if (!(Test-Path -LiteralPath (Join-Path $root 'desktop6c\sterakfood_app.pyw'))) { throw 'Primero aplicar R17.' }
$python=$null
foreach ($dir in @('.venv','venv','.venv_local')) {
    $candidate=Join-Path $root "$dir\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidate) { & $candidate -c 'import django, requests, webview, waitress, win32job' 2>$null; if ($LASTEXITCODE -eq 0) {$python=$candidate;break} }
}
if (!$python) {
    $python = (& python -c 'import django, requests, webview, waitress, win32job, sys; print(sys.executable)' | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0 -or !$python) { throw 'No se encontro Python con los requisitos Windows de SterakFood.' }
}
$pythonw=Join-Path (Split-Path -Parent $python) 'pythonw.exe'
if (!(Test-Path -LiteralPath $pythonw)) {throw 'No existe pythonw.exe'}
$desktop=[Environment]::GetFolderPath('DesktopDirectory')
$ws=New-Object -ComObject WScript.Shell
$link=$ws.CreateShortcut((Join-Path $desktop 'SterakFood Desktop.lnk'))
$link.TargetPath=$pythonw
$link.Arguments='"'+(Join-Path $root 'desktop6c\sterakfood_app.pyw')+'"'
$link.WorkingDirectory=$root
$link.Description='SterakFood Desktop - ventana propia'
$link.Save()
Write-Host 'Acceso directo creado. Cerrar la instancia anterior antes de abrirlo.'
