$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$oldBat = Join-Path $project 'iniciar_ticketera.bat'
$oldPy = Join-Path $project 'ticketera.py'
$app = Join-Path $env:LOCALAPPDATA 'SanMartinPOS\WebTicketera'
$backup = Join-Path $app 'Respaldos'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$main = Join-Path $desktop 'San Martin POS.lnk'
$urlOld = Join-Path $desktop 'San Martin POS.url'
$launchSource = Join-Path $PSScriptRoot 'abrir_web_y_ticketera.ps1'
$iconSource = Join-Path $PSScriptRoot 'san_martin.ico'
try {
  Write-Host ('Carpeta del proyecto: ' + $project)
  if (-not (Test-Path -LiteralPath (Join-Path $project 'manage.py') -PathType Leaf)) {
    throw 'Copia este instalador y la carpeta herramientas DENTRO de SisteMaSM, junto a manage.py.'
  }
  if (-not (Test-Path -LiteralPath $oldBat -PathType Leaf)) {
    throw 'No encontre iniciar_ticketera.bat en la carpeta principal. No se modifico el icono.'
  }
  if (-not (Test-Path -LiteralPath $oldPy -PathType Leaf)) {
    throw 'No encontre ticketera.py junto al BAT. No se modifico el icono.'
  }
  if ((Get-Content -LiteralPath $oldBat -Raw) -notmatch 'ticketera[.]py') {
    throw 'El BAT no parece abrir ticketera.py. No se modifico el icono.'
  }
  $psExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
  if (-not (Test-Path -LiteralPath $psExe -PathType Leaf)) {
    throw 'No se encontro PowerShell de Windows.'
  }
  New-Item -ItemType Directory -Path $app,$backup -Force | Out-Null
  Copy-Item -LiteralPath $launchSource -Destination (Join-Path $app 'abrir_web_y_ticketera.ps1') -Force
  if (Test-Path -LiteralPath $iconSource -PathType Leaf) {
    Copy-Item -LiteralPath $iconSource -Destination (Join-Path $app 'san_martin.ico') -Force
  }
  # Guardar ubicacion; no copia, modifica ni sustituye la ticketera que funciona.
  Set-Content -LiteralPath (Join-Path $app 'ruta_ticketera.txt') -Value $oldBat -Encoding UTF8
  $shell = New-Object -ComObject WScript.Shell
  $staged = Join-Path $app 'San Martin POS - nuevo.lnk'
  $sc = $shell.CreateShortcut($staged)
  $sc.TargetPath = $psExe
  $sc.Arguments = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + (Join-Path $app 'abrir_web_y_ticketera.ps1') + '"'
  $sc.WorkingDirectory = $project
  $icon = Join-Path $app 'san_martin.ico'
  if (Test-Path -LiteralPath $icon -PathType Leaf) { $sc.IconLocation = $icon + ',0' }
  $sc.Description = 'San Martin: Salon online + ticketera funcional'
  $sc.Save()
  $verify = $shell.CreateShortcut($staged)
  if ($verify.TargetPath -ne $psExe -or $verify.Arguments -notmatch 'abrir_web_y_ticketera') {
    throw 'No se pudo verificar el acceso nuevo. El acceso anterior sigue intacto.'
  }
  $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
  $lastBackup = $null
  if (Test-Path -LiteralPath $main -PathType Leaf) {
    $lastBackup = Join-Path $backup ('San Martin POS anterior ' + $stamp + '.lnk')
    Copy-Item -LiteralPath $main -Destination $lastBackup -ErrorAction Stop
    Write-Host ('Respaldo del acceso anterior: ' + $lastBackup)
  }
  try {
    Copy-Item -LiteralPath $staged -Destination $main -Force -ErrorAction Stop
    if (Test-Path -LiteralPath $urlOld -PathType Leaf) {
      Copy-Item -LiteralPath $urlOld -Destination (Join-Path $backup ('San Martin POS url anterior ' + $stamp + '.url')) -ErrorAction Stop
      Remove-Item -LiteralPath $urlOld -ErrorAction Stop
    }
  } catch {
    if ($lastBackup -and (Test-Path -LiteralPath $lastBackup)) {
      Copy-Item -LiteralPath $lastBackup -Destination $main -Force
    }
    throw
  }
  Write-Host ''
  Write-Host 'ACCESO CONFIGURADO CORRECTAMENTE.' -ForegroundColor Green
  Write-Host 'Icono: San Martin POS (escritorio)'
  Write-Host 'Abre: https://buffetclubsm.com.ar/salon/'
  Write-Host ('Usa ticketera existente: ' + $oldBat)
  Write-Host 'No se ha abierto la ticketera ni enviado tickets durante la instalacion.'
  Write-Host 'No se tocaron bases, POS offline, Python ni Render.'
  exit 0
} catch {
  Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
  exit 1
}
