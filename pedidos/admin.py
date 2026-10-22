# SISTEMA SM: configuración del panel de administración de Django
from django.contrib import admin
from .models import Categoria, Producto, PuntoVenta, Pedido, DetallePedido
# Registro de la forma más primitiva posible
class CategoriaAdmin(admin.ModelAdmin):
    # No ponemos nada aquí. Si no ponemos nada,
    # no usa plantillas personalizadas y evita el error.
    pass
admin.site.register(Categoria, CategoriaAdmin)
admin.site.register(Producto)
admin.site.register(PuntoVenta)
admin.site.register(Pedido)
admin.site.register(DetallePedido)


# Preparación fiscal: solo datos no secretos; sin credenciales ni emisión.
from .models import ConfiguracionFiscal, BorradorFiscal

@admin.register(ConfiguracionFiscal)
class ConfiguracionFiscalAdmin(admin.ModelAdmin):
    list_display = ('razon_social', 'cuit', 'punto_venta_referencia', 'fecha_actualizacion')

@admin.register(BorradorFiscal)
class BorradorFiscalAdmin(admin.ModelAdmin):
    list_display = ('id', 'mesa', 'total_estimado', 'estado', 'fecha_creacion')
    readonly_fields = ('operacion_id', 'mesa', 'mozo', 'items', 'total_estimado', 'estado', 'fecha_creacion')
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False


# v155 - El historial no se elimina: puede auditarse desde Django admin.
from .models import CorteHistorialVentas

@admin.register(CorteHistorialVentas)
class CorteHistorialVentasAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'cantidad_pedidos', 'total_archivado', 'origen')
    readonly_fields = ('fecha', 'cantidad_pedidos', 'total_archivado', 'origen')
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

# Pedido was already registered above. Expose archive flag for audit and filters.
try:
    admin.site.unregister(Pedido)
except admin.sites.NotRegistered:
    pass

@admin.register(Pedido)
class PedidoAuditableAdmin(admin.ModelAdmin):
    list_display = ('id', 'fecha_creacion', 'estado', 'tipo_pago', 'total', 'archivado_ventas', 'corte_ventas')
    list_filter = ('archivado_ventas', 'estado', 'tipo_pago', 'corte_ventas')
    readonly_fields = ('archivado_ventas', 'corte_ventas')
