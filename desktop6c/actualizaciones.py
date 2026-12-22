"""Adaptador de caja Windows para las entregas privadas de SterakManage."""
import base64
import json
import logging
import os
import re
import subprocess
from pathlib import Path
from shutil import disk_usage
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from uuid import UUID, uuid4


LOG = logging.getLogger(__name__)
CONFIG_NOMBRE = "DESKTOP_UPDATE_CONFIG.json"
CREDENCIAL_NOMBRE = "sterak-equipo.json"
INTERVALO = 15 * 60
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){1,3}")


def version_numerica(version):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Versión de Desktop inválida.")
    componentes = tuple(map(int, version.split(".")))
    return componentes + (0,) * (4 - len(componentes))


def _leer_json(ruta, limite=8192):
    with ruta.open("rb") as archivo:
        datos = archivo.read(limite + 1)
    if len(datos) > limite:
        raise ValueError("Archivo de actualizaciones demasiado grande.")
    return json.loads(datos.decode("utf-8-sig"))


def _guardar_estado(archivo, datos):
    temporal = None
    try:
        with NamedTemporaryFile(dir=archivo.parent, delete=False, mode="w", encoding="utf-8") as salida:
            temporal = Path(salida.name)
            json.dump(datos, salida)
            salida.flush()
            os.fsync(salida.fileno())
        temporal.replace(archivo)
    finally:
        if temporal:
            temporal.unlink(missing_ok=True)


