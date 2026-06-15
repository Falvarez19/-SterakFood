from django.db import models

# ==========================================
# 1. PUESTO DE VENTA: Parrilla, Foodtruck, Buffet, Kiosco
# ==========================================
class PuntoVenta(models.Model):
    nombre = models.CharField(max_length=50) # Ej: "Parrilla de la Cancha"
    slug = models.SlugField(max_length=50, unique=True) # Ej: "parrilla" (para las pestañas)
    telefono = models.CharField(max_length=20, help_text="1169544042")

    # Por defecto todos arrancan abiertos
    abierto = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


# ==========================================
# 2. CATEGORÍA: Agrupa los productos (Ej: Bebidas, Minutas, Postres)
# ==========================================
class Categoria(models.Model):
    nombre = models.CharField(max_length=100)

    def __str__(self):
        return self.nombre
# ==========================================
# 3. PRODUCTO: Los platos o artículos individuales del buffet
# ==========================================
class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE, related_name='productos')
    puntos_venta = models.ManyToManyField(PuntoVenta, related_name='productos')
    
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, null=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    disponible = models.BooleanField(default=True)

    # === OPCIONES DE SIMPLIFICACIÓN DE MENÚ ===
    variantes = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Suiza, Gratinada, Fugazzeta, Napolitana")
    guarniciones = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Puré de Papa, Papas Fritas...")
    puntos_coccion = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Cocido, Jugoso, A punto")
    rellenos = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Jamón y queso, Queso solo, Queso y tomate")
    # NUEVO CAMPO DE SALSAS:
    salsas = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Fileto, Blanca, Bolognesa (+800)")

    def __str__(self):
        return self.nombre

# ==========================================
# 4. PEDIDO: El "Ticket" general que agrupa toda la compra
# ==========================================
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
    
    # === DATOS DEL CLIENTE ===
    nombre_cliente = models.CharField(max_length=100, blank=True, null=True)
    telefono_cliente = models.CharField(max_length=20, blank=True, null=True)

    # === LOGÍSTICA DE ENTREGA Y PAGO (Agregados para la impresora) ===
    tipo_entrega = models.CharField(max_length=50, default='mostrador')
    numero_mesa = models.CharField(max_length=10, blank=True, null=True)
    tipo_pago = models.CharField(max_length=50, default='mercadopago')

    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name='pedidos', null=True)

    # 🔥 FLAG PARA LA TICKETERA LOCAL
    impreso_caja = models.BooleanField(default=False)

    def __str__(self):
        puesto_nombre = self.punto_venta.nombre if self.punto_venta else "General"
        return f"Pedido #{self.id} [{puesto_nombre}] - {self.get_estado_display()}"

    def get_mensaje_mostrador(self):
        if self.punto_venta:
            return f"Podés pasar a retirarlo directo por {self.punto_venta.nombre}. 🇸🇱"
        return "Podés pasar a retirarlo por el mostrador principal. 🇸🇱"


# ==========================================
# 5. DETALLE DEL PEDIDO: Los "renglones" adentro del ticket
# ==========================================
class DetallePedido(models.Model):
    pedido = models.ForeignKey(Pedido, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    # === LO QUE ELIGIÓ EL CLIENTE ===
    variante_elegida = models.CharField(max_length=100, blank=True, null=True)
    guarnicion_elegida = models.CharField(max_length=100, blank=True, null=True)
    punto_coccion_elegido = models.CharField(max_length=100, blank=True, null=True)
    relleno_elegido = models.CharField(max_length=100, blank=True, null=True)
    salsa_elegida = models.CharField(max_length=100, blank=True, null=True)
    precio_extra_salsa = models.DecimalField(max_digits=10, decimal_places=2, default=0) 
    
    def __str__(self):
        producto_nombre = self.producto.nombre if self.producto else "Producto Eliminado"
        detalle = f"{self.cantidad} x {producto_nombre}"
        
        # Juntamos todas las opciones para el mostrador
        opciones = []
        if self.variante_elegida: opciones.append(self.variante_elegida)
        if self.guarnicion_elegida: opciones.append(self.guarnicion_elegida)
        if self.punto_coccion_elegido: opciones.append(f"Punto: {self.punto_coccion_elegido}")
        if self.relleno_elegido: opciones.append(f"Relleno: {self.relleno_elegido}")
        if self.salsa_elegida: opciones.append(f"Salsa: {self.salsa_elegida}")
            
        if opciones:
            detalle += f" ({' | '.join(opciones)})"
            
        return f"{detalle} (Pedido #{self.pedido.id})"