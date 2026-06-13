from django.contrib import admin
from .models import Categoria, Producto, Pedido, DetallePedido

# Registramos nuestros modelos para poder administrarlos desde la web
admin.site.register(Categoria)
admin.site.register(Producto)
admin.site.register(Pedido)
admin.site.register(DetallePedido)
