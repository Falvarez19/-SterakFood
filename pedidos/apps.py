# SISTEMA SM: configuración de la app Pedidos
from django.apps import AppConfig
class PedidosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'pedidos'
    def ready(self):
        from . import pos_sync_signals  # noqa: F401
