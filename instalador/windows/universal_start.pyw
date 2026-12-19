"""One Windows entry point for centrally managed restaurant cash registers."""
from configparser import ConfigParser
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
from socket import gethostname
import sqlite3
import subprocess
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from uuid import UUID, uuid4

from sterak_agent import NoRedirect, UpdateClient, activate_device, exclusive_json, https_origin, snapshot_sqlite

ORIGIN = "https://sterakmanage-ensayo.onrender.com"
BUNDLE = {"product": "sterakfood-universal", "scope": "auto", "architecture": "x64",
          "installed_version": "1.0.2", "database_revision": "universal-1"}
CORES = {"sterakfood": ("26.0.10", "sterakfood-r26"), "buffetclubsm": ("1.4.12", "buffet-sm-sqlite-1")}
CREDENTIAL = "sterak-equipo.json"
ROOT = Path(__file__).resolve().parent.parent
LOCAL = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
PROGRAMS = LOCAL / "Programs"
DATA = LOCAL / "SterakFood" / "Desktop"
STATE = LOCAL / "SterakFood" / "Universal"
TITLE = "SterakFood Desktop · Activación"


def read_json(path):
    with path.open(encoding="utf-8-sig") as file:
        return json.load(file)


def save_json(path, value):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        json.dump(value, file, ensure_ascii=False)
    temporary.replace(path)


def profile_dir(app):
    return DATA / sha256(str(app.resolve()).casefold().encode("utf-8")).hexdigest()[:16]


