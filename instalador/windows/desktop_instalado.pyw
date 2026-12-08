"""Initialize the per-user Desktop profile before opening the native window."""

import logging
import os
from pathlib import Path
import subprocess
import sys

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


def iniciar():
    import win32api
    import win32event
    from desktop6c.runner import port_open

    title = (ROOT / "DESKTOP_NAME").read_text(encoding="utf-8-sig").strip() + " Desktop"

    def notificar(texto, error=True):
        native_message(texto, error, title=title)

    lock = win32event.CreateMutex(None, False, r"Local\SterakFoodDesktopSetup8765")
    try:
        if win32api.GetLastError() == 183 or port_open(8765):
            notificar("Ya hay una instancia del Desktop abierta.")
            return 1
        preparar_perfil(notificar)
        return main(title)
    except Exception:
        logs = profile_dir(ROOT) / "Logs"
        logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=str(logs / "instalacion.log"), encoding="utf-8")
        logging.exception("No se pudo preparar el perfil Desktop")
        notificar(f"No se pudo iniciar Desktop. Revisá {logs / 'instalacion.log'}.")
        return 2
    finally:
        lock.Close()


if __name__ == "__main__":
    raise SystemExit(iniciar())
