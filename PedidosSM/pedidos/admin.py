from django.contrib import admin
from .models import Categoria, Producto, PuntoVenta, Pedido, DetallePedido

# Vamos a simplificar el admin para eliminar las personalizaciones que pueden estar causando conflicto
@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    # Quitamos cualquier configuración compleja como list_editable o list_filter temporalmente
    list_display = ('nombre',)
    
# Registramos el resto normalmente
admin.site.register(Producto)
admin.site.register(PuntoVenta)
admin.site.register(Pedido)
admin.site.register(DetallePedido)