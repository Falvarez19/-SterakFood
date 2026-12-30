from django.db import models

class Contacto(models.Model):
    telefono = models.CharField(max_length=20, primary_key=True)
    nombre = models.CharField(max_length=100)
    direccion = models.CharField(max_length=240, blank=True)
    piso_depto = models.CharField(max_length=40, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

class Entrega(models.Model):
    id = models.BigAutoField(primary_key=True)
    pedido = models.OneToOneField('pedidos.Pedido', on_delete=models.CASCADE, related_name='entrega_r25')
    modalidad = models.CharField(max_length=12, choices=[('retiro','Retiro'),('domicilio','Domicilio')])
    direccion = models.CharField(max_length=240, blank=True)
    piso_depto = models.CharField(max_length=40, blank=True)
    envio = models.DecimalField(max_digits=10, decimal_places=2, default=0)


class PreferenciasEntrega(models.Model):
    # Una configuración por base de datos del negocio.
    id = models.BigAutoField(primary_key=True)
    retiro = models.BooleanField(default=True)
    domicilio = models.BooleanField(default=False)


# R25G4_PAGOS
class PreferenciasPago(models.Model):
    id = models.BigAutoField(primary_key=True)
    mercadopago = models.BooleanField(default=True)
    efectivo = models.BooleanField(default=True)
    mostrar_modo = models.BooleanField(default=False)
class AjustesTicketEfectivo(models.Model):
    id = models.BigAutoField(primary_key=True)
    activo = models.BooleanField(default=False)

# R25G5_INTEGRACIONES
class IntegracionPago(models.Model):
    proveedor = models.CharField(max_length=15, primary_key=True, choices=[('mercadopago','Mercado Pago'),('modo','MODO')])
    secreto = models.BinaryField(editable=False)
    cuenta = models.CharField(max_length=80, blank=True, default='')
    origen = models.CharField(max_length=10, choices=[('manual','Manual'),('oauth','OAuth')])
    verificado = models.BooleanField(default=False)
    vence = models.DateTimeField(null=True, blank=True)
    actualizado = models.DateTimeField(auto_now=True)


class IntentoOAuthPago(models.Model):
    estado_hash = models.CharField(max_length=64, primary_key=True)
    sesion_hash = models.CharField(max_length=64)
    propietario_id = models.CharField(max_length=80)
    secreto = models.BinaryField(editable=False)
    vence = models.DateTimeField(db_index=True)

# STERAK_R25G8_AGENDA
class ContactSyncControl(models.Model):
    id = models.BigAutoField(primary_key=True)
    installation = models.UUIDField()
    enabled = models.BooleanField(default=False)
    last_result = models.CharField(max_length=250, blank=True, default='')
    last_run = models.DateTimeField(null=True, blank=True)


class ContactSyncBase(models.Model):
    id = models.BigAutoField(primary_key=True)
    installation = models.UUIDField()
    telefono = models.CharField(max_length=20)
    digest = models.CharField(max_length=64, null=True, blank=True)
    conflict = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=('installation', 'telefono'), name='r25_agenda_unique')]
