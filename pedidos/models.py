from datetime import time
from uuid import uuid4
# SISTEMA SM: modelos de datos del buffet
from django.db import models
from django.conf import settings
# ==========================================
# MODELO: PUNTO DE VENTA (Mostradores físicos)
# ==========================================
class PuntoVenta(models.Model):
    titulo_cabecera = models.CharField(max_length=80, blank=True, db_default='')
    nombre = models.CharField(max_length=50) # Ej: "Parrilla Cancha"
    slug = models.SlugField(max_length=50, unique=True) # ID amigable para la URL
    telefono = models.CharField(max_length=20, help_text="1169544042") # Teléfono para WhatsApp
    abierto = models.BooleanField(default=True) # Interruptor para pausar ventas
    ultimo_numero_pedido = models.PositiveBigIntegerField(default=0)
    serie_pedidos = models.PositiveBigIntegerField(db_default=0)
    horario_pedidos = models.JSONField(null=True, blank=True, default=None)
    apertura_hasta = models.DateTimeField(null=True, blank=True)
    @property
    def nombre_caja(self):
        return f'Caja {self.nombre}'

    def __str__(self):
        return self.nombre


class ImagenMostrador(models.Model):
    class Tipo(models.TextChoices):
        TARJETA = 'tarjeta', 'Foto de la tarjeta'
        CABECERA = 'cabecera', 'Foto de la cabecera'
        CARGA = 'carga', 'GIF de carga y espera'
        COCINA = 'cocina', 'GIF de preparación'
        PORTADA = 'portada', 'Portada de la carta'

    puesto = models.ForeignKey(PuntoVenta, on_delete=models.CASCADE, related_name='imagenes_carta')
    tipo = models.CharField(max_length=8, choices=Tipo.choices)
    contenido = models.BinaryField(editable=False)
    mime = models.CharField(max_length=16)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('puesto', 'tipo'), name='imagen_mostrador_unica'),
        ]
        indexes = [models.Index(fields=('tipo', 'puesto'), name='imagen_mostrador_tipo_idx')]
# ==========================================
# MODELO: CATEGORÍA (Para agrupar en el menú)
# ==========================================
class Categoria(models.Model):
    nombre = models.CharField(max_length=100) # Ej: "Pastas", "Bebidas"
    def __str__(self):
        return self.nombre
# ==========================================
# MODELO: PRODUCTO (Platos y bebidas)
# ==========================================
class Producto(models.Model):
    # Relaciones
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE, related_name='productos')
    puntos_venta = models.ManyToManyField(PuntoVenta, related_name='productos')
    # Datos básicos
    nombre = models.CharField(max_length=200)
    codigo_rapido = models.CharField(max_length=20, blank=True, null=True, help_text="Ej: 114 (Gaseosa), 216 (Milanesa)")
    descripcion = models.TextField(blank=True, null=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    disponible = models.BooleanField(default=True)
    # Producto destacado en la sección PROMOS del menú.
    # Se activa/desactiva desde el Dashboard.
    en_promocion = models.BooleanField(
        default=False,
        verbose_name="Mostrar en Promos",
    )
    imagen = models.ImageField(
        upload_to='productos_img/',
        null=True,
        blank=True,
    )
    # Opciones de personalización (Se muestran como selects en el Frontend)
    variantes = models.CharField(max_length=255, blank=True, null=True)
    guarniciones = models.CharField(max_length=255, blank=True, null=True)
    puntos_coccion = models.CharField(max_length=255, blank=True, null=True)
    rellenos = models.CharField(max_length=255, blank=True, null=True)
    # Opciones con precios dinámicos (El sistema busca el formato (+XXX))
    salsas = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Fileto, Bolognesa (+800)")
    adicionales = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Sin Limón, Con Limón (+500) | Normal, Cargado (+1500)")
    opcion_hielo = models.CharField(max_length=255, blank=True, null=True, help_text="Ej: Con Hielo, Sin Hielo")
    # 🔥 NUEVO CAMPO PARA ORDENAR EL MENÚ 🔥
    orden = models.IntegerField(default=0, help_text="Posición en el menú (1 va primero, 2 después, etc.)")
    # 🔥 ESTO LE DICE A DJANGO CÓMO ORDENARLOS AUTOMÁTICAMENTE 🔥
    class Meta:
        ordering = ['orden', 'nombre']
    def __str__(self):
        return self.nombre
# ==========================================
# MODELO: PEDIDO (El ticket general del cliente)
# ==========================================
class CategoriaMostrador(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='categorias_mostrador')
    puesto = models.ForeignKey(PuntoVenta, on_delete=models.CASCADE)
    categoria = models.ForeignKey(Categoria, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('producto', 'puesto', 'categoria'), name='categoria_mostrador_asignacion_unica'),
        ]


