from django.contrib import admin
from .models import Categoria, Producto, PuntoVenta, Pedido, DetallePedido
admin.site.register(Categoria)
admin.site.register(Producto)
admin.site.register(PuntoVenta)
admin.site.register(Pedido)
admin.site.register(DetallePedido)