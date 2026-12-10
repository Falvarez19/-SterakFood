param(
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Compilador,
    [Parameter(Mandatory)][string]$Salida,
    [Parameter(Mandatory)][version]$Version,
    [Parameter(Mandatory)][string]$Perfiles,
    [ValidatePattern('^[a-z0-9][a-z0-9-]{0,63}$')][string]$IdInstalador = 'sterakfood',
    [ValidatePattern('^[\p{L}\p{N}][\p{L}\p{M}\p{N} .&''()\-]{0,89}$')][string]$NombreInstalador = 'SterakFood',
    [string]$LogoNegocio,
    [string]$DirectorioSterakManage,
    [uri]$OrigenSterakManage,
    [string]$ProductoSterakManage,
    [string]$RevisionBaseActualizaciones,
    [string]$ClavePublicaActualizaciones
)

$ErrorActionPreference = 'Stop'
$perfilesLocal = Get-Content -LiteralPath $Perfiles -Encoding UTF8 -Raw | ConvertFrom-Json
if ($perfilesLocal.Count -lt 1 -or $perfilesLocal.Count -gt 30) {
    throw 'Configurá de 1 a 30 perfiles de caja.'
}
$ids = @{}
foreach ($perfil in $perfilesLocal) {
    if ($perfil.id -cnotmatch '^[a-z0-9][a-z0-9-]{0,63}$' -or $ids.ContainsKey($perfil.id) -or
        $perfil.nombre -notmatch '^[\p{L}\p{N}][\p{L}\p{M}\p{N} .&''()\-]{0,89}$' -or
        ($perfil.mostrador -and $perfil.mostrador -cnotmatch '^[a-z0-9][a-z0-9_-]{0,49}$') -or
        ($perfil.mesas_compartidas -and $perfil.mostrador)) {
        throw 'Cada perfil requiere un identificador único, un nombre válido y un modo de caja.'
    }
    $ids[$perfil.id] = $true
}
$destino = (New-Item -ItemType Directory -Path $Salida -Force).FullName
$trabajo = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('sf-' + [guid]::NewGuid().ToString('N').Substring(0, 10)))).FullName
$componentes = (New-Item -ItemType Directory -Path (Join-Path $trabajo 'exes')).FullName
$copia = (New-Item -ItemType Directory -Path (Join-Path $trabajo 'payload')).FullName
$origen = (Resolve-Path -LiteralPath $Payload).Path
foreach ($carpeta in @('app', 'runtime')) {
    & robocopy (Join-Path $origen $carpeta) (Join-Path $copia $carpeta) /E /XD __pycache__ /XF '*.pyc' /NFL /NDL /NJH /NJS /NP /R:1 /W:1
    if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar $carpeta. Código $LASTEXITCODE." }
}
Set-Content -LiteralPath (Join-Path $copia 'app/DESKTOP_ENVIO_AUTOMATICO') -Value '1' -Encoding Ascii
$datos = @{
    Payload = $copia
    Compilador = (Resolve-Path -LiteralPath $Compilador).Path
    Version = $Version
    LogoNegocio = $LogoNegocio
}
foreach ($opcion in @('DirectorioSterakManage','OrigenSterakManage','ProductoSterakManage',
                      'RevisionBaseActualizaciones','ClavePublicaActualizaciones')) {
    $valor = Get-Variable -Name $opcion -ValueOnly
    if ($valor) { $datos[$opcion] = $valor }
}
$archivos = [Collections.Generic.List[string]]::new()
$opciones = [Collections.Generic.List[string]]::new()
$casos = [Collections.Generic.List[string]]::new()
$directorios = [Collections.Generic.List[string]]::new()
$compilar = Join-Path $PSScriptRoot 'Compilar-Desktop.ps1'
$edicion = (New-Item -ItemType Directory -Path (Join-Path $destino "artefactos/$Version") -Force).FullName
for ($i = 0; $i -lt $perfilesLocal.Count; $i++) {
    $perfil = $perfilesLocal[$i]
    $opcionesPerfil = @{
        NombreNegocio = $perfil.nombre
        IdNegocio = $perfil.id
        MesasCompartidas = [bool]$perfil.mesas_compartidas
        Salida = Join-Path $trabajo "perfil-$i"
    }
    if ($perfil.mostrador) { $opcionesPerfil.MostradorOffline = $perfil.mostrador }
    if ($perfil.url_web) { $opcionesPerfil.CajaFoodtruckUrl = $perfil.url_web }
    $executable = & $compilar @datos @opcionesPerfil | Where-Object { $_ -is [IO.FileInfo] } | Select-Object -Last 1
    if (!$executable) { throw "Falta el instalador de $($perfil.id)." }
    $nombreExe = "perfil-$i.exe"
    Copy-Item -LiteralPath $executable.FullName -Destination (Join-Path $componentes $nombreExe)
    Copy-Item -LiteralPath $executable.FullName -Destination (Join-Path $edicion "$($perfil.id).exe")
    $nombrePascal = $perfil.nombre.Replace("'", "''")
    $opciones.Add("  Page.Add('$nombrePascal');")
    $casos.Add(("    {0}: Result := '{1}';" -f $i, $nombreExe))
    $directorios.Add(("    {0}: Result := 'Desktop-{1}';" -f $i, $perfil.id))
    $archivos.Add(('Source: "{0}"; Flags: dontcopy' -f (Join-Path $componentes $nombreExe)))
}
$codificacion = [Text.UTF8Encoding]::new($true)
[IO.File]::WriteAllLines((Join-Path $componentes 'Archivos.iss'), $archivos, $codificacion)
[IO.File]::WriteAllLines((Join-Path $componentes 'Opciones.iss'), $opciones, $codificacion)
[IO.File]::WriteAllLines((Join-Path $componentes 'Casos.iss'), $casos, $codificacion)
[IO.File]::WriteAllLines((Join-Path $componentes 'Directorios.iss'), $directorios, $codificacion)
$icono = Join-Path $copia 'app/DESKTOP_ICON.ico'
if (Test-Path -LiteralPath $icono) { Copy-Item -LiteralPath $icono -Destination (Join-Path $componentes 'Desktop.ico') }
& $datos.Compilador /Q "/DChildDir=$componentes" "/DOutputFolder=$destino" "/DVersion=$Version" "/DBusinessId=$IdInstalador" "/DBusinessName=$NombreInstalador" (Join-Path $PSScriptRoot 'instalador-general.iss')
if ($LASTEXITCODE -ne 0) { throw "No se pudo compilar el instalador general. Código $LASTEXITCODE." }
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $destino "$IdInstalador-Instalador-General-x64-v$Version.exe")
