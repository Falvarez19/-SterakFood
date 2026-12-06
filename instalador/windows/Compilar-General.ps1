param(
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Compilador,
    [Parameter(Mandatory)][string]$Salida,
    [Parameter(Mandatory)][version]$Version,
    [Parameter(Mandatory)][uri]$CajaFoodtruckUrl
)

$ErrorActionPreference = 'Stop'
$destino = (New-Item -ItemType Directory -Path $Salida -Force).FullName
$trabajo = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('sm-' + [guid]::NewGuid().ToString('N').Substring(0, 12)))).FullName
$componentes = (New-Item -ItemType Directory -Path (Join-Path $trabajo 'componentes')).FullName
$copia = (New-Item -ItemType Directory -Path (Join-Path $trabajo 'payload')).FullName
$origen = (Resolve-Path -LiteralPath $Payload).Path
foreach ($carpeta in @('app', 'runtime')) {
    & robocopy (Join-Path $origen $carpeta) (Join-Path $copia $carpeta) /E /XD __pycache__ /XF '*.pyc' /NFL /NDL /NJH /NJS /NP /R:1 /W:1
    if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar $carpeta. Código $LASTEXITCODE." }
}

$datos = @{
    Payload = $copia
    Compilador = (Resolve-Path -LiteralPath $Compilador).Path
    Version = $Version
    LogoNegocio = (Resolve-Path (Join-Path $PSScriptRoot '../../pedidos/static/img/logo.png')).Path
    CajaFoodtruckUrl = $CajaFoodtruckUrl
}
$principal = Join-Path $trabajo 'salon'
$foodtruck = Join-Path $trabajo 'foodtruck'
$compilar = Join-Path $PSScriptRoot 'Compilar-Desktop.ps1'
& $compilar @datos -NombreNegocio 'Buffet Club San Martín' -IdNegocio 'buffet-club-san-martin' -MesasCompartidas -Salida $principal | Out-Null
& $compilar @datos -NombreNegocio 'Buffet Club San Martín Foodtruck' -IdNegocio 'buffet-club-san-martin-foodtruck' -FoodtruckOffline -Salida $foodtruck | Out-Null
Copy-Item -LiteralPath (Join-Path $principal 'Buffet-Club-San-Martin-Desktop-Setup-x64.exe') -Destination (Join-Path $componentes 'Buffet-Principal.exe')
Copy-Item -LiteralPath (Join-Path $foodtruck 'Buffet-Club-San-Martin-Foodtruck-Desktop-Setup-x64.exe') -Destination (Join-Path $componentes 'Buffet-Foodtruck.exe')
Copy-Item -LiteralPath (Join-Path $copia 'app/DESKTOP_ICON.ico') -Destination (Join-Path $componentes 'buffet-club-san-martin.ico')
& $datos.Compilador /Q "/DChildDir=$componentes" "/DOutputFolder=$destino" "/DVersion=$Version" (Join-Path $PSScriptRoot 'buffet-instalador-general.iss')
if ($LASTEXITCODE -ne 0) { throw "No se pudo compilar el instalador general. Código $LASTEXITCODE." }
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $destino "Buffet-Club-San-Martin-Instalador-General-x64-v$Version.exe")
