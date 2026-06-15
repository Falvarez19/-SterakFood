from django.db import models

class PuntoVenta(models.Model):
    nombre = models.CharField(max_length=50)
    slug = models.SlugField(max_length=50, unique=True)
    telefono = models.CharField(max_length=20, help_text="1169544042")
    abierto = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

class Categoria(models.Model):
    nombre = models.CharField(max_length=100)

    def __str__(self):
        return self.nombre

class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE, related_name='productos')
    puntos_venta = models.ManyToManyField(PuntoVenta, related_name='productos')
    
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, null=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    disponible = models.BooleanField(default=True)

    variantes = models.CharField(max_length=255, blank=True, null=True)
    guarniciones = models.CharField(max_length=255, blank=True, null=True)
    puntos_coccion = models.CharField(max_length=255, blank=True, null=True)
    rellenos = models.CharField(max_length=255, blank=True, null=True)
    salsas = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Fileto, Blanca, Bolognesa (+800)")

    def __str__(self):
        return self.nombre

class Pedido(models.Model):
    ESTADOS_PEDIDO = [
        ('pendiente', 'Pendiente'),
        ('preparacion', 'En Preparación'),
        ('listo', '¡Listo!'),
        ('cancelado', 'Cancelado'),
    ]

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=20, choices=ESTADOS_PEDIDO, default='pendiente')
    mercado_pago_id = models.CharField(max_length=100, blank=True, null=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    nombre_cliente = models.CharField(max_length=100, blank=True, null=True)
    telefono_cliente = models.CharField(max_length=20, blank=True, null=True)
    tipo_entrega = models.CharField(max_length=50, default='mostrador')
    numero_mesa = models.CharField(max_length=10, blank=True, null=True)
    tipo_pago = models.CharField(max_length=50, default='mercadopago')
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name='pedidos', null=True)
    impreso_caja = models.BooleanField(default=False)

    def __str__(self):
        puesto = self.punto_venta.nombre if self.punto_venta else "General"
        return f"Pedido #{self.id} [{puesto}] - {self.get_estado_display()}"

class DetallePedido(models.Model):
    pedido = models.ForeignKey(Pedido, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    variante_elegida = models.CharField(max_length=100, blank=True, null=True)
    guarnicion_elegida = models.CharField(max_length=100, blank=True, null=True)
    punto_coccion_elegido = models.CharField(max_length=100, blank=True, null=True)
    relleno_elegido = models.CharField(max_length=100, blank=True, null=True)
    salsa_elegida = models.CharField(max_length=100, blank=True, null=True)
    precio_extra_salsa = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        nombre = self.producto.nombre if self.producto else "Producto Eliminado"
        return f"{self.cantidad} x {nombre} (Pedido #{self.pedido.id})"