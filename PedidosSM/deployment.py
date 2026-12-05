import os
from urllib.parse import urlsplit


def verificar_base_de_render():
    if os.environ.get("RENDER", "").lower() != "true":
        return
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        url.scheme not in {"postgresql", "postgres"}
        or not url.hostname
        or url.path != "/buffetsm_sterak"
    ):
        raise RuntimeError("Configurar la base migrada buffetsm_sterak antes de desplegar.")
