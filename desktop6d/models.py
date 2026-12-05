"""Cola de impresión exclusiva del SQLite local; no va a Render en 6D."""
from django.db import models


class ImpresionLocal6D(models.Model):
    TIPOS = [('pedido', 'Pedido'), ('cuenta', 'Comprobante cuenta corriente')]
    DESTINOS = [('cocina', 'Cocina'), ('barra', 'Barra'), ('caja', 'Caja')]
    ESTADOS = [('pendiente', 'Pendiente'), ('enviando', 'Enviando'),
               ('enviado', 'Enviado a dispositivo'), ('incierto', 'Resultado incierto')]
    tipo = models.CharField(max_length=12, choices=TIPOS)
    referencia_id = models.PositiveIntegerField()
    destino = models.CharField(max_length=32, choices=DESTINOS)
    comanda_b64 = models.TextField(blank=True, default='')  # R17.5B: contenido congelado al crear el pedido.
    nombre_destino = models.CharField(max_length=80, blank=True, default='')
    estado = models.CharField(max_length=10, choices=ESTADOS, default='pendiente')
    intentos = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.CharField(max_length=400, blank=True, default='')
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['tipo', 'referencia_id', 'destino'], name='desktop6d_impresion_unica')]
        ordering = ['-actualizado']


class AjustesDesktop6D(models.Model):
    # Habilitación explícita; no activamos ticketeras automáticamente al instalar.
    impresion_activa = models.BooleanField(default=False)
    ruteo_activo = models.BooleanField(default=False)
    rutas_categorias = models.JSONField(default=dict, blank=True)
    actualizado = models.DateTimeField(auto_now=True)


class ImpresoraAdicional(models.Model):
    """Inventario local; destino opcional de comandas R17.5B."""
    id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=80, unique=True)
    modo = models.CharField(max_length=10, choices=[('windows','Windows'),('tcp','Red / Wi-Fi')])
    cola_windows = models.CharField(max_length=120, blank=True, default='')
    ip = models.GenericIPAddressField(protocol='IPv4', null=True, blank=True)
    ancho = models.PositiveSmallIntegerField(default=80, choices=[(58,'58 mm'),(80,'80 mm')])
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre']
