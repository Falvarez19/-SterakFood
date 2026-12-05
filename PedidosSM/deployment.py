import os
from urllib.parse import urlsplit


def verificar_base_de_render():
    if os.environ.get("RENDER", "").lower() != "true":
        return
    database_url = os.environ.get("STERAK_CUTOVER_DATABASE_URL", "")
    url = urlsplit(database_url)
    if (
        url.scheme not in {"postgresql", "postgres"}
        or not url.hostname
        or url.path != "/buffetsm_sterak"
    ):
        raise RuntimeError("Configurar la base migrada buffetsm_sterak antes de desplegar.")
    os.environ["DATABASE_URL"] = database_url
    os.environ["DEBUG"] = "False"
    for key in ("ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "PANEL_PIN", "SECRET_KEY"):
        value = os.environ.get(f"STERAK_CUTOVER_{key}")
        if not value:
            raise RuntimeError(f"Falta configurar STERAK_CUTOVER_{key}.")
        os.environ[key] = value
