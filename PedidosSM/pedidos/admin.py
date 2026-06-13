from django.contrib import admin
from .models import Categoria, Producto, Pedido, DetallePedido

# Registramos nuestros modelos para poder administrarlos desde la web

admin.site.register(Producto)
admin.site.register(Pedido)
admin.site.register(DetallePedido)
from django.contrib import admin
from .models import Categoria, Producto, PuntoVenta, Pedido # Asegurate de importar todo

# Si ya tenías algo escrito, dejalo, pero agregá esto:
@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'orden') # Ahora sí Django sabe qué mostrar