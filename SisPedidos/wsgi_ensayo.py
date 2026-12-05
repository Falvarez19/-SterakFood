"""Protected WSGI entry point for a remote rehearsal."""

import base64
import hmac
import os
from urllib.parse import urlsplit

def validar_entorno():
    password = os.environ.get("STERAK_ENSAYO_PASSWORD", "")
    expected_database = os.environ.get("STERAK_ENSAYO_DATABASE", "")
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        len(password) < 24 or not expected_database.endswith("_ensayo")
        or url.scheme not in {"postgresql", "postgres"} or not url.hostname
        or url.path != f"/{expected_database}"
    ):
        raise RuntimeError("El ensayo exige una clave exclusiva y una base dedicada.")
    return password


def application_factory():
    from django.core.wsgi import get_wsgi_application

    password = validar_entorno()
    token = base64.b64encode(f"ensayo:{password}".encode()).decode("ascii")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "SisPedidos.settings")
    django_app = get_wsgi_application()

    def protected_application(environ, start_response):
        auth = environ.get("HTTP_AUTHORIZATION", "")
        scheme, _, value = auth.partition(" ")
        if scheme.lower() == "basic" and hmac.compare_digest(
            value.encode("utf-8"), token.encode("ascii")
        ):
            return django_app(environ, start_response)
        start_response("401 Unauthorized", [
            ("WWW-Authenticate", 'Basic realm="SterakFood ensayo"'),
            ("Cache-Control", "no-store"),
            ("Content-Type", "text/plain; charset=utf-8"),
        ])
        return [b"Acceso de ensayo requerido."]

    return protected_application
