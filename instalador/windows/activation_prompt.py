import base64
import os
from pathlib import Path
import subprocess

_FORMULARIO = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form = [Windows.Forms.Form]::new()
$form.Text = $env:STERAK_DESKTOP_ACTIVATION_TITLE
$form.ClientSize = [Drawing.Size]::new(470, 180)
$form.FormBorderStyle = 'FixedDialog'
$form.AutoScaleMode = 'Dpi'
$form.StartPosition = 'CenterScreen'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.TopMost = $true
$form.Font = [Drawing.Font]::new('Segoe UI', 10)

$info = [Windows.Forms.Label]::new()
$info.SetBounds(20, 18, 430, 55)
$info.Text = 'Ingresá el código que te pasó el administrador, el dueño o el proveedor.'
$info.UseMnemonic = $false
$form.Controls.Add($info)

$code = [Windows.Forms.TextBox]::new()
$code.SetBounds(20, 78, 430, 30)
$code.AccessibleName = 'Código de activación'
$code.MaxLength = 45
$code.UseSystemPasswordChar = $true
$form.Controls.Add($code)

$later = [Windows.Forms.Button]::new()
$later.SetBounds(143, 125, 170, 36)
$later.Text = 'Activar más tarde'
$later.DialogResult = 'Cancel'
$form.Controls.Add($later)
$form.CancelButton = $later

$activate = [Windows.Forms.Button]::new()
$activate.SetBounds(325, 125, 125, 36)
$activate.Text = 'Activar'
$activate.DialogResult = 'OK'
$activate.Enabled = $false
$form.Controls.Add($activate)
$form.AcceptButton = $activate
$code.Add_TextChanged({ $activate.Enabled = $code.Text.Trim().Length -gt 0 })
$form.Add_Shown({ $null = $code.Focus() })
try {
    if ($form.ShowDialog() -eq 'OK') { [Console]::Out.Write($code.Text.Trim()) }
} finally {
    $form.Dispose()
}
"""


def pedir_codigo(title):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = os.environ.copy()
    env["STERAK_DESKTOP_ACTIVATION_TITLE"] = title
    comando = base64.b64encode(_FORMULARIO.encode("utf-16-le")).decode("ascii")
    resultado = subprocess.run(
        [str(powershell), "-NoProfile", "-STA", "-EncodedCommand", comando],
        env=env, capture_output=True, encoding="ascii", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW, check=True,
    )
    return resultado.stdout.strip()