class Pedido(models.Model):
    ESTADOS_PEDIDO = [
        ('pendiente', 'Pendiente'),
        ('pendiente_confirmacion', 'Pendiente de confirmación'),
        ('rechazado', 'Rechazado'),
        ('pago_rechazado', 'Pago no aprobado'),
        ('preparacion', 'En Preparación'),
        ('listo', '¡Listo!'),
        ('cancelado', 'Cancelado'),
    ]
    # Metadatos del pedido
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ESTADOS_SIN_COCINA = ('pendiente_confirmacion', 'rechazado', 'pago_rechazado', 'cancelado')
    estado = models.CharField(max_length=24, choices=ESTADOS_PEDIDO, default='pendiente')
    mercado_pago_id = models.CharField(max_length=100, blank=True, null=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Datos del Cliente
    nombre_cliente = models.CharField(max_length=100, blank=True, null=True)
    telefono_cliente = models.CharField(max_length=20, blank=True, null=True)
    # Logística
    tipo_entrega = models.CharField(max_length=50, default='mostrador')
    numero_mesa = models.CharField(max_length=10, blank=True, null=True)
    # Guarda el mozo responsable cuando la venta proviene del POS de Salón.
    mozo = models.CharField(max_length=100, blank=True, default='')
    tipo_pago = models.CharField(max_length=50, default='mercadopago')
    punto_venta = models.ForeignKey(PuntoVenta, on_delete=models.PROTECT, related_name='pedidos', null=True)
    numero_mostrador = models.PositiveBigIntegerField(null=True, blank=True)
    serie_mostrador = models.PositiveBigIntegerField(db_default=0)
    # Flag para sistema de impresión local (Tickera)
    impreso_caja = models.BooleanField(default=False)
    # v155: sale retained in DB, but excluded from current POS reports after a manual cut.
    archivado_ventas = models.BooleanField(default=False, db_index=True)
    corte_ventas = models.ForeignKey(
        'CorteHistorialVentas', on_delete=models.PROTECT,
        related_name='pedidos_archivados', null=True, blank=True,
    )
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['punto_venta', 'serie_mostrador', 'numero_mostrador'],
                name='pedido_numero_por_serie',
            ),
        ]

    def __str__(self):
        puesto = self.punto_venta.nombre if self.punto_venta else "General"
        return f"Pedido #{self.id} [{puesto}] - {self.get_estado_display()}"
class CheckoutPedido(models.Model):
    pedido = models.OneToOneField(Pedido, on_delete=models.CASCADE, related_name='checkout_online')
    clave = models.CharField(max_length=64, unique=True, editable=False)
    sesion = models.CharField(max_length=64, editable=False)
    contacto = models.CharField(max_length=64, blank=True, editable=False)
    creado = models.DateTimeField(auto_now_add=True)
    whatsapp = models.CharField(max_length=15, blank=True)
    preferencia_mp = models.CharField(max_length=100, blank=True)
    reserva_preferencia_mp = models.DateTimeField(null=True, blank=True)
    actor_decision = models.CharField(max_length=80, blank=True)
    fecha_decision = models.DateTimeField(null=True, blank=True)
    ultima_consulta_mp = models.DateTimeField(null=True, blank=True)
    impresion = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['sesion', 'creado'], name='checkout_sesion_fecha'),
            models.Index(fields=['contacto', 'creado'], name='checkout_contacto_fecha'),
        ]


