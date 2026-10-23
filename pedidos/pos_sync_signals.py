"""Encola cambios de catálogo solo en modo local; nunca replica fixtures ni creaciones."""
from django.conf import settings
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Producto, EventoSyncPOS

FIELDS = ('nombre', 'codigo_rapido', 'precio', 'disponible')

@receiver(pre_save, sender=Producto, dispatch_uid='sm_pos_pre_producto_145')
def pre_guardar_producto(sender, instance, raw=False, **kwargs):
    if not getattr(settings,'SM_LOCAL_MODE', False) or raw or not instance.pk:
        return
    anterior = Producto.objects.filter(pk=instance.pk).values(*FIELDS).first()
    instance._sm_pos_anterior = anterior

@receiver(post_save, sender=Producto, dispatch_uid='sm_pos_post_producto_145')
def post_guardar_producto(sender, instance, created=False, raw=False, **kwargs):
    if not getattr(settings,'SM_LOCAL_MODE', False) or raw or created:
        return
    anterior = getattr(instance, '_sm_pos_anterior', None)
    if anterior is None:
        return
    def serializar(datos):
        return {k:(str(datos[k]) if k=='precio' else datos[k]) for k in FIELDS}
    antes=serializar(anterior)
    despues=serializar({k:getattr(instance,k) for k in FIELDS})
    if antes != despues:
        EventoSyncPOS.objects.create(tipo='producto', payload={
            'producto_id':instance.pk, 'antes':antes, 'despues':despues
        })
