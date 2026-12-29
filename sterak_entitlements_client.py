"""Cliente reutilizable sin Django para verificar permisos y operar offline."""
import base64
import json
import os
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


MAX_RESPONSE = 128 * 1024


def canonical_json(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


class InvalidAuthorization(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify(document, public_key, project_id, now=None):
    now = int(time.time()) if now is None else int(now)
    try:
        payload = document["payload"]
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, altchars=b"-_", validate=True))
        signature = base64.b64decode(document["signature"], altchars=b"-_", validate=True)
        key.verify(signature, canonical_json(payload))
        issued = payload["issued_at"]
        refresh = payload["refresh_after"]
        if (payload["version"] != 1 or payload["project_id"] != str(project_id)
                or type(issued) is not int or type(refresh) is not int
                or issued > now + 60 or refresh != issued + 900
                or not isinstance(payload["modules"], dict)):
            raise InvalidAuthorization("Autorización incompatible.")
        for module in payload["modules"].values():
            if (type(module["enabled"]) is not bool or not isinstance(module["permissions"], list)
                    or any(not isinstance(p, str) for p in module["permissions"])
                    or type(module["online_until"]) is not int or type(module["offline_until"]) is not int
                    or module["online_until"] > refresh or module["offline_until"] > issued + 168 * 3600):
                raise InvalidAuthorization("Plazo o permisos inválidos.")
        return payload
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError) as error:
        raise InvalidAuthorization("Firma o contenido de autorización inválido.") from error


class AuthorizationCache:
    def __init__(self, path, project_id, public_key):
        self.path = Path(path)
        self.project_id = str(project_id)
        self.public_key = public_key
        self.next_attempt = 0.0
        self.online = False

    def _read(self):
        try:
            if self.path.stat().st_size > MAX_RESPONSE:
                return None
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def update(self, document, now=None):
        payload = verify(document, self.public_key, self.project_id, now)
        previous = self._read()
        if previous:
            try:
                old = verify(previous, self.public_key, self.project_id, now)
            except InvalidAuthorization:
                old = None
            if old and payload["issued_at"] < old["issued_at"]:
                raise InvalidAuthorization("Respuesta anterior a la autorización guardada.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".permissions-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(canonical_json(document))
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        return payload

    def invalidate(self):
        self.path.unlink(missing_ok=True)

    def allowed(self, module, permission, *, offline=False, now=None):
        now = int(time.time()) if now is None else int(now)
        try:
            payload = verify(self._read(), self.public_key, self.project_id, now)
            rights = payload["modules"][module]
            expiry = rights["offline_until"] if offline else rights["online_until"]
            # No aceptar reloj anterior al momento de emisión ni renovar un permiso localmente.
            return payload["issued_at"] <= now < expiry and rights["enabled"] and permission in rights["permissions"]
        except (InvalidAuthorization, KeyError, TypeError):
            return False

    def refresh(self, manage_url, credential, now=None):
        parts = urlsplit(manage_url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.path not in ("", "/") or parts.query or parts.fragment:
            raise ValueError("Usá la dirección HTTPS de Manage.")
        request = Request(manage_url.rstrip("/") + "/api/sterak/v1/modules/",
                          headers={"Authorization": "Bearer " + credential, "Accept": "application/json"})
        try:
            with build_opener(NoRedirect()).open(request, timeout=8) as response:
                raw = response.read(MAX_RESPONSE + 1)
        except HTTPError as error:
            if error.code in (401, 403):
                self.invalidate()
                return "denegado"
            return "sin_conexion" if error.code >= 500 or error.code == 429 else "error"
        except (URLError, OSError):
            return "sin_conexion"
        if len(raw) > MAX_RESPONSE:
            return "error"
        try:
            self.update(json.loads(raw), now)
        except (ValueError, TypeError):
            return "error"
        return "actualizado"

    def refresh_if_due(self, manage_url, credential, *, now=None, monotonic=None):
        """Invocar periódicamente desde el trabajador local, fuera del flujo de cobro."""
        wall = int(time.time()) if now is None else int(now)
        tick = time.monotonic() if monotonic is None else float(monotonic)
        if tick < self.next_attempt:
            return "esperando"
        try:
            previous = verify(self._read(), self.public_key, self.project_id, wall)
        except InvalidAuthorization:
            previous = None
        if self.online and previous and wall < previous["refresh_after"]:
            return "vigente"
        result = self.refresh(manage_url, credential, wall)
        self.online = result == "actualizado"
        self.next_attempt = tick + (0 if self.online else 30)
        return result