# Pedidos POS para llevar: metadata independiente y clave de idempotencia.
# El Pedido existente sigue siendo la fuente de productos, importes y estados.
class PedidoParaLlevar(models.Model):
    pedido = models.OneToOneField('Pedido', on_delete=models.CASCADE, related_name='para_llevar')
    solicitud_id = models.UUIDField(unique=True, db_index=True)
    observaciones = models.TextField(blank=True, default='')
    fecha_cobro = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Pedido para llevar'
        verbose_name_plural = 'Pedidos para llevar'

    def __str__(self):
        return f'Para llevar #{self.pedido_id}'


# ==========================================
# MODELO: DETALLE PEDIDO (Cada ítem dentro del ticket)
# ==========================================
class DetallePedido(models.Model):
    pedido = models.ForeignKey(Pedido, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2) # Precio base + extras sumados
    # Registro de lo que seleccionó el cliente para este ítem específico
    variante_elegida = models.CharField(max_length=100, blank=True, null=True)
    guarnicion_elegida = models.CharField(max_length=100, blank=True, null=True)
    punto_coccion_elegido = models.CharField(max_length=100, blank=True, null=True)
    relleno_elegido = models.CharField(max_length=100, blank=True, null=True)
    salsa_elegida = models.CharField(max_length=100, blank=True, null=True)
    adicional_elegido = models.CharField(max_length=100, blank=True, null=True)
    hielo_elegido = models.CharField(max_length=100, blank=True, null=True)
    # Atención alimentaria solicitada para ESTE plato. NO certifica que sea libre de gluten.
    aviso_celiaco = models.BooleanField(default=False)
    def __str__(self):
        nombre = self.producto.nombre if self.producto else "Producto Eliminado"
        return f"{self.cantidad} x {nombre} (Pedido #{self.pedido.id})"
    # ==========================================
# MODELO: CONFIGURACIÓN GLOBAL (Interruptor Maestro)
# ==========================================
class Configuracion(models.Model):
    buffet_habilitado = models.BooleanField(default=True, verbose_name="Aceptar pedidos online")
    descuento_efectivo_activo = models.BooleanField(default=True, verbose_name="Descuento en efectivo")
    descuento_efectivo_porcentaje = models.PositiveSmallIntegerField(default=10, verbose_name="Porcentaje de descuento")
    cierre_automatico_activo = models.BooleanField(default=False, verbose_name="Cierre automático")
    hora_cierre = models.TimeField(default=time(23, 0), verbose_name="Hora de cierre")
    mostrar_promociones = models.BooleanField(default=True, verbose_name="Mostrar promociones")
    mostrar_opiniones = models.BooleanField(default=True, verbose_name="Mostrar opiniones")
    mostrar_google_reviews = models.BooleanField(default=True, verbose_name="Mostrar Google Reviews")
    mostrar_bienvenida = models.BooleanField(default=False, verbose_name="Mostrar bienvenida")
    # Paso 4A: limita solo la grilla visible. Nunca elimina cuentas de mesas.
    numero_mesas_visibles = models.PositiveSmallIntegerField(default=100, verbose_name="Mesas visibles en Salón")
    salon_habilitado = models.BooleanField(default=True, verbose_name="Módulo Salón / Mesas")

    def __str__(self):
        return "Configuración del Buffet"

    class Meta:
        verbose_name_plural = "Configuración"


# ==========================================
# MODELO: MOZOS / PERSONAL DE SALÓN
# ==========================================
class Mozo(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


# ==========================================
# MODELO: OPINIONES PRIVADAS DE CLIENTES
# ==========================================
class OpinionCliente(models.Model):
    TIPO_CHOICES = [
        ('atencion', 'Atención'),
        ('comida', 'Comida'),
        ('demora', 'Demora'),
        ('otro', 'Otro'),
    ]

    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='atencion')
    mensaje = models.TextField()
    mesa = models.CharField(max_length=20, blank=True)
    nombre = models.CharField(max_length=100, blank=True)
    mozo = models.CharField(max_length=100, blank=True, default='')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    leida = models.BooleanField(default=False)

    class Meta:
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.fecha_creacion.strftime('%d/%m %H:%M')}"


