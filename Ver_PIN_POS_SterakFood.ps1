# SterakFood POS - consultor de PIN local (solo lectura).
# Lee exclusivamente config.json del perfil del usuario que ejecuta la app.
# No solicita credenciales, no escribe archivos, no contacta servicios web.
$ErrorActionPreference = 'Stop'
try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    [System.Windows.Forms.Application]::EnableVisualStyles()
} catch {
    Write-Host 'Esta herramienta necesita Windows PowerShell con Windows Forms.'
    exit 1
}

$orange  = [System.Drawing.Color]::FromArgb(255, 112, 20)
$dark    = [System.Drawing.Color]::FromArgb(20, 21, 24)
$panel   = [System.Drawing.Color]::FromArgb(29, 31, 35)
$white   = [System.Drawing.Color]::FromArgb(245, 245, 245)
$muted   = [System.Drawing.Color]::FromArgb(171, 176, 186)
$border  = [System.Drawing.Color]::FromArgb(62, 64, 70)
$font    = New-Object System.Drawing.Font('Segoe UI', 10)
$fontSm  = New-Object System.Drawing.Font('Segoe UI', 9)
$fontBig = New-Object System.Drawing.Font('Segoe UI Semibold', 17)

$form = New-Object System.Windows.Forms.Form
$form.Text = 'SterakFood | Recuperar PIN POS'
$form.ClientSize = New-Object System.Drawing.Size(700, 429)
$form.MinimumSize = New-Object System.Drawing.Size(710, 468)
$form.MaximumSize = New-Object System.Drawing.Size(710, 468)
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.BackColor = $dark
$form.ForeColor = $white
$form.Font = $font
$form.MaximizeBox = $false
$form.FormBorderStyle = 'FixedDialog'

function Add-Label([string]$text, [int]$x, [int]$y, [int]$w, [int]$h, $color, $whichFont) {
    $label = New-Object System.Windows.Forms.Label
    $label.Text = $text
    $label.Location = New-Object System.Drawing.Point($x, $y)
    $label.Size = New-Object System.Drawing.Size($w, $h)
    $label.ForeColor = $color
    $label.BackColor = [System.Drawing.Color]::Transparent
    $label.Font = $whichFont
    $form.Controls.Add($label)
    return $label
}
function Add-Button([string]$text, [int]$x, [int]$y, [int]$w, [int]$h) {
    $button = New-Object System.Windows.Forms.Button
    $button.Text = $text
    $button.Location = New-Object System.Drawing.Point($x, $y)
    $button.Size = New-Object System.Drawing.Size($w, $h)
    $button.BackColor = $panel
    $button.ForeColor = $white
    $button.FlatStyle = 'Flat'
    $button.FlatAppearance.BorderColor = $border
    $button.UseVisualStyleBackColor = $false
    $button.Font = $fontSm
    $form.Controls.Add($button)
    return $button
}

$header = Add-Label 'STERAKFOOD  /  RECUPERAR PIN POS' 24 18 651 38 $orange $fontBig
$sub = Add-Label 'Elegí dónde usás el POS. Esta aplicación solo consulta; no cambia el PIN.' 26 59 650 25 $muted $fontSm

$desktopPanel = New-Object System.Windows.Forms.Panel
$desktopPanel.Location = New-Object System.Drawing.Point(22, 94)
$desktopPanel.Size = New-Object System.Drawing.Size(656, 160)
$desktopPanel.BackColor = $panel
$form.Controls.Add($desktopPanel)

$desktopTitle = Add-Label 'DESKTOP  |  PIN DE ESTA COMPUTADORA' 39 108 600 22 $white $font
$desktopInfo = Add-Label 'Lee el archivo local de configuración del usuario de Windows.' 39 132 590 19 $muted $fontSm

$combo = New-Object System.Windows.Forms.ComboBox
$combo.Location = New-Object System.Drawing.Point(39, 161)
$combo.Size = New-Object System.Drawing.Size(475, 29)
$combo.DropDownStyle = 'DropDownList'
$combo.BackColor = $dark
$combo.ForeColor = $white
$combo.FlatStyle = 'Flat'
$combo.Font = $fontSm
$form.Controls.Add($combo)

$reloadButton = Add-Button 'Actualizar' 528 159 126 30

$pinBox = New-Object System.Windows.Forms.TextBox
$pinBox.Location = New-Object System.Drawing.Point(39, 203)
$pinBox.Size = New-Object System.Drawing.Size(318, 28)
$pinBox.ReadOnly = $true
$pinBox.BackColor = $dark
$pinBox.ForeColor = $white
$pinBox.Font = $font
$pinBox.UseSystemPasswordChar = $true
$form.Controls.Add($pinBox)
$seeButton = Add-Button 'Mostrar PIN' 370 201 136 32
$seeButton.BackColor = $orange
$seeButton.ForeColor = $dark
$seeButton.FlatAppearance.BorderColor = $orange
$status = Add-Label '' 519 207 139 27 $muted $fontSm

$renderPanel = New-Object System.Windows.Forms.Panel
$renderPanel.Location = New-Object System.Drawing.Point(22, 268)
$renderPanel.Size = New-Object System.Drawing.Size(656, 112)
$renderPanel.BackColor = $panel
$form.Controls.Add($renderPanel)
$webTitle = Add-Label 'RENDER WEB  |  PIN DEL PANEL ONLINE' 39 280 611 22 $white $font
$webHelp = Add-Label 'Render > servicio SterakFood > Environment > PANEL_PIN > icono del ojo.' 39 304 610 22 $muted $fontSm
$webHelp2 = Add-Label 'Si no existe PANEL_PIN, comprobá DASHBOARD_PIN. No compartas el valor.' 39 327 610 22 $muted $fontSm
$openButton = Add-Button 'Abrir Render' 525 345 129 30

