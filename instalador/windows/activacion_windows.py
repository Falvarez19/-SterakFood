"""Windows dialog for enrolling an installed cash register in SterakManage."""

import base64
import os
from pathlib import Path
import re
from socket import gethostname
import subprocess
from urllib.error import HTTPError

from desktop6c.actualizaciones import CONFIG_NOMBRE, CREDENCIAL_NOMBRE, datos_instalacion
from desktop6c.native_shell_r21 import native_message


CODIGO = re.compile(r"SM1[A-Z2-7]{32}", re.ASCII)
_FORMULARIO = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form = [Windows.Forms.Form]::new()
$form.Text = $env:STERAK_DESKTOP_ACTIVATION_TITLE
$form.ClientSize = [Drawing.Size]::new(530, 300)
$form.FormBorderStyle = 'FixedDialog'
$form.AutoScaleMode = 'Dpi'
$form.StartPosition = 'CenterScreen'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.TopMost = $true
$form.Font = [Drawing.Font]::new('Segoe UI', 10)

$info = [Windows.Forms.Label]::new()
$info.SetBounds(20, 16, 490, 145)
$info.Text = "Pegá el código emitido en SterakManage desde Licencias → Códigos de activación." +
    [Environment]::NewLine * 2 + "Producto  $env:STERAK_DESKTOP_ACTIVATION_PRODUCT" +
    [Environment]::NewLine + "Alcance  $env:STERAK_DESKTOP_ACTIVATION_SCOPE" +
    [Environment]::NewLine + "Versión  $env:STERAK_DESKTOP_ACTIVATION_VERSION" +
    [Environment]::NewLine + "Revisión de la base  $env:STERAK_DESKTOP_ACTIVATION_REVISION"
$form.Controls.Add($info)

$code = [Windows.Forms.TextBox]::new()
$code.SetBounds(20, 170, 490, 30)
$code.MaxLength = 45
$code.UseSystemPasswordChar = $true
$form.Controls.Add($code)

$later = [Windows.Forms.Button]::new()
$later.SetBounds(202, 237, 170, 36)
$later.Text = 'Activar más tarde'
$later.DialogResult = 'Cancel'
$form.Controls.Add($later)
$form.CancelButton = $later

$activate = [Windows.Forms.Button]::new()
$activate.SetBounds(383, 237, 126, 36)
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


def pedir_codigo(title, datos):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = os.environ.copy()
    env.update({
        "STERAK_DESKTOP_ACTIVATION_TITLE": title,
        "STERAK_DESKTOP_ACTIVATION_PRODUCT": datos["product"],
        "STERAK_DESKTOP_ACTIVATION_SCOPE": datos["scope"],
        "STERAK_DESKTOP_ACTIVATION_VERSION": datos["installed_version"],
        "STERAK_DESKTOP_ACTIVATION_REVISION": datos["database_revision"],
    })
    comando = base64.b64encode(_FORMULARIO.encode("utf-16-le")).decode("ascii")
    resultado = subprocess.run(
        [str(powershell), "-NoProfile", "-STA", "-EncodedCommand", comando],
        env=env, capture_output=True, encoding="ascii", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW, check=True,
    )
    return resultado.stdout.strip()


def activar_sterakmanage(raiz, perfil, title, *, manual=False):
    import win32api
    import win32event

    if not (raiz / CONFIG_NOMBRE).is_file():
        return
    destino = perfil / CREDENCIAL_NOMBRE
    if not manual and destino.is_file():
        return
    title = f"{title} · Activación en SterakManage"
    mutex = win32event.CreateMutex(None, False, rf"Local\SterakManageActivacion.{perfil.name}")
    try:
        if win32api.GetLastError() == 183:
            return
        if destino.is_file():
            if manual:
                native_message("Esta caja ya está activada en SterakManage.", False, title=title)
            return
        registrar_caja(raiz, perfil, destino, title)
    except (ImportError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        native_message("No se pudo abrir la activación. Podés volver a intentarlo desde el menú Inicio de Windows.", True, title=title)
    finally:
        mutex.Close()


def registrar_caja(raiz, perfil, destino, title):
    from sterak_agent import activate_device

    origen, datos = datos_instalacion(raiz)
    perfil.mkdir(parents=True, exist_ok=True)
    while True:
        codigo = pedir_codigo(title, datos).upper().replace("-", "")
        if not codigo:
            return
        if not CODIGO.fullmatch(codigo):
            native_message("Pegá un código de equipo que empiece con SM1.", True, title=title)
            continue
        try:
            activate_device(origen, gethostname(), codigo, destino, profile=datos)
        except HTTPError as error:
            mensaje = {
                400: "SterakManage no pudo validar esta solicitud. Revisá la versión del instalador.",
                403: "Revisá que el código siga vigente, tenga cupo y corresponda al producto y alcance de esta caja.",
                429: "Se hicieron varios intentos. Esperá un minuto y volvé a probar.",
            }.get(error.code, "SterakManage no está disponible. Probá de nuevo en unos minutos.")
            error.close()
            native_message(mensaje, True, title=title)
        except FileExistsError:
            if destino.is_file():
                return
            native_message("No se pudo guardar la activación en este perfil.", True, title=title)
        except OSError:
            native_message("No se pudo completar la conexión con SterakManage. Podés reintentar con el mismo código.", True, title=title)
        except (AttributeError, KeyError, TypeError, ValueError):
            native_message("SterakManage devolvió una activación incompatible con esta caja.", True, title=title)
        else:
            native_message("Caja activada en SterakManage.", False, title=title)
            return
