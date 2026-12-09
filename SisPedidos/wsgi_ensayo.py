"""Protected WSGI entry point for a remote rehearsal."""

import base64
import hmac
import os
from urllib.parse import urlsplit


DESKTOP_TOKEN_VIEWS = {
    "pedidos:desktop_layout_api",
    "pedidos:anular_salon_central", "pedidos:contenido_ticket_foodtruck",
    "pedidos:foodtruck_lista_web", "pedidos:foodtruck_accion_web",
    "pedidos:mostrador_lista_web", "pedidos:mostrador_accion_web",
    "desktop6c:catalog", "desktop6c:image", "desktop6c:asset",
    "desktop6c:configuracion_operativa", "desktop6c:cuentas_corrientes_sync",
    "desktop6c:api6e_operaciones", "desktop6c:mesas_sync_6f12e",
    "desktop6c:cobros_6f12f", "desktop6c:cobros_estado_r52",
    "desktop6c:historial_ventas_6f12f", "desktop6c:historial_ticket_r42",
    "desktop6c:cierre_ventas_r192", "desktop6c:catalogo_r25",
    "desktop6c:catalogo_r25_asset", "desktop6c:contactos_r25",
    "desktop6c:verify_owner",
}


def es_protocolo_desktop(environ, scheme):
    path = environ.get("PATH_INFO", "")
    if not path.startswith("/desktop/api/v1/"):
        return False
    from django.urls import Resolver404, resolve

    try:
        view = resolve(path).view_name
    except Resolver404:
        return False
    return (
        (view == "desktop6c:canjear_codigo" and environ.get("REQUEST_METHOD") == "POST")
        or (scheme.lower() == "bearer" and view in DESKTOP_TOKEN_VIEWS)
    )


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
        if es_protocolo_desktop(environ, scheme):
            return django_app(environ, start_response)
        start_response("401 Unauthorized", [
            ("WWW-Authenticate", 'Basic realm="SterakFood ensayo"'),
            ("Cache-Control", "no-store"),
            ("Content-Type", "text/plain; charset=utf-8"),
        ])
        return [b"Acceso de ensayo requerido."]

    return protected_application
