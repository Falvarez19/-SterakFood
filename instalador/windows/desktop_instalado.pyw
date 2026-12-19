"""Initialize the per-user Desktop profile before opening the native window."""

import logging
import os
from pathlib import Path
import subprocess
import sys
import threading

from activacion_windows import activar_sterakmanage
from desktop6c.native_shell_r21 import main, native_message, profile_dir


ROOT = Path(__file__).resolve().parent


def preparar_perfil(notificar):
    data = profile_dir(ROOT)
    version = (ROOT / "DESKTOP_VERSION").read_text(encoding="utf-8").strip()
    marker = data / "instalacion.version"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == version:
        return

    data.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env["DJANGO_SETTINGS_MODULE"] = "SisPedidos.settings_desktop"
    exe = Path(sys.executable).with_name("python.exe")
    for command, args in (
        ("migrate", ("--noinput",)),
        # El paquete puede traer fechas anteriores a la última copia del perfil.
        ("collectstatic", ("--noinput", "--clear")),
        ("desktop_setup", ()),
    ):
        result = subprocess.run(
            [str(exe), "-X", "utf8", str(ROOT / "manage.py"), command, *args],
            cwd=ROOT, env=env, encoding="utf-8", errors="replace",
            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            raise RuntimeError(f"No se pudo ejecutar {command} (código {result.returncode}).")
        if command == "desktop_setup":
            pins = [
                line for line in result.stdout.splitlines()
                if line.startswith("PIN inicial")
            ]
            if pins:
                notificar("\n".join(pins), False)

    temporary = marker.with_suffix(".tmp")
    temporary.write_text(version + "\n", encoding="utf-8")
    temporary.replace(marker)


def iniciar(*, activar=False):
    import win32api
    import win32event
    from desktop6c.actualizaciones import MUTEX_ACTUALIZACION
    from desktop6c.runner import port_open

    title = (ROOT / "DESKTOP_NAME").read_text(encoding="utf-8-sig").strip() + " Desktop"

    def notificar(texto, error=True):
        native_message(texto, error, title=title)

    actualizando = win32event.CreateMutex(None, False, MUTEX_ACTUALIZACION)
    actualizacion_en_curso = win32api.GetLastError() == 183
    actualizando.Close()
    if actualizacion_en_curso:
        notificar("Desktop se está actualizando. Volvé a abrirlo en unos instantes.", False)
        return 1
    lock = win32event.CreateMutex(None, False, r"Local\SterakFoodDesktopSetup8765")
    try:
        if win32api.GetLastError() == 183 or port_open(8765):
            notificar("Ya hay una instancia del Desktop abierta.")
            return 1
        preparar_perfil(notificar)
        if (ROOT / "DESKTOP_MANAGED_PROFILE.json").is_file():
            env = os.environ.copy()
            env.pop("DATABASE_URL", None)
            env["DJANGO_SETTINGS_MODULE"] = "SisPedidos.settings_desktop"
            result = subprocess.run(
                [str(Path(sys.executable).with_name("python.exe")), "-X", "utf8",
                 str(ROOT / "manage.py"), "desktop_link_managed"],
                cwd=ROOT, env=env, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if result.returncode:
                notificar("No se completó la sincronización inicial. Conectate a internet y volvé a abrir la caja.")
                return 1
        if activar:
            activar_sterakmanage(ROOT, profile_dir(ROOT), title)
        return iniciar_caja(title)
    except Exception:
        logs = profile_dir(ROOT) / "Logs"
        logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=str(logs / "instalacion.log"), encoding="utf-8")
        logging.exception("No se pudo preparar el perfil Desktop")
        notificar(f"No se pudo iniciar Desktop. Revisá {logs / 'instalacion.log'}.")
        return 2
    finally:
        lock.Close()


def iniciar_caja(title):
    from desktop6c.actualizaciones import Actualizador, CONFIG_NOMBRE, CREDENCIAL_NOMBRE

    perfil = profile_dir(ROOT)
    if not (ROOT / CONFIG_NOMBRE).is_file() or not (perfil / CREDENCIAL_NOMBRE).is_file():
        return main(title)
    try:
        actualizador = Actualizador(ROOT, perfil)
    except (KeyError, OSError, TypeError, ValueError):
        logging.getLogger(__name__).exception('No se pudo iniciar el canal de actualizaciones de Desktop.')
        return main(title)
    detener = threading.Event()
    listo = threading.Event()

    def vigilar_caja():
        listo.wait()
        actualizador.vigilar(detener)

    trabajador = threading.Thread(target=vigilar_caja, daemon=True)
    trabajador.start()
    try:
        estado = main(title, on_ready=listo.set)
    finally:
        detener.set()
        listo.set()
    if estado == 0:
        try:
            actualizador.aplicar_al_salir()
        except Exception:
            logging.exception('No se pudo programar la actualización al cerrar Desktop.')
    return estado


def vincular_actualizaciones():
    import win32gui
    from pywintypes import error as ErrorWindows
    from desktop6c.actualizaciones import CREDENCIAL_NOMBRE, leer_credencial
    from sterak_agent import exclusive_json

    title = "Vincular actualizaciones de SterakManage"
    destino = profile_dir(ROOT) / CREDENCIAL_NOMBRE
    if destino.is_file():
        native_message("Esta caja ya está vinculada a SterakManage.", False, title=title)
        return
    try:
        ruta, _, _ = win32gui.GetOpenFileNameW(
            Title="Elegí el archivo de equipo de SterakManage",
            Filter="Archivo de equipo (*.json)\0*.json\0", Flags=0x1808,
        )
    except ErrorWindows as exc:
        if exc.winerror:
            native_message("Windows no pudo abrir el selector de archivos.", True, title=title)
        return
    try:
        datos = leer_credencial(Path(ruta))
        destino.parent.mkdir(parents=True, exist_ok=True)
        exclusive_json(destino, datos)
    except (AttributeError, OSError, TypeError, ValueError):
        native_message("No se pudo guardar el archivo de equipo. Verificá que sea el que descargaste para esta caja.", True, title=title)
        return
    native_message("Credencial guardada. Abrí Desktop para que consulte las actualizaciones disponibles.", False, title=title)


if __name__ == "__main__":
    if sys.argv[1:] == ["--vincular-actualizaciones"]:
        vincular_actualizaciones()
    elif sys.argv[1:] == ["--activar-sterakmanage"]:
        nombre = (ROOT / "DESKTOP_NAME").read_text(encoding="utf-8-sig").strip()
        activar_sterakmanage(ROOT, profile_dir(ROOT), nombre, manual=True)
    else:
        raise SystemExit(iniciar(activar=sys.argv[1:] == ["--primer-inicio"]))
