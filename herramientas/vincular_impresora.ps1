# San Martín: emparejamiento de la impresora local con el panel web.
# Solo almacena token recibido del administrador, no instala drivers ni toca pedidos.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
try {
    $proyecto = Split-Path -Parent $PSScriptRoot
    $destino = Join-Path $proyecto 'datos_locales'
    $seleccion = New-Object System.Windows.Forms.OpenFileDialog
    $seleccion.Title = 'Elegí la clave de impresoras descargada desde el panel San Martín'
    $seleccion.Filter = 'Archivo de vinculación JSON (*.json)|*.json'
    $seleccion.CheckFileExists = $true
    if ($seleccion.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { exit 0 }
    $contenido = [System.IO.File]::ReadAllText($seleccion.FileName)
    $config = $contenido | ConvertFrom-Json
    if (-not $config.servidor -or -not $config.token -or ([string]$config.token).Length -lt 32) {
        throw 'El archivo no contiene una URL y una clave válida. Descargalo desde Configuración > Impresoras.'
    }
    $uri = [Uri]$config.servidor
    if ($uri.Scheme -ne 'https') { throw 'El archivo debe apuntar a un servidor HTTPS.' }
    [System.IO.Directory]::CreateDirectory($destino) | Out-Null
    $archivoDestino = Join-Path $destino 'impresoras_config.json'
    $jsonFinal = @{servidor=$config.servidor;token=$config.token} | ConvertTo-Json -Compress
    $sinBOM = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($archivoDestino,$jsonFinal,$sinBOM)
    [System.Windows.Forms.MessageBox]::Show('Vinculación guardada. Reiniciá la ticketera UNA sola vez para que lea los datos. No compartas el archivo de clave.','San Martín - Impresoras') | Out-Null
} catch {
    [System.Windows.Forms.MessageBox]::Show('No se pudo vincular la ticketera: ' + $_.Exception.Message,'San Martín - Error') | Out-Null
    exit 1
}