# SAN MARTIN - CUENTAS CORRIENTES / COMPROBANTES DE DEUDA
# MODELO: CUENTAS CORRIENTES DE CLIENTES
# ==========================================
class CuentaCorriente(models.Model):
    sync_uid = models.UUIDField(default=uuid4, unique=True, editable=False, null=True)
    sync_importado = models.BooleanField(default=False, db_default=False, editable=False)
    nombre = models.CharField(max_length=120)
    telefono = models.CharField(max_length=30, blank=True, default='')
    nota = models.TextField(blank=True, default='')
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre']
        verbose_name = 'Cuenta corriente'
        verbose_name_plural = 'Cuentas corrientes'

    def __str__(self):
        return self.nombre

    @property
    def saldo_actual(self):
        total = self.movimientos.aggregate(total=models.Sum('monto')).get('total')
        return total or 0


class MovimientoCuentaCorriente(models.Model):
    sync_uid = models.UUIDField(default=uuid4, unique=True, editable=False, null=True)
    sync_importado = models.BooleanField(default=False, db_default=False, editable=False)
    TIPO_CHOICES = [
        ('consumo', 'Consumo'),
        ('pago', 'Pago'),
        ('favor', 'Dinero a favor'),
        ('ajuste', 'Ajuste manual'),
    ]

    cuenta = models.ForeignKey(
        CuentaCorriente,
        related_name='movimientos',
        on_delete=models.CASCADE,
    )
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='consumo')
    descripcion = models.CharField(max_length=180, blank=True, default='')
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    # Identificador único del cobro POS: evita duplicar deudas ante reintentos.
    operacion_id = models.CharField(max_length=64, blank=True, null=True, unique=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Movimiento de cuenta corriente'
        verbose_name_plural = 'Movimientos de cuentas corrientes'

    def __str__(self):
        return f'{self.cuenta.nombre} - {self.get_tipo_display()} - {self.monto}'


class BajaCuentaSincronizada(models.Model):
    sync_uid = models.UUIDField(unique=True, editable=False)
    registro = models.CharField(max_length=10, choices=[('cuenta', 'Cuenta'), ('movimiento', 'Movimiento')])
    fecha = models.DateTimeField(auto_now_add=True)


class ArqueoCajaDiario(models.Model):
    dia = models.DateField()
    mostrador = models.SlugField(max_length=50)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    fondo = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    retiros = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    ventas_efectivo = models.DecimalField(max_digits=12, decimal_places=2)
    contado = models.DecimalField(max_digits=12, decimal_places=2)
    nota = models.CharField(max_length=200, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('dia', 'mostrador'), name='arqueo_unico_por_dia_y_mostrador')]

    @property
    def esperado(self):
        return self.fondo + self.ventas_efectivo - self.retiros

    @property
    def diferencia(self):
        return self.contado - self.esperado


# SterakFood v105 - Comprobantes no fiscales de cuenta corriente y cola de caja
class ComprobanteCuentaCorriente(models.Model):
    cuenta = models.ForeignKey(CuentaCorriente, on_delete=models.CASCADE, related_name='comprobantes')
    movimiento = models.OneToOneField(
        MovimientoCuentaCorriente, related_name='comprobante_pos',
        on_delete=models.CASCADE, blank=True, null=True,
    )
    tipo = models.CharField(max_length=20, default='consumo')  # consumo / estado
    cliente_nombre = models.CharField(max_length=120)
    mesa = models.CharField(max_length=20, blank=True, default='')
    mozo = models.CharField(max_length=100, blank=True, default='')
    items = models.JSONField(default=list)  # Snapshot: no cambia si cambia el producto
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    saldo_anterior = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    saldo_posterior = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Comprobante de cuenta corriente'
        verbose_name_plural = 'Comprobantes de cuenta corriente'


class ImpresionComprobanteCuenta(models.Model):
    comprobante = models.ForeignKey(
        ComprobanteCuentaCorriente, on_delete=models.CASCADE, related_name='impresiones'
    )
    impreso = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_impreso = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['fecha_creacion', 'id']
        verbose_name = 'Impresión pendiente de cuenta'
        verbose_name_plural = 'Impresiones pendientes de cuenta'


