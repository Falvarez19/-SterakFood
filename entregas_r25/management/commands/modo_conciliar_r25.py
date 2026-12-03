"""Explicit read-only MODO sandbox check. No endpoint or production access."""
import os
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from entregas_r25 import integraciones_vault as vault, modo_conciliacion as modo
from entregas_r25.models import IntegracionPago
from marca.models import MarcaNegocio


class Command(BaseCommand):
    help='R25G7C: conciliación aislada MODO. Sin argumentos no lee DB ni conecta.'

    def add_arguments(self,parser):
        parser.add_argument('--consultar',action='store_true')
        parser.add_argument('--confirmar',default='')
        parser.add_argument('--id',default='')
        parser.add_argument('--referencia',default='')
        parser.add_argument('--destinatario',default='')
        parser.add_argument('--notificacion',default='')

    def handle(self,*args,**opts):
        if not opts['consultar']:
            self.stdout.write('PLAN: verificar JWS, consulta GET de preproducción, ARS 500, ID y destinatario. Sin pedidos ni cobros.')
            return
        if (getattr(settings,'STERAK_DESKTOP_MODE',False) or os.environ.get('SF_MODO_PREPROD_TEST')!='1' or opts['confirmar']!='MODO_PREPROD'):
            raise CommandError('Solo servidor web de prueba y autorización explícita.')
        try:
            ident=modo.request_id(opts['id'])
            if not opts['notificacion'] or not opts['referencia'] or not opts['destinatario']:
                raise ValueError('Faltan notificación original, referencia o destinatario esperado.')
            with Path(opts['notificacion']).open('rb') as f:
                raw=f.read(modo.LIMIT+1)
            modo.parse(raw)
            row=IntegracionPago.objects.filter(pk='modo',cuenta='v2-preprod',vence__gt=timezone.now()).first()
            brand=MarcaNegocio.objects.filter(pk=1).first()
            if not row or not brand:
                raise ValueError('Verificá primero las credenciales de preproducción en Mi negocio.')
            data=vault.unseal(row.secreto)
            if data.get('entorno')!='preprod' or data.get('api')!='v2':
                raise ValueError('Solo preproducción.')
            event=modo.verificar_firma(raw,modo.cargar_claves(brand.nombre))
            remote=modo.consultar(data,ident,brand.nombre)
            result=modo.conciliar(event,remote,ident=ident,referencia=opts['referencia'],importe='500.00',destinatario=opts['destinatario'])
        except OSError:
            raise CommandError('No se pudo leer la notificación de prueba.') from None
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(result['estado']+' | '+result['importe']+' ARS | '+result['id'])
        self.stdout.write('Sin modificaciones de pedidos, ventas, caja o impresión.')