$foot = Add-Label 'No conecta con Neon. No modifica bases de datos, mesas, ventas ni credenciales.' 25 393 651 22 $muted $fontSm

$script:paths = @()
$script:loadedPin = ''
$script:hasPin = $false
function Clear-SelectedPin {
    $script:loadedPin = ''
    $script:hasPin = $false
    $pinBox.Text = ''
    $pinBox.UseSystemPasswordChar = $true
    $seeButton.Text = 'Mostrar PIN'
    $status.Text = ''
}
function Refresh-DesktopProfiles {
    Clear-SelectedPin
    $combo.Items.Clear()
    $script:paths = @()
    if (-not $env:LOCALAPPDATA) {
        $combo.Items.Add('No se encontró LOCALAPPDATA') | Out-Null
        $combo.SelectedIndex = 0
        return
    }
    $root = Join-Path $env:LOCALAPPDATA 'SterakFood\Desktop'
    if (-not (Test-Path -LiteralPath $root -PathType Container)) {
        $combo.Items.Add('Sin instalación Desktop en este usuario') | Out-Null
        $combo.SelectedIndex = 0
        return
    }
    $folders = @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
    foreach ($dir in $folders) {
        $config = Join-Path $dir.FullName 'config.json'
        if (Test-Path -LiteralPath $config -PathType Leaf) {
            $script:paths += $config
            $combo.Items.Add('Perfil ' + $dir.Name + '  (configurado)') | Out-Null
        }
    }
    if ($script:paths.Count -eq 0) {
        $combo.Items.Add('No hay config.json de Desktop en este usuario') | Out-Null
    }
    if ($combo.Items.Count -gt 0) { $combo.SelectedIndex = 0 }
}
function Read-LocalPin {
    Clear-SelectedPin
    $index = $combo.SelectedIndex
    if ($index -lt 0 -or $index -ge $script:paths.Count) {
        [System.Windows.Forms.MessageBox]::Show('No se encontró un PIN local en este perfil de Windows. Si necesitás el de la web, consultá PANEL_PIN en Render.', 'SterakFood', 'OK', 'Information') | Out-Null
        return
    }
    try {
        $config = Get-Content -LiteralPath $script:paths[$index] -Raw -Encoding UTF8 | ConvertFrom-Json
        $value = [string]$config.panel_pin
        if ([string]::IsNullOrWhiteSpace($value)) {
            [System.Windows.Forms.MessageBox]::Show('Esta instalación no tiene un panel_pin guardado en config.json.', 'SterakFood', 'OK', 'Information') | Out-Null
            return
        }
        $script:loadedPin = $value
        $script:hasPin = $true
        $pinBox.Text = $value
        $pinBox.UseSystemPasswordChar = $false
        $seeButton.Text = 'Ocultar PIN'
        $status.Text = 'PIN local'
    } catch {
        [System.Windows.Forms.MessageBox]::Show('No se pudo leer config.json de forma segura. Verificá que ejecutás la herramienta desde el mismo usuario de Windows que usa SterakFood.', 'SterakFood', 'OK', 'Warning') | Out-Null
    }
}

$combo.Add_SelectedIndexChanged({ Clear-SelectedPin })
$reloadButton.Add_Click({ Refresh-DesktopProfiles })
$seeButton.Add_Click({
    if (-not $script:hasPin) { Read-LocalPin; return }
    $pinBox.UseSystemPasswordChar = -not $pinBox.UseSystemPasswordChar
    if ($pinBox.UseSystemPasswordChar) { $seeButton.Text = 'Mostrar PIN' }
    else { $seeButton.Text = 'Ocultar PIN' }
})
$openButton.Add_Click({
    try { Start-Process 'https://dashboard.render.com/' }
    catch { [System.Windows.Forms.MessageBox]::Show('Abrí https://dashboard.render.com/ en tu navegador.', 'SterakFood') | Out-Null }
})
# FIX R2: al poner los controles dentro de sus propios paneles,
# Windows Forms nunca puede taparlos con el fondo del panel.
# Las posiciones del script original son absolutas respecto del formulario;
# al cambiar el padre se ajustan a coordenadas locales del panel.
function Mover-A-Panel {
    param(
        [System.Windows.Forms.Control]$Control,
        [System.Windows.Forms.Panel]$Destino
    )
    $ubicacion = $Control.Location
    $nuevoX = [int]($ubicacion.X - $Destino.Left)
    $nuevoY = [int]($ubicacion.Y - $Destino.Top)
    $Control.Parent = $Destino
    $Control.Location = [System.Drawing.Point]::new($nuevoX, $nuevoY)
    $Control.BringToFront()
}
foreach ($control in @($desktopTitle, $desktopInfo, $combo, $reloadButton,
                       $pinBox, $seeButton, $status)) {
    Mover-A-Panel -Control $control -Destino $desktopPanel
}
foreach ($control in @($webTitle, $webHelp, $webHelp2, $openButton)) {
    Mover-A-Panel -Control $control -Destino $renderPanel
}
$desktopPanel.BringToFront()
$renderPanel.BringToFront()
Refresh-DesktopProfiles
[void]$form.ShowDialog()