def leer_credencial(ruta):
    datos = _leer_json(ruta)
    if not isinstance(datos, dict) or set(datos) != {"device_id", "token"}:
        raise ValueError("Elegí el archivo de equipo de SterakManage.")
    if not isinstance(datos["token"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", datos["token"]):
        raise ValueError("La credencial de equipo es inválida.")
    return {"device_id": str(UUID(datos["device_id"])), "token": datos["token"]}


def datos_instalacion(raiz):
    config = _leer_json(raiz / CONFIG_NOMBRE)
    instalada = (raiz / "DESKTOP_VERSION").read_text(encoding="ascii").strip()
    version_numerica(instalada)
    id_windows = (raiz / "DESKTOP_APP_ID").read_text(encoding="ascii").strip()
    prefijo = "SterakFoodDesktop."
    alcance = id_windows.removeprefix(prefijo)
    if not id_windows.startswith(prefijo) or not ID.fullmatch(alcance):
        raise ValueError("Perfil de caja inválido.")
    return config["origen"], {
        "scope": alcance,
        "product": config["producto"],
        "architecture": "x64",
        "database_revision": config["revision_base"],
        "installed_version": instalada,
    }


class Actualizador:
    def __init__(self, raiz, perfil):
        from sterak_agent import UpdateClient

        self.raiz = raiz
        self.perfil = perfil
        self.cache = perfil / "Actualizaciones"
        self.estado = self.cache / "aplicacion.json"
        origen, self.compatibilidad = datos_instalacion(raiz)
        self.clave = (raiz / "DESKTOP_UPDATE_PUBLIC.pem").read_bytes()
        self.instalada = self.compatibilidad.pop("installed_version")
        self.client = UpdateClient(origen, **leer_credencial(perfil / CREDENCIAL_NOMBRE))
        self.cache.mkdir(parents=True, exist_ok=True)
        self.preparado = None

    def verificar_oferta(self, oferta):
        from sterak_artifact import verify_claim

        if type(oferta["id"]) is not int or oferta["id"] <= 0:
            raise ValueError("Identificador de entrega inválido.")
        datos = verify_claim(oferta["manifest"].encode("utf-8"), oferta["signature"], self.clave)
        if (datos["kind"] != "updater" or datos["source_version"] != self.instalada
                or any(datos[campo] != valor for campo, valor in self.compatibilidad.items())
                or version_numerica(datos["target_version"]) <= version_numerica(self.instalada)):
            raise ValueError("El paquete firmado no corresponde a esta caja o versión.")
        return datos

    def archivo(self, numero):
        return self.cache / f"entrega-{numero}.exe"

    def descargar(self, detener):
        from sterak_artifact import verify_payload

        oferta = self.client.poll()
        if not oferta or oferta["policy"] == "manual" or oferta["state"] == "installing" or detener.is_set():
            self.preparado = None
            return
        try:
            datos = self.verificar_oferta(oferta)
            ruta = self.archivo(oferta["id"])
            if ruta.is_file():
                try:
                    with ruta.open("rb") as archivo:
                        verify_payload(archivo, datos)
                except ValueError:
                    ruta.unlink()
            if not ruta.is_file():
                self.client.stage(oferta, ruta, self.clave, installed_version=self.instalada, **self.compatibilidad)
        except Exception:
            self.preparado = None
            raise
        if not detener.is_set():
            self.preparado = oferta

    def informar_resultado(self):
        if not self.estado.is_file():
            return True
        datos = _leer_json(self.estado)
        inicializada = (self.perfil / "instalacion.version").read_text(encoding="utf-8").strip()
        exito = self.instalada == datos["target"] == inicializada
        try:
            resultado = self.client.report(datos["id"], "success" if exito else "failed", version=self.instalada)
        except HTTPError as error:
            if error.code == 404:
                return False
            if error.code != 409:
                raise
            # La solicitud de inicio pudo perderse antes de llegar al servidor.
            oferta = self.client.poll()
            if oferta and oferta["id"] == datos["id"] and oferta["state"] == "installing":
                return False
        else:
            if resultado["state"] != ("success" if exito else "failed"):
                return False
        self.estado.unlink()
        self.archivo(datos["id"]).unlink(missing_ok=True)
        return True

    def informar_instalacion_universal(self):
        marker = self.raiz / "DESKTOP_MANAGED_PROFILE.json"
        if not marker.is_file():
            return
        family = _leer_json(marker)["family"]
        bundles = {
            "sterakfood": {"26.0.8": "1.0.0", "26.0.9": "1.0.1", "26.0.10": "1.0.2", "26.0.11": "1.0.3", "26.0.12": "1.0.4", "26.0.13": "1.0.5", "26.0.14": "1.0.6"},
            "buffetclubsm": {"1.4.10": "1.0.0", "1.4.11": "1.0.1", "1.4.12": "1.0.2", "1.4.13": "1.0.3", "1.4.14": "1.0.4", "1.4.15": "1.0.6", "1.4.16": "1.0.7", "1.4.17": "1.0.8"},
        }
        bundle = bundles.get(family, {}).get(self.instalada)
        if not bundle:
            return
        reported = self.cache / "universal-bundle.json"
        if reported.is_file() and _leer_json(reported).get("version") == self.instalada:
            return
        with self.client.request("perfil/", {
            "bundle": bundle, "installed_version": self.instalada,
            "database_revision": self.compatibilidad["database_revision"],
        }) as response:
            receipt = json.loads(response.read(8192))
        if receipt.get("status") != "ok":
            raise ValueError("No se registró la versión instalada.")
        _guardar_estado(reported, {"version": self.instalada})

    def vigilar(self, detener):
        while not detener.is_set():
            try:
                self.informar_instalacion_universal()
                if self.informar_resultado():
                    self.descargar(detener)
            except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
                LOG.info("Actualizaciones de SterakManage pendientes (%s).", type(exc).__name__)
            detener.wait(INTERVALO)

    def aplicar_al_salir(self):
        from sterak_agent import snapshot_sqlite
        from sterak_artifact import verify_payload

        oferta = self.preparado
        if not oferta or self.estado.exists():
            return False
        datos = self.verificar_oferta(oferta)
        numero = oferta["id"]
        ruta = self.archivo(numero)
        with ruta.open("rb") as archivo:
            verify_payload(archivo, datos)
        espacio = disk_usage(self.raiz.parent).free
        if espacio < datos["min_free_bytes"]:
            return False
        base = self.perfil / "desktop.sqlite3"
        if not base.is_file():
            return False
        respaldo = self.cache / f"antes-de-{numero}.sqlite3"
        copia = self.cache / f"respaldo-{numero}.tmp"
        copia.unlink(missing_ok=True)
        snapshot_sqlite(base, copia)
        copia.replace(respaldo)
        estado = {"id": numero, "target": datos["target_version"]}
        # Guardar antes de solicitar el inicio permite recuperar una respuesta de red perdida.
        _guardar_estado(self.estado, estado)
        try:
            permiso = self.client.report(
                numero, "installing", application_closed=True, critical_operation=False,
                operator_authorized=False, free_bytes=disk_usage(self.raiz.parent).free, backup=respaldo.stem,
            )
        except HTTPError as error:
            if error.code in (404, 409):
                self.estado.unlink(missing_ok=True)
                return False
            raise
        if permiso["state"] != "installing":
            return False
        agendar_instalacion(self.raiz.parent, ruta, datos["sha256"], self.cache)
        return True


# El instalador espera que Python haya cerrado y que Inno pueda adquirir sus mutex.
MUTEX_ACTUALIZACION = r"Local\SterakFoodDesktopActualizando"
_POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
$guard = $null
$ready = $null
try {
    $guard = [Threading.Mutex]::new($false, $env:SF_UPDATE_GUARD)
    try { $locked = $guard.WaitOne(5000) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'Otra actualización está en curso.' }
    $ready = [Threading.EventWaitHandle]::OpenExisting($env:SF_UPDATE_READY)
    $null = $ready.Set()
    $parent = Get-Process -Id ([int]$env:SF_UPDATE_PARENT) -ErrorAction SilentlyContinue
    if ($parent) { Wait-Process -InputObject $parent -Timeout 90 }
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $env:SF_UPDATE_EXE).Hash.ToLowerInvariant()
    if ($hash -ne $env:SF_UPDATE_SHA) { throw 'SHA256 mismatch' }
    $opts = @('/SP-', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
              '/NOCLOSEAPPLICATIONS', '/NORESTARTAPPLICATIONS',
              ('/DIR="' + $env:SF_UPDATE_DIR + '"'),
              ('/LOG="' + $env:SF_UPDATE_LOG + '"'))
    $installer = Start-Process -FilePath $env:SF_UPDATE_EXE -ArgumentList $opts -Wait -PassThru -WindowStyle Hidden
    if ($installer.ExitCode -ne 0) { throw ('Installer exit code ' + $installer.ExitCode) }
} catch {
    Add-Content -LiteralPath $env:SF_UPDATE_LOG -Value ('Updater: ' + $_.Exception.Message)
    exit 1
} finally {
    if ($ready) { $ready.Dispose() }
    if ($guard) {
        if ($locked) { $guard.ReleaseMutex() }
        $guard.Dispose()
    }
}
""".strip()


def agendar_instalacion(carpeta, ejecutable, huella, cache):
    import win32event

    senal_nombre = "Local\\SterakFoodDesktopActualizacionLista-" + uuid4().hex
    senal = win32event.CreateEvent(None, True, False, senal_nombre)
    entorno = {
        **os.environ,
        "SF_UPDATE_PARENT": str(os.getpid()),
        "SF_UPDATE_GUARD": MUTEX_ACTUALIZACION,
        "SF_UPDATE_READY": senal_nombre,
        "SF_UPDATE_DIR": str(carpeta),
        "SF_UPDATE_EXE": str(ejecutable),
        "SF_UPDATE_SHA": huella,
        "SF_UPDATE_LOG": str(cache / "instalacion.log"),
    }
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    codigo = base64.b64encode(_POWERSHELL.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.Popen(
            [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", codigo],
            cwd=cache, env=entorno, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if win32event.WaitForSingleObject(senal, 8000) != win32event.WAIT_OBJECT_0:
            raise RuntimeError("El instalador no tomó el control de la actualización.")
    finally:
        senal.Close()
