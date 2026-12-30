"""Módulos comerciales. Cada instalación conserva su propia base operativa."""
import uuid
from django.db import models


# STERAK-AUTORIZACIONES
class ModuleAuthorization(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    project = models.CharField(max_length=64)
    public_key = models.CharField(max_length=100)
    document = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)
    online = models.BooleanField(default=False)


# STOCK-ARTICULOS-Y-PROVEEDORES
class Article(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=60, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=100, blank=True)
    unit = models.CharField(max_length=12, choices=[(x, x.capitalize()) for x in ('unidad', 'kilo', 'gramo', 'litro', 'caja', 'paquete')])
    quantity = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    minimum = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    cost = models.DecimalField(max_digits=14, decimal_places=4, default=0)
    active = models.BooleanField(default=True)
    version = models.PositiveBigIntegerField(default=1)

    @property
    def low(self):
        return self.active and self.quantity <= self.minimum

    @property
    def value(self):
        return self.quantity * self.cost

    def __str__(self):
        return f'{self.code} · {self.name}'


class ProductLink(models.Model):
    # ID del catálogo web existente; Desktop traduce por RemoteObjectMap.
    product_id = models.PositiveBigIntegerField(primary_key=True)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='product_links')
    factor = models.DecimalField(max_digits=14, decimal_places=4)
    active = models.BooleanField(default=True)
    version = models.PositiveBigIntegerField(default=1)


class Supplier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    legal_name = models.CharField(max_length=160, blank=True)
    cuit = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=35, blank=True)
    whatsapp = models.CharField(max_length=35, blank=True)
    address = models.CharField(max_length=240, blank=True)
    active = models.BooleanField(default=True)
    version = models.PositiveBigIntegerField(default=1)

    def __str__(self):
        return self.name


class SupplierPrice(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    article = models.ForeignKey(Article, on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=14, decimal_places=4)
    created_at = models.DateTimeField()
    event = models.UUIDField(unique=True)

    class Meta:
        ordering = ['-created_at', '-pk']


class Purchase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    reference = models.CharField(max_length=100)
    created_at = models.DateTimeField()
    total = models.DecimalField(max_digits=18, decimal_places=2)
    paid = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    received_at = models.DateTimeField(null=True)
    version = models.PositiveBigIntegerField(default=1)
    attachment_name = models.CharField(max_length=100, blank=True)
    attachment = models.BinaryField(null=True)

    @property
    def balance(self):
        return self.total - self.paid


class PurchaseLine(models.Model):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name='lines')
    article = models.ForeignKey(Article, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=4)
    unit_price = models.DecimalField(max_digits=14, decimal_places=4)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['purchase', 'article'], name='stock_purchase_article_once')]


class SupplierPayment(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField()


# STOCK-MOVIMIENTOS-SINCRONIZACION
class StockEvent(models.Model):
    uid = models.UUIDField(unique=True, editable=False)
    sequence = models.PositiveBigIntegerField(null=True, unique=True)
    kind = models.CharField(max_length=32)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    actor = models.CharField(max_length=150)
    occurred_at = models.DateTimeField()
    status = models.CharField(max_length=12, default='pending', db_index=True)
    error = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ['pk']

    @property
    def kind_label(self):
        return {'article':'Artículo','link':'Vínculo POS','movement':'Movimiento','supplier':'Proveedor',
                'price':'Precio de compra','purchase':'Compra','receive':'Recepción','payment':'Pago',
                'sale':'Venta','return':'Devolución','cancel':'Anulación','review_cancel':'Conciliación'}.get(self.kind,self.kind)


class StockState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    cursor = models.PositiveBigIntegerField(default=0)
    installation = models.UUIDField(null=True)
    last_sync_at = models.DateTimeField(null=True)
    error = models.CharField(max_length=250, blank=True)


class Movement(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    event = models.UUIDField(db_index=True)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='movements')
    kind = models.CharField(max_length=20)
    quantity = models.DecimalField(max_digits=18, decimal_places=4)
    delta = models.DecimalField(max_digits=18, decimal_places=4)
    balance = models.DecimalField(max_digits=18, decimal_places=4)
    cost = models.DecimalField(max_digits=14, decimal_places=4)
    reference = models.CharField(max_length=160, blank=True)
    actor = models.CharField(max_length=150)
    created_at = models.DateTimeField(db_index=True)
    reverses = models.UUIDField(null=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    @property
    def kind_label(self):
        return {'merma_venta':'Pérdida de venta','anulado_devuelto':'Anulación con retorno','devolucion':'Devolución',
                'perdida':'Pérdida'}.get(self.kind,self.kind.capitalize())


class CancellationReview(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    article = models.ForeignKey(Article, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=4)
    reviewed = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    sold_movement = models.UUIDField(null=True)
    reference = models.CharField(max_length=160)
    created_at = models.DateTimeField()

    @property
    def remaining(self):
        return self.quantity - self.reviewed


# WHATSAPP-SESIONES-Y-COLA
class WhatsAppTable(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    token_digest = models.CharField(max_length=64, unique=True)
    account_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=10)
    sender = models.CharField(max_length=20, blank=True)
    expires_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True)


class WhatsAppDraft(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    table = models.ForeignKey(WhatsAppTable, on_delete=models.PROTECT)
    items = models.JSONField()
    code = models.CharField(max_length=12)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    state = models.CharField(max_length=20, default='draft')
    order = models.OneToOneField('pedidos.Pedido', on_delete=models.PROTECT, null=True)
    paid_order = models.ForeignKey('pedidos.Pedido', on_delete=models.PROTECT, null=True, related_name='whatsapp_consolidated_orders')


class WhatsAppEvent(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    provider_id = models.CharField(max_length=200, unique=True)
    sender = models.CharField(max_length=20, blank=True)
    text = models.TextField(blank=True)
    received_at = models.DateTimeField()
    state = models.CharField(max_length=16, default='pending', db_index=True)


class WhatsAppReply(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(WhatsAppEvent, on_delete=models.PROTECT)
    key = models.CharField(max_length=100, unique=True)
    body = models.JSONField()
    state = models.CharField(max_length=16, default='pending')
    remote_id = models.UUIDField(null=True)
    last_error = models.CharField(max_length=150, blank=True)

    @property
    def state_label(self):
        return {'pending':'Pendiente de enviar','queued':'En cola de Manage','sending':'Enviando',
                'retry':'Reintento programado','sent':'Aceptado por Meta','delivered':'Entregado','read':'Leído',
                'failed':'Error de envío','unknown':'Resultado incierto','cancelled':'Cancelado'}.get(self.state,self.state)


# QR_POR_MESA
class MesaQR(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    numero = models.PositiveSmallIntegerField(unique=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(numero__range=(1, 200)), name='qr_mesa_numero_valido'),
        ]


class PedidoMesaQR(models.Model):
    pedido = models.OneToOneField('pedidos.Pedido', on_delete=models.PROTECT, related_name='mesa_qr')
    cuenta = models.UUIDField(db_index=True)
