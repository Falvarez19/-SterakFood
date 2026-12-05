"""Keep the existing Render start command when migrating SisteMaSM."""

from .deployment import verificar_base_de_render

verificar_base_de_render()

from SisPedidos.wsgi import application  # noqa: E402,F401
