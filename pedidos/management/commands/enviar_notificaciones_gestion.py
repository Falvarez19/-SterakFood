"""Despacha una tanda de avisos fuera de la solicitud de caja o del pedido."""
import json
from datetime import timedelta

import requests
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.utils import timezone

from pedidos.gestion.push import habilitado
from pedidos.models import GestionAviso, GestionEnvio, GestionSesion, GestionSuscripcion


class TransportePush(requests.Session):
    def post(self, url, **kwargs):
        # El proveedor debe ser el destino final registrado por el navegador.
        return super().post(url, **{**kwargs, 'allow_redirects': False})


class Command(BaseCommand):
    help = 'Envía Web Push de SM Gestión a los dispositivos autorizados.'

    def handle(self, *args, **options):
        if not habilitado():
            self.stdout.write('Notificaciones de Gestión deshabilitadas.')
            return
        from pywebpush import WebPushException, webpush

        ahora = timezone.now()
        activas = Session.objects.filter(expire_date__gt=ahora).values('session_key')
        GestionSesion.objects.exclude(clave_sesion__in=activas).delete()
        vigentes = GestionAviso.objects.filter(creado__gt=ahora - timedelta(hours=2))
        dispositivos = GestionSuscripcion.objects.filter(
            sesion__usuario__is_superuser=True, sesion__usuario__is_active=True)
        entregados = fallidos = 0
        with TransportePush() as transporte:
            for dispositivo in dispositivos.iterator():
                avisos = (vigentes.filter(creado__gte=dispositivo.creada, tipo__in=dispositivo.eventos)
                          .exclude(gestionenvio__suscripcion=dispositivo).order_by('pk')[:200])
                for aviso in avisos:
                    envio, nuevo = GestionEnvio.objects.get_or_create(aviso=aviso, suscripcion=dispositivo)
                    if not nuevo:
                        continue
                    try:
                        webpush(
                            {'endpoint': dispositivo.endpoint, 'keys': dispositivo.claves},
                            data=json.dumps({'tipo': aviso.tipo, 'id': aviso.pk}),
                            vapid_private_key=settings.SM_VAPID_PRIVADA,
                            vapid_claims={'sub': settings.SM_VAPID_CONTACTO}, ttl=900,
                            timeout=6, requests_session=transporte,
                        )
                        envio.resultado = 'enviado'
                        entregados += 1
                    except WebPushException as exc:
                        if exc.response is not None and exc.response.status_code in (404, 410):
                            dispositivo.delete()
                            break
                        envio.resultado = 'rechazado'
                        fallidos += 1
                    except (requests.RequestException, ValueError):
                        envio.resultado = 'fallido'
                        fallidos += 1
                    envio.save(update_fields=['resultado'])
        self.stdout.write(f'Web Push: {entregados} aceptados, {fallidos} fallidos.')
