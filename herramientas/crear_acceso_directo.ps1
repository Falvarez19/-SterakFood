$ErrorActionPreference = 'Stop'
$base = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$exe = Join-Path $base '.venv_pos_esta_pc\Scripts\pythonw.exe'
$script = Join-Path $base 'herramientas\san_martin_lanzador.pyw'
$ico = Join-Path $base 'herramientas\san_martin.ico'
if (-not (Test-Path -LiteralPath $exe)) { throw 'No se encontro Python local. Inicia primero SAN_MARTIN_POS.bat en esta computadora.' }
if (-not (Test-Path -LiteralPath $script)) { throw 'Falta la interfaz grafica en herramientas.' }
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop) { throw 'No se encontro el Escritorio de Windows.' }
$link = Join-Path $desktop 'San Martin POS.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = $exe
$shortcut.Arguments = ('"' + $script + '"')
$shortcut.WorkingDirectory = $base
$shortcut.Description = 'Buffet San Martin - panel local automatico'
if (Test-Path -LiteralPath $ico) { $shortcut.IconLocation = ($ico + ',0') }
$shortcut.Save()
Write-Host ('ACCESO CREADO: ' + $link)