def validate_profile(profile):
    if not isinstance(profile, dict) or profile.get("schema") != 1 or profile.get("family") not in CORES:
        raise ValueError("Perfil incompatible.")
    UUID(profile["site_id"])
    for key in ("scope", "product"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", profile[key]):
            raise ValueError("Identificador de caja inválido.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", profile["counter"]):
        raise ValueError("Mostrador inválido.")
    https_origin(profile["url"])
    if not isinstance(profile["name"], str) or not profile["name"].strip():
        raise ValueError("Nombre de negocio inválido.")
    return profile


def remote_profile(credential):
    return validate_profile(UpdateClient(ORIGIN, **credential).desktop_profile()["profile"])


def database_link(app):
    database = profile_dir(app) / "desktop.sqlite3"
    if not database.is_file():
        return None
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='desktop6c_desktoplink'").fetchone():
            return None
        row = connection.execute("SELECT server_url, last_sync_at FROM desktop6c_desktoplink LIMIT 1").fetchone()
        return row


def legacy_candidates():
    if not PROGRAMS.is_dir():
        return []
    return sorted(path / "app" for path in PROGRAMS.glob("Desktop-*")
                  if (path / "app" / "DESKTOP_UPDATE_CONFIG.json").is_file())


def matches_legacy(app, profile):
    try:
        config = read_json(app / "DESKTOP_UPDATE_CONFIG.json")
        scope = (app / "DESKTOP_APP_ID").read_text(encoding="ascii").strip()
        shortcut = ConfigParser(interpolation=None)
        shortcut.read(app / "Caja Foodtruck.url", encoding="ascii")
        from urllib.parse import urlsplit
        actual = urlsplit(shortcut.get("InternetShortcut", "URL", fallback=""))
        expected = https_origin(profile["url"])
        product = config["producto"]
        compatible = product == profile["product"] or (
            profile["family"] == "buffetclubsm" and product == "buffet-sm-ensayo"
        )
        link = database_link(app)
        return (config["origen"].rstrip("/") == ORIGIN and compatible
                and scope == "SterakFoodDesktop." + profile["scope"]
                and config["revision_base"] == CORES[profile["family"]][1]
                and f"{actual.scheme}://{actual.netloc}" == expected
                and (not link or https_origin(link[0]) == expected))
    except (OSError, ValueError, KeyError, sqlite3.Error):
        return False


def managed_path(profile):
    key = sha256((UUID(profile["site_id"]).hex + ":" + profile["scope"]).encode()).hexdigest()[:24]
    return PROGRAMS / "SterakFoodManaged" / key / "app"


def label(profile):
    suffix = "" if profile["counter"] == "menu" else " - " + profile["counter"].replace("-", " ").title()
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", profile["name"] + suffix).strip(" .")[:100] + " Desktop"


def make_shortcut(app, profile):
    import win32com.client

    shell = win32com.client.Dispatch("WScript.Shell")
    for kind in ("Desktop", "Programs"):
        destination = Path(shell.SpecialFolders(kind)) / (label(profile) + ".lnk")
        shortcut = shell.CreateShortCut(str(destination))
        shortcut.TargetPath = str(app.parent / "runtime" / "pythonw.exe")
        shortcut.Arguments = '"' + str(app / "desktop_instalado.pyw") + '"'
        shortcut.WorkingDirectory = str(app)
        shortcut.IconLocation = str(app / "DESKTOP_ICON.ico") + ",0"
        shortcut.Save()


def refresh_logo(app, profile):
    from PIL import Image
    from crear_icono import crear_icono

    try:
        with build_opener(NoRedirect()).open(Request(profile["url"] + "/mi-negocio/logo.png"), timeout=10) as response:
            content = response.read(2 * 1024 * 1024 + 1)
        if len(content) > 2 * 1024 * 1024:
            raise ValueError("Logo demasiado grande.")
        with Image.open(BytesIO(content), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 5_000_000:
                raise ValueError("Logo demasiado grande.")
            image = image.convert("RGBA")
            image.thumbnail((1024, 1024))
            image.save(app / "DESKTOP_LOGO.png", format="PNG")
    except (OSError, ValueError, Image.DecompressionBombError):
        pass
    crear_icono(app / "DESKTOP_LOGO.png", app / "DESKTOP_ICON.ico")


def prepare(profile, credential, *, legacy=None):
    profile = validate_profile(profile)
    if legacy is not None:
        if not matches_legacy(legacy, profile):
            raise ValueError("El perfil anterior pertenece a otro negocio.")
        app = legacy
    else:
        app = managed_path(profile)
    local = profile_dir(app)
    local.mkdir(parents=True, exist_ok=True)
    credential_path = local / CREDENTIAL
    if credential_path.exists() and read_json(credential_path) != credential:
        raise ValueError("Esta caja ya tiene una licencia distinta. Revisá el equipo en SterakManage.")
    old_marker = app / "DESKTOP_MANAGED_PROFILE.json"
    if old_marker.exists() and read_json(old_marker) != profile:
        raise ValueError("El perfil instalado corresponde a otro negocio.")
    existing = database_link(app)
    if existing and https_origin(existing[0]) != https_origin(profile["url"]):
        raise ValueError("La base local pertenece a otro negocio.")
    version, revision = CORES[profile["family"]]
    # Preserve a newer core distributed by the signed update channel.
    current = (app / "DESKTOP_VERSION").read_text(encoding="ascii").strip() if app.exists() and (app / "DESKTOP_VERSION").is_file() else "0.0.0"
    if tuple(map(int, current.split("."))) < tuple(map(int, version.split("."))) or not app.exists():
        if (local / "desktop.sqlite3").is_file():
            snapshot_sqlite(local / "desktop.sqlite3", local / ("pre-universal-" + uuid4().hex + ".sqlite3"))
        app.parent.mkdir(parents=True, exist_ok=True)
        runtime = app.parent / "runtime"
        if not (runtime / "pythonw.exe").is_file():
            shutil.copytree(ROOT / "runtime", runtime, dirs_exist_ok=True)
        staging = app.with_name("new-" + uuid4().hex[:8])
        shutil.copytree(ROOT / "cores" / profile["family"], staging)
        # Core files and metadata are prepared before switching the active application.
        create_markers(staging, profile, version, revision)
        backup = app.with_name("old-" + uuid4().hex[:8])
        if app.exists():
            app.rename(backup)
        try:
            staging.rename(app)
        except OSError:
            if backup.exists():
                backup.rename(app)
            raise
    else:
        create_markers(app, profile, current, revision)
    if not credential_path.exists():
        exclusive_json(credential_path, credential)
    if existing and existing[1]:
        (local / "managed-initial-sync").touch()
    refresh_logo(app, profile)
    make_shortcut(app, profile)
    return app


def create_markers(app, profile, version, revision):
    values = {
        "DESKTOP_NAME": label(profile).removesuffix(" Desktop"),
        "DESKTOP_APP_ID": "SterakFoodDesktop." + profile["scope"],
        "DESKTOP_VERSION": version,
        "DESKTOP_ENVIO_AUTOMATICO": "1",
        "Caja Foodtruck.url": "[InternetShortcut]\nURL=" + profile["url"],
    }
    if profile["counter"] == "menu":
        values["DESKTOP_MESAS_COMPARTIDAS"] = "1"
    else:
        values["DESKTOP_FOODTRUCK_OFFLINE"] = "1"
        values["DESKTOP_MOSTRADOR_SLUG"] = profile["counter"]
    for name, value in values.items():
        (app / name).write_text(value + "\n", encoding="utf-8")
    save_json(app / "DESKTOP_MANAGED_PROFILE.json", profile)
    save_json(app / "DESKTOP_UPDATE_CONFIG.json", {
        "origen": ORIGIN, "producto": profile["product"], "revision_base": revision,
    })


def launch(app):
    subprocess.Popen([str(app.parent / "runtime" / "pythonw.exe"), str(app / "desktop_instalado.pyw")],
                     cwd=app, creationflags=subprocess.CREATE_NO_WINDOW)


def message(text, flags=0):
    import ctypes
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags | 0x10000)


def start():
    from activation_prompt import pedir_codigo
    import win32api
    import win32event

    mutex = win32event.CreateMutex(None, False, r"Local\SterakFoodUniversalSetup")
    try:
        if win32api.GetLastError() == 183:
            return
        from socket import create_connection
        try:
            with create_connection(("127.0.0.1", 8765), timeout=0.5):
                message("Cerrá la caja que está abierta antes de continuar.")
                return
        except OSError:
            pass
        STATE.mkdir(parents=True, exist_ok=True)
        active = STATE / "active.json"
        if active.exists():
            record = read_json(active)
            app = Path(record["app"]).resolve()
            if not app.is_relative_to(PROGRAMS.resolve()) or not (app / "DESKTOP_MANAGED_PROFILE.json").is_file():
                raise ValueError("No se encontró la instalación asignada.")
            profile = validate_profile(read_json(app / "DESKTOP_MANAGED_PROFILE.json"))
            target = CORES[profile["family"]][0]
            current = (app / "DESKTOP_VERSION").read_text(encoding="ascii").strip()
            if tuple(map(int, current.split("."))) < tuple(map(int, target.split("."))):
                credential = read_json(profile_dir(app) / CREDENTIAL)
                app = prepare(profile, credential, legacy=app)
                save_json(active, {"app": str(app)})
            launch(app)
            return
        pending = STATE / CREDENTIAL
        legacy = None
        if not pending.exists():
            candidates = []
            for candidate in legacy_candidates():
                credential_path = profile_dir(candidate) / CREDENTIAL
                if not credential_path.is_file():
                    continue
                try:
                    credential = read_json(credential_path)
                    profile = remote_profile(credential)
                    if matches_legacy(candidate, profile):
                        candidates.append((candidate, credential, profile))
                except (OSError, ValueError, KeyError):
                    continue
            for candidate, credential, profile in candidates:
                if message("¿Usar la caja instalada " + label(profile) + " y conservar sus datos?", 4 | 0x20) == 6:
                    legacy = candidate
                    exclusive_json(pending, credential)
                    break
        if not pending.exists():
            code = pedir_codigo(TITLE)
            if not code:
                return
            activate_device(ORIGIN, gethostname(), code, pending, profile=BUNDLE)
        credential = read_json(pending)
        profile = remote_profile(credential)
        if legacy is None:
            for candidate in legacy_candidates():
                if matches_legacy(candidate, profile):
                    path = profile_dir(candidate) / CREDENTIAL
                    if not path.exists() or read_json(path) == credential:
                        legacy = candidate
                        break
                    raise ValueError("La caja anterior tiene otra licencia. Se conservaron sus datos.")
        app = prepare(profile, credential, legacy=legacy)
        save_json(active, {"app": str(app)})
        pending.unlink(missing_ok=True)
        launch(app)
    except HTTPError as error:
        message("No se pudo autorizar la caja. Revisá el código, los cupos y el sitio asignado en SterakManage.", 0x10)
        error.close()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        message("No se pudo completar la instalación automática. Revisá la conexión y la configuración del negocio. Tus datos locales están conservados.", 0x10)
    finally:
        mutex.Close()


if __name__ == "__main__":
    start()
