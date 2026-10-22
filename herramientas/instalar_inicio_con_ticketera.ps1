$ErrorActionPreference = 'Stop'
try {
    $base = Split-Path -Parent $PSScriptRoot
    if (-not (Test-Path -LiteralPath (Join-Path $base 'ticketera.py') -PathType Leaf)) { throw 'No encuentro ticketera.py. Copia este paquete dentro de la carpeta SisteMaSM, junto a ticketera.py.' }
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'abrir_san_martin_y_ticketera.ps1'))) { throw 'Falta el archivo de inicio.' }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not (Test-Path -LiteralPath $desktop -PathType Container)) { throw 'No encuentro el Escritorio.' }
    $psexe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psexe -PathType Leaf)) { throw 'No se encontro PowerShell.' }
    $args = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + (Join-Path $PSScriptRoot 'abrir_san_martin_y_ticketera.ps1') + '"'
    $shell = New-Object -ComObject WScript.Shell
    $provisional = Join-Path $desktop 'San Martin POS - nuevo.lnk'
    $final = Join-Path $desktop 'San Martin POS.lnk'
    $shortcut = $shell.CreateShortcut($provisional)
    $shortcut.TargetPath = $psexe
    $shortcut.Arguments = $args
    $shortcut.WorkingDirectory = $base
    $icon = Join-Path $PSScriptRoot 'san_martin.ico'
    if (Test-Path -LiteralPath $icon) { $shortcut.IconLocation = $icon + ',0' }
    $shortcut.Description = 'San Martin - panel central y ticketera de la PC'
    $shortcut.Save()
    $check = $shell.CreateShortcut($provisional)
    if (-not (Test-Path -LiteralPath $check.TargetPath) -or $check.Arguments -notlike '*abrir_san_martin_y_ticketera.ps1*') { throw 'El acceso directo no paso la verificacion.' }
    if (Test-Path -LiteralPath $final) {
       $backup = Join-Path $desktop ('San Martin POS - anterior '+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.lnk')
       Move-Item -LiteralPath $final -Destination $backup -ErrorAction Stop
       Write-Host ('Acceso anterior preservado: '+$backup)
    }
    Move-Item -LiteralPath $provisional -Destination $final -ErrorAction Stop
    Write-Host 'ACCESO INSTALADO. Un doble clic abre la nube e intenta iniciar la ticketera.' -ForegroundColor Green
    Write-Host 'Si la ticketera falla, veras un aviso. Los datos y Render no se modificaron.'
    exit 0
} catch {
    Write-Host ('ERROR: '+$_.Exception.Message) -ForegroundColor Red
    exit 1
}
