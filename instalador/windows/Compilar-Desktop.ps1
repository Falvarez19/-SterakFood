param(
    [Parameter(Mandatory)][string]$NombreNegocio,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9][a-z0-9-]{0,63}$')][string]$IdNegocio,
    [string]$LogoNegocio,
    [switch]$MesasCompartidas,
    [switch]$FoodtruckOffline,
    [ValidatePattern('^[a-z0-9][a-z0-9_-]{0,49}$')][string]$MostradorOffline,
    [uri]$CajaFoodtruckUrl,
    [string]$DirectorioSterakManage,
    [uri]$OrigenSterakManage,
    [ValidatePattern('^[a-z0-9][a-z0-9-]{0,63}$')][string]$ProductoSterakManage,
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$')][string]$RevisionBaseActualizaciones,
    [string]$ClavePublicaActualizaciones,
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Compilador,
    [Parameter(Mandatory)][string]$Salida,
    [Parameter(Mandatory)][version]$Version
)

$ErrorActionPreference = 'Stop'
if ($FoodtruckOffline -and !$MostradorOffline) {
    $MostradorOffline = 'foodtruck'
}
if ($MostradorOffline -and ($MostradorOffline -eq 'menu' -or $MesasCompartidas)) {
    throw 'La caja de mostrador usa un perfil sin mesas compartidas. Usá Salón para el mostrador principal.'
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
$logoProyecto = Join-Path $app 'static/sterak_site/logo.png'
if ($LogoNegocio) {
    $logo = (Resolve-Path -LiteralPath $LogoNegocio).Path
} elseif (Test-Path -LiteralPath $logoProyecto -PathType Leaf) {
    $logo = $logoProyecto
} else {
    $logo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'logo-negocio.png')).Path
}
$modoFoodtruck = Join-Path $app 'DESKTOP_FOODTRUCK_OFFLINE'
$slugMostrador = Join-Path $app 'DESKTOP_MOSTRADOR_SLUG'
if ($MostradorOffline) {
    Set-Content -LiteralPath $modoFoodtruck -Value '1' -Encoding Ascii
    Set-Content -LiteralPath $slugMostrador -Value $MostradorOffline -Encoding Ascii
} else {
    foreach ($marcador in @($modoFoodtruck, $slugMostrador)) {
        if (Test-Path -LiteralPath $marcador) { Remove-Item -LiteralPath $marcador }
    }
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'desktop_instalado.pyw') -Destination $app
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'activacion_windows.py') -Destination $app
$actualizador = Join-Path $PSScriptRoot '../../desktop6c/actualizaciones.py'
Copy-Item -LiteralPath $actualizador -Destination (Join-Path $app 'desktop6c/actualizaciones.py')
$canalInstalado = Join-Path $app 'DESKTOP_UPDATE_CONFIG.json'
$publicaInstalada = Join-Path $app 'DESKTOP_UPDATE_PUBLIC.pem'
$modulosAgente = @('sterak_agent.py', 'sterak_artifact.py', 'sterak_update_package.py')
if ($DirectorioSterakManage -or $OrigenSterakManage -or $ProductoSterakManage -or $RevisionBaseActualizaciones -or $ClavePublicaActualizaciones) {
    if (!$DirectorioSterakManage -or !$OrigenSterakManage -or !$ProductoSterakManage -or !$RevisionBaseActualizaciones -or !$ClavePublicaActualizaciones) {
        throw 'Indicá el checkout revisado, origen, producto, revisión SQLite y clave pública de SterakManage.'
    }
    if (!$OrigenSterakManage.IsAbsoluteUri -or $OrigenSterakManage.Scheme -ne 'https' -or
        $OrigenSterakManage.UserInfo -or $OrigenSterakManage.Query -or $OrigenSterakManage.Fragment -or $OrigenSterakManage.AbsolutePath -ne '/') {
        throw 'Indicá solo el origen HTTPS de SterakManage.'
    }
    $clave = (Resolve-Path -LiteralPath $ClavePublicaActualizaciones).Path
    $clavePublicaPem = Get-Content -LiteralPath $clave -Raw
    if ($clavePublicaPem -notmatch '\A-----BEGIN PUBLIC KEY-----\r?\n[A-Za-z0-9+/=]+\r?\n-----END PUBLIC KEY-----\s*\z') {
        throw 'Seleccioná únicamente la clave pública PEM del firmante autorizado.'
    }
    $repo = (Resolve-Path -LiteralPath $DirectorioSterakManage).Path
    $zipAgente = Join-Path ([IO.Path]::GetTempPath()) ('agente-sterak-' + [guid]::NewGuid().ToString('N') + '.zip')
    try {
        & git -C $repo archive --format=zip "--output=$zipAgente" HEAD -- @modulosAgente
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo empaquetar el agente de SterakManage.' }
        Expand-Archive -LiteralPath $zipAgente -DestinationPath $app -Force
    } finally {
        if (Test-Path -LiteralPath $zipAgente) { Remove-Item -LiteralPath $zipAgente }
    }
    Copy-Item -LiteralPath $clave -Destination $publicaInstalada
    @{
        origen = $OrigenSterakManage.GetLeftPart([UriPartial]::Authority)
        producto = $ProductoSterakManage
        revision_base = $RevisionBaseActualizaciones
    } | ConvertTo-Json -Compress | Set-Content -LiteralPath $canalInstalado -Encoding Ascii
} else {
    $archivosAgente = @($canalInstalado, $publicaInstalada) + @($modulosAgente | ForEach-Object { Join-Path $app $_ })
    foreach ($archivoAgente in $archivosAgente) {
        if (Test-Path -LiteralPath $archivoAgente) { Remove-Item -LiteralPath $archivoAgente }
    }
}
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
if ($logo -ne $logoInstalado) {
    Copy-Item -LiteralPath $logo -Destination $logoInstalado -Force
}
$python = Join-Path $payloadPath 'runtime\python.exe'
& $python (Join-Path $PSScriptRoot 'crear_icono.py') $logoInstalado $iconoInstalado
if ($LASTEXITCODE -ne 0) {
    throw 'No se pudo crear el icono de Windows a partir del logo.'
}
$outputPath = (New-Item -ItemType Directory -Path $Salida -Force).FullName
$iss = Join-Path $PSScriptRoot 'desktop.iss'
& $Compilador /Q "/DPayloadDir=$payloadPath" "/DOutputFolder=$outputPath" "/DVersion=$Version" "/DBusinessName=$NombreNegocio" "/DInstallerName=$archivo" "/DBusinessId=$IdNegocio" $iss
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup termino con codigo $LASTEXITCODE."
}
Get-Item -LiteralPath (Join-Path $outputPath "$archivo.exe")
