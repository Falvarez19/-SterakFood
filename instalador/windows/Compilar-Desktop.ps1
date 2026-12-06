param(
    [Parameter(Mandatory)][string]$NombreNegocio,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9][a-z0-9-]{0,63}$')][string]$IdNegocio,
    [string]$LogoNegocio,
    [switch]$MesasCompartidas,
    [switch]$FoodtruckOffline,
    [uri]$CajaFoodtruckUrl,
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Compilador,
    [Parameter(Mandatory)][string]$Salida,
    [Parameter(Mandatory)][version]$Version
)

$ErrorActionPreference = 'Stop'
if ($FoodtruckOffline -and ($MesasCompartidas -or !$CajaFoodtruckUrl)) {
    throw 'La caja offline del Foodtruck requiere el acceso web y usa un perfil sin mesas compartidas.'
}
$NombreNegocio = $NombreNegocio.Trim()
if ($NombreNegocio -notmatch '^[\p{L}\p{N}][\p{L}\p{M}\p{N} .&''()\-]{0,89}$') {
    throw 'El nombre del negocio incluye caracteres no admitidos por el instalador.'
}

$archivo = $NombreNegocio.Normalize([Text.NormalizationForm]::FormD) -replace '\p{M}', ''
$archivo = ($archivo -replace '[^a-zA-Z0-9]+', '-').Trim('-')
if (!$archivo) {
    $archivo = 'Negocio'
}
$archivo += '-Desktop-Setup-x64'

$payloadPath = (Resolve-Path -LiteralPath $Payload).Path
$app = Join-Path $payloadPath 'app'
$modoFoodtruck = Join-Path $app 'DESKTOP_FOODTRUCK_OFFLINE'
if ($FoodtruckOffline) {
    Set-Content -LiteralPath $modoFoodtruck -Value '1' -Encoding Ascii
} elseif (Test-Path -LiteralPath $modoFoodtruck) {
    Remove-Item -LiteralPath $modoFoodtruck
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'desktop_instalado.pyw') -Destination $app
$accesoFoodtruck = Join-Path $app 'Caja Foodtruck.url'
if ($CajaFoodtruckUrl) {
    if (!$CajaFoodtruckUrl.IsAbsoluteUri -or $CajaFoodtruckUrl.Scheme -ne 'https' -or $CajaFoodtruckUrl.UserInfo) {
        throw 'La URL de Caja Foodtruck debe ser HTTPS y sin credenciales.'
    }
    Set-Content -LiteralPath $accesoFoodtruck -Value @('[InternetShortcut]', "URL=$($CajaFoodtruckUrl.AbsoluteUri)") -Encoding Ascii
} elseif (Test-Path -LiteralPath $accesoFoodtruck) {
    Remove-Item -LiteralPath $accesoFoodtruck
}
Set-Content -LiteralPath (Join-Path $app 'DESKTOP_NAME') -Value $NombreNegocio -Encoding UTF8
Set-Content -LiteralPath (Join-Path $app 'DESKTOP_VERSION') -Value $Version -Encoding Ascii
Set-Content -LiteralPath (Join-Path $app 'DESKTOP_APP_ID') -Value "SterakFoodDesktop.$IdNegocio" -Encoding Ascii
$mesasInstaladas = Join-Path $app 'DESKTOP_MESAS_COMPARTIDAS'
if ($MesasCompartidas) {
    Set-Content -LiteralPath $mesasInstaladas -Value '1' -Encoding Ascii
} elseif (Test-Path -LiteralPath $mesasInstaladas) {
    Remove-Item -LiteralPath $mesasInstaladas
}
$logoInstalado = Join-Path $app 'DESKTOP_LOGO.png'
$iconoInstalado = Join-Path $app 'DESKTOP_ICON.ico'
if ($LogoNegocio) {
    $logo = (Resolve-Path -LiteralPath $LogoNegocio).Path
    Copy-Item -LiteralPath $logo -Destination $logoInstalado
    $python = Join-Path $payloadPath 'runtime\python.exe'
    & $python (Join-Path $PSScriptRoot 'crear_icono.py') $logo $iconoInstalado
    if ($LASTEXITCODE -ne 0) {
        throw 'No se pudo crear el icono de Windows a partir del logo.'
    }
} else {
    foreach ($asset in @($logoInstalado, $iconoInstalado)) {
        if (Test-Path -LiteralPath $asset) {
            Remove-Item -LiteralPath $asset
        }
    }
}
$outputPath = (New-Item -ItemType Directory -Path $Salida -Force).FullName
$iss = Join-Path $PSScriptRoot 'desktop.iss'
& $Compilador /Q "/DPayloadDir=$payloadPath" "/DOutputFolder=$outputPath" "/DVersion=$Version" "/DBusinessName=$NombreNegocio" "/DInstallerName=$archivo" "/DBusinessId=$IdNegocio" $iss
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup termino con codigo $LASTEXITCODE."
}
Get-Item -LiteralPath (Join-Path $outputPath "$archivo.exe")