# SAN MARTÍN v130: primera etapa de migración fiscal desde DTMaxNet.
# IMPORTANTE: estos modelos NO emiten facturas ni representan comprobantes autorizados.
class ConfiguracionFiscal(models.Model):
    """Datos públicos del emisor para preparar la futura integración con ARCA."""
    CONDICIONES_IVA = [
        ('ri', 'Responsable inscripto'),
        ('monotributo', 'Monotributista'),
        ('exento', 'Exento'),
        ('otro', 'Otra condición'),
    ]
    razon_social = models.CharField(max_length=180, blank=True, default='')
    cuit = models.CharField(max_length=11, blank=True, default='')
    condicion_iva = models.CharField(max_length=20, choices=CONDICIONES_IVA, default='ri')
    punto_venta_referencia = models.PositiveIntegerField(null=True, blank=True,
        help_text='Solo referencia del sistema anterior. No asigna ni habilita un punto de venta en ARCA.')
    domicilio_fiscal = models.CharField(max_length=220, blank=True, default='')
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuración fiscal (preparación)'
        verbose_name_plural = 'Configuración fiscal (preparación)'

    def __str__(self):
        return self.razon_social or 'Datos fiscales pendientes de confirmar'


class BorradorFiscal(models.Model):
    """Copia preliminar para auditoría; nunca una factura válida."""
    operacion_id = models.UUIDField(unique=True, editable=False)
    mesa = models.CharField(max_length=10)
    mozo = models.CharField(max_length=100, blank=True, default='')
    items = models.JSONField(default=list)
    total_estimado = models.DecimalField(max_digits=12, decimal_places=2)
    estado = models.CharField(max_length=20, default='borrador', editable=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Borrador fiscal NO EMITIDO'
        verbose_name_plural = 'Borradores fiscales NO EMITIDOS'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'Mesa {self.mesa} · BORRADOR SIN CAE #{self.pk}'


class RespaldoMesasLocal(models.Model):
    """Copia de emergencia de comandas abiertas de una unica terminal.

    Exclusivo del modo local. No reemplaza un futuro modelo multi-caja.
    """
    version = models.PositiveBigIntegerField(default=0)
    datos = models.JSONField(default=dict)
    modificado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Respaldo de mesas local'


# Replica de lectura de los pedidos QR recibidos en Render.
# NO crear Pedido ni DetallePedido locales: no contabilizar ventas dos veces.
class PedidoQRRemoto(models.Model):
    origen_id = models.PositiveBigIntegerField(unique=True)
    estado = models.CharField(max_length=20, blank=True)
    cliente = models.CharField(max_length=100, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    tipo_pago = models.CharField(max_length=50, blank=True)
    entrega = models.CharField(max_length=50, blank=True)
    mesa = models.CharField(max_length=10, blank=True)
    mostrador = models.CharField(max_length=80, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    fecha_remota = models.DateTimeField()
    productos = models.JSONField(default=list)
    ultima_consulta = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-fecha_remota', '-origen_id']


class EstadoSyncQR(models.Model):
    ultima_conexion = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.CharField(max_length=250, blank=True)
    ultima_cantidad = models.PositiveIntegerField(default=0)


# v155 - Each manual sales reset is recorded; NO sales or debtor data is deleted.
class CorteHistorialVentas(models.Model):
    fecha = models.DateTimeField(auto_now_add=True)
    cantidad_pedidos = models.PositiveIntegerField(default=0)
    total_archivado = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    origen = models.CharField(max_length=40, default='panel')
    mostrador = models.SlugField(max_length=50, blank=True, default='', db_default='')
    operacion_id = models.UUIDField(null=True, blank=True, unique=True)
    confirmado = models.BooleanField(default=True)
    candidatos_locales = models.JSONField(null=True, blank=True, editable=False)
    corte_remoto_id = models.PositiveBigIntegerField(null=True, blank=True)
    cantidad_remota = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-fecha', '-id']
        verbose_name = 'Reinicio de historial de ventas'
        verbose_name_plural = 'Reinicios de historial de ventas'

    def __str__(self):
        return f'Corte #{self.id} · {self.fecha:%d/%m/%Y %H:%M}'


class GestionSesion(models.Model):
    """Identifica una instalación o navegador mediante su sesión de Django."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    clave_sesion = models.CharField(max_length=40, unique=True, editable=False)
    dispositivo = models.CharField(max_length=80)
    creado = models.DateTimeField(auto_now_add=True)
    vence = models.DateTimeField(db_index=True)


class GestionSuscripcion(models.Model):
    sesion = models.ForeignKey(GestionSesion, on_delete=models.CASCADE, related_name='suscripciones')
    endpoint = models.URLField(max_length=500, unique=True)
    claves = models.JSONField()
    eventos = models.JSONField(default=list)
    creada = models.DateTimeField(auto_now=True)


class GestionAviso(models.Model):
    tipo = models.CharField(max_length=20)
    referencia = models.PositiveBigIntegerField()
    creado = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['tipo', 'referencia'], name='gestion_aviso_unico')]


class GestionEnvio(models.Model):
    aviso = models.ForeignKey(GestionAviso, on_delete=models.CASCADE)
    suscripcion = models.ForeignKey(GestionSuscripcion, on_delete=models.CASCADE)
    resultado = models.CharField(max_length=20, default='reservado')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['aviso', 'suscripcion'], name='gestion_envio_unico')]


# v157 - Configuración de la impresora del local. No se comparte con clientes.
class ConfiguracionImpresorasPOS(models.Model):
    nombre = models.CharField(max_length=80, default='Terminal principal')
    caja_windows = models.CharField(max_length=120, default='FACTURA_PYTHON')
    ip_cocina = models.GenericIPAddressField(protocol='IPv4', default='192.168.1.100')
    ip_barra = models.GenericIPAddressField(protocol='IPv4', default='192.168.1.101')
    ancho_ticket = models.PositiveSmallIntegerField(default=32)
    token_hash = models.CharField(max_length=64, blank=True, default='')
    actualizado = models.DateTimeField(auto_now=True)
    ultima_conexion = models.DateTimeField(blank=True, null=True)

    # STERAKFOOD_6F3_IMPRESORAS — rutas de impresión por sector
    caja_modo = models.CharField(max_length=10, default='windows')
    caja_ip = models.GenericIPAddressField(protocol='IPv4', blank=True, null=True, default=None)
    cocina_modo = models.CharField(max_length=10, default='tcp')
    cocina_windows = models.CharField(max_length=120, blank=True, default='')
    barra_modo = models.CharField(max_length=10, default='tcp')
    barra_windows = models.CharField(max_length=120, blank=True, default='')

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name = 'Configuración impresora POS'
        verbose_name_plural = 'Configuración impresoras POS'


# SAN MARTIN v145: libro de operaciones POS. En modo local es cola pendiente;
# en Render es constancia idempotente de operaciones ya aceptadas.
import uuid as _uuid_pos
class EventoSyncPOS(models.Model):
    id = models.UUIDField(primary_key=True, default=_uuid_pos.uuid4, editable=False)
    tipo = models.CharField(max_length=16)  # venta o producto
    payload = models.JSONField(default=dict)
    creado = models.DateTimeField(auto_now_add=True)
    enviado = models.BooleanField(default=False)
    enviado_en = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=240, blank=True, default='')

    class Meta:
        ordering = ['creado', 'id']
        verbose_name = 'Evento POS para sincronizar'


# Facturas fiscales reales: separado de los borradores y de la caja POS.
class FacturaFiscal(models.Model):
    ESTADOS = [
        ('pendiente', 'Pendiente de solicitar'),
        ('incierto', 'Verificar en ARCA antes de reintentar'),
        ('autorizada', 'Autorizada con CAE'),
        ('rechazada', 'Rechazada por ARCA'),
    ]
    borrador = models.OneToOneField('BorradorFiscal', on_delete=models.PROTECT, related_name='factura_real')
    estado = models.CharField(max_length=16, choices=ESTADOS, default='pendiente', db_index=True)
    entorno = models.CharField(max_length=20)
    cuit_emisor = models.CharField(max_length=11)
    punto_venta = models.PositiveIntegerField()
    tipo_comprobante = models.PositiveSmallIntegerField(default=6)
    numero = models.PositiveIntegerField(null=True, blank=True)
    fecha_comprobante = models.CharField(max_length=8, blank=True)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    neto_21 = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    iva_21 = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cae = models.CharField(max_length=20, blank=True)
    vencimiento_cae = models.CharField(max_length=8, blank=True)
    url_qr = models.TextField(blank=True)
    observaciones = models.TextField(blank=True)
    # 5J: información de receptor y origen inmutable asociada al CAE.
    receptor_tipo_documento = models.PositiveSmallIntegerField(default=99)
    receptor_numero_documento = models.CharField(max_length=20, default='0')
    receptor_condicion_iva = models.PositiveSmallIntegerField(default=5)
    receptor_nombre = models.CharField(max_length=150, blank=True, default='')
    origen = models.CharField(max_length=20, choices=[('salon','Salón'),('para_llevar','Para llevar')], default='salon')
    origen_pedido = models.ForeignKey('Pedido', on_delete=models.PROTECT, null=True, blank=True)
    impresion_confirmada = models.BooleanField(default=False, db_index=True)
    fecha_impresion = models.DateTimeField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-creado']
        constraints = [
            models.UniqueConstraint(fields=['entorno','cuit_emisor','punto_venta','tipo_comprobante','numero'],
                                    name='unica_factura_arca_numero'),
        ]

    def __str__(self):
        letra = {1:'A',6:'B',11:'C'}.get(self.tipo_comprobante, str(self.tipo_comprobante))
        return f"{self.entorno}: {letra}-{self.punto_venta:05d}-{(self.numero or 0):08d} {self.estado}"


class AnulacionSalon(models.Model):
    """Foto de una cuenta anulada antes de recibir dinero."""

    cuenta_id = models.UUIDField(primary_key=True, editable=False)
    mesa = models.CharField(max_length=10)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    items = models.JSONField()
    pedidos = models.JSONField(default=list)
    mozo = models.CharField(max_length=100, blank=True)
    operador = models.CharField(max_length=150)
    fecha = models.DateTimeField(db_index=True)
    turno = models.CharField(max_length=48)

    class Meta:
        ordering = ['-fecha', 'cuenta_id']


class OperacionCobroSalon(models.Model):
    """Registro idempotente de cierres de mesa (incluye cobros no fiados).

    No almacena datos privados del cliente ni reemplaza al Pedido contable.
    Evita duplicar la venta si la respuesta de Render se pierde al cobrar.
    """
    cuenta_pos_id = models.UUIDField(null=True, blank=True, db_index=True)
    operacion_id = models.CharField(max_length=64, primary_key=True)
    mesa = models.CharField(max_length=10)
    tipo_pago = models.CharField(max_length=30)
    firma = models.CharField(max_length=64)
    respuesta = models.JSONField(default=dict)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Cobro idempotente de salón'
        verbose_name_plural = 'Cobros idempotentes de salón'


# STERAK_2026_SALON_PLANO — distribución visual, NO contiene ventas ni comandas.
class DistribucionSalon(models.Model):
    """Coordenadas y forma por número de mesa. La web es la autoridad del plano."""
    id = models.BigAutoField(primary_key=True)
    modo = models.CharField(max_length=10, choices=[('cuadros', 'Cuadros'), ('plano', 'Plano')], default='cuadros')
    TAMANOS = [(v, nombre) for v, nombre in (
        ('automatico', 'Automático'), ('compacto', 'Compacto'), ('mediano', 'Mediano'), ('grande', 'Grande'))]
    tamano_numeradas = models.CharField(max_length=10, choices=TAMANOS, default='automatico')
    tamano_nombradas = models.CharField(max_length=10, choices=TAMANOS, default='automatico')
    mesas = models.JSONField(default=dict)
    version = models.PositiveBigIntegerField(default=0)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Distribución visual del salón'
        verbose_name_plural = 'Distribución visual del salón'


class WhatsAppAjustes(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    datos = models.JSONField(default=dict, blank=True)


class ComprobanteDigitalAccion(models.Model):
    creado = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=150)
    origen = models.CharField(max_length=20)
    referencia = models.CharField(max_length=60)
    formato = models.CharField(max_length=12)
    estado = models.CharField(max_length=24)
    destinatario_hash = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ['-creado', '-pk']

    @property
    def etiqueta_estado(self):
        return {'archivo_generado': 'Archivo generado', 'enlace_preparado': 'Enlace preparado',
                'enlace_abierto': 'Enlace abierto', 'selector_completado': 'Acción de compartir completada',
                'error': 'Error al generar'}.get(self.estado, self.estado)
