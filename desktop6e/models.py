"""6E: cola inmutable local + acuses remotos. No duplica Pedido ni FacturaFiscal."""
import uuid
from django.db import models


class Desktop6eDevice(models.Model):
    id = models.BigAutoField(primary_key=True, serialize=False)
    # UUID de esta terminal, no del restaurante web; permanece en SQLite.
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Desktop6eSettings(models.Model):
    id = models.BigAutoField(primary_key=True, serialize=False)
    # Desactivado hasta desplegar servidor y aprobar prueba manual.
    created_at = models.DateTimeField(auto_now_add=True)
    enviar_automaticamente = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)


class Desktop6eOutbox(models.Model):
    event_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tipo = models.CharField(max_length=32)
    origen = models.CharField(max_length=110)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    status = models.CharField(max_length=12, default='pendiente', db_index=True)
    intentos = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=240, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['tipo', 'origen'], name='sf6e_outbox_origen_unico')]
        ordering = ['created_at', 'event_id']


class Desktop6eInbox(models.Model):
    # Solo se utiliza en Render, en otra base de datos totalmente independiente.
    event_id = models.UUIDField(primary_key=True, editable=False)
    device_id = models.UUIDField()
    installation_id = models.UUIDField()
    tipo = models.CharField(max_length=32)
    origen = models.CharField(max_length=110)
    payload = models.JSONField()
    digest = models.CharField(max_length=64)
    token_label = models.CharField(max_length=80, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['device_id', 'tipo', 'origen'], name='sf6e_inbox_origen_unico')]
        ordering = ['-received_at']

# STERAKFOOD_6F12A_MIRROR_MODEL
class Desktop6f12MesaMirror(models.Model):
    """Estado visible de mesas de una PC vinculada, nunca una venta."""
    device_id = models.UUIDField(primary_key=True, editable=False)
    installation_id = models.UUIDField()
    version = models.PositiveBigIntegerField(default=0)
    snapshot = models.JSONField(default=dict)
    digest = models.CharField(max_length=64)
    token_label = models.CharField(max_length=80, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Replica de mesas Desktop (solo lectura)'



# SF_6F12D_WEB_SHARED — Solo Neon WEB; Desktop mantiene su SQLite local.
class WebSharedSalon(models.Model):
    """Snapshot versionado del Salón WEB; siempre CAS antes de escribir."""
    id = models.BigAutoField(primary_key=True, serialize=False)
    version = models.PositiveBigIntegerField(default=0)
    datos = models.JSONField(default=dict)
    modificado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Mesas compartidas del Salón web'


# SF_6F12E_PILOTO_MODELS
class Desktop6f12SyncCheckpoint(models.Model):
    """Copia de referencia para merge 3 vías, local en SQLite."""
    inicializado = models.BooleanField(default=False)
    remote_version = models.PositiveBigIntegerField(default=0)
    base_snapshot = models.JSONField(default=dict)
    local_version = models.PositiveBigIntegerField(default=0)
    conflict = models.BooleanField(default=False)
    last_error = models.CharField(max_length=250, blank=True, default='')
    last_success = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Punto de sincronización 6F.12E'


class Desktop6f12ManagedDevice(models.Model):
    """Terminal ya importada al estado compartido Neon."""
    device_id = models.UUIDField(primary_key=True)
    installation_id = models.UUIDField()
    token_label = models.CharField(max_length=80)
    activated = models.BooleanField(default=False)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    cobro_central_verificado = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Terminal bajo piloto 6F.12E'



class SolicitudAnulacionSalon(models.Model):
    """Una solicitud de anulación para la caja que posee una cuenta local."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cuenta_id = models.UUIDField(db_index=True)
    mesa = models.CharField(max_length=10)
    device_id = models.UUIDField(db_index=True)
    installation_id = models.UUIDField()
    cuenta_hash = models.CharField(max_length=64)
    caja = models.CharField(max_length=80)
    operador = models.CharField(max_length=150)
    estado = models.CharField(max_length=12, default='pendiente', db_index=True)
    creada = models.DateTimeField(auto_now_add=True)
    vence = models.DateTimeField()
    observacion = models.CharField(max_length=240, blank=True)
    version_resultado = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['cuenta_id'], condition=models.Q(estado__in=('pendiente', 'procesando')),
            name='una_anulacion_remota_activa',
        )]



class SolicitudCobroSalon(models.Model):
    """Solicitud central y reserva persistente en la caja titular."""
    operacion_id = models.CharField(max_length=64, primary_key=True)
    cuenta_id = models.UUIDField(db_index=True)
    mesa = models.CharField(max_length=10)
    device_id = models.UUIDField(db_index=True)
    installation_id = models.UUIDField()
    cuenta_hash = models.CharField(max_length=64)
    caja = models.CharField(max_length=80)
    datos = models.JSONField(default=dict)
    respuesta = models.JSONField(default=dict)
    estado = models.CharField(max_length=12, default='pendiente', db_index=True)
    creada = models.DateTimeField(auto_now_add=True)
    vence = models.DateTimeField()
    observacion = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['cuenta_id'], condition=models.Q(estado__in=('pendiente', 'procesando')),
            name='un_cobro_remoto_activo',
        )]
