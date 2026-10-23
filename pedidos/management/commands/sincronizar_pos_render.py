"""Envío seguro de eventos POS locales a Render, con reintento e idempotencia."""
import json
import os
import time
from pathlib import Path
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from pedidos.models import EventoSyncPOS

DIR=Path(settings.BASE_DIR)/'datos_locales'
CONFIG=DIR/'sync_pos_config.json'
ESTADO=DIR/'sync_pos_status.json'
ENDPOINT='https://buffetclubsm.com.ar/api/sync/pos/'

def save_status(**kwargs):
    try:
        DIR.mkdir(parents=True,exist_ok=True)
        tmp=ESTADO.with_suffix('.tmp')
        tmp.write_text(json.dumps(kwargs,ensure_ascii=False),encoding='utf-8')
        os.replace(tmp,ESTADO)
    except OSError: pass

class Command(BaseCommand):
    help='Sincroniza ventas normales y cambios de catálogo del POS LOCAL hacia Render.'

    def add_arguments(self,p):
        p.add_argument('--continuo',action='store_true')
        p.add_argument('--intervalo',type=int,default=25)

    def handle(self,*args,**opts):
        if not getattr(settings,'SM_LOCAL_MODE',False):
            raise CommandError('Solo se puede ejecutar en la PC local')
        if not CONFIG.is_file():
            raise CommandError('Falta configurar la conexión con Render desde el lanzador')
        token=json.loads(CONFIG.read_text(encoding='utf-8')).get('token','')
        if not isinstance(token,str) or len(token)<32:
            raise CommandError('La clave POS no es válida')
        DIR.mkdir(exist_ok=True)
        lock=open(DIR/'sync_pos_worker.lock','a+b')
        try:
            lock.seek(0,2)
            if lock.tell()==0:
                lock.write(b'0');lock.flush()
            lock.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.stdout.write('El sincronizador POS ya está funcionando')
            lock.close();return
        ultima_descarga=0
        while True:
            error=''
            pendientes=EventoSyncPOS.objects.filter(enviado=False).count()
            # Priorizar ventas: conflictos de catálogo no frenan dinero por sincronizar.
            for op in EventoSyncPOS.objects.filter(enviado=False).order_by('creado','id')[:80]:
                try:
                    response=requests.post(
                        ENDPOINT,json={'id':str(op.pk),'tipo':op.tipo,'payload':op.payload},
                        headers={'X-SM-POS-TOKEN':token},timeout=(5,20),allow_redirects=False
                    )
                    if response.status_code!=200 or response.json().get('status')!='ok':
                        raise ValueError(f'Render respondió HTTP {response.status_code}: {response.text[:120]}')
                    op.enviado=True;op.enviado_en=timezone.now();op.error=''
                    op.save(update_fields=['enviado','enviado_en','error'])
                except (requests.RequestException,ValueError,KeyError) as ex:
                    error=f'{type(ex).__name__}: {str(ex)[:180]}'
                    op.error=error[:240];op.save(update_fields=['error'])
                    # Un conflicto (HTTP 409) permanece pendiente para resolver
                    # manualmente, pero no debe impedir sincronizar ventas posteriores.
                    # Una falla de conectividad o autenticación detiene el lote.
                    if 'HTTP 409:' not in error:
                        break
            pendientes=EventoSyncPOS.objects.filter(enviado=False).count()
            save_status(ok=not error,pendientes=pendientes,error=error,
                        ultima_revision=timezone.now().isoformat())
            if error: self.stderr.write(f'Sync POS pendiente: {error}')
            # Los precios del catálogo se descargan en forma conservadora:
            # solo si no hay mesas abiertas ni cambios locales pendientes.
            # Se ejecuta también en una sincronización puntual de arranque.
            try:
                if time.monotonic()-ultima_descarga < 300: raise StopIteration()
                ultima_descarga=time.monotonic()
                from django.core.management import call_command
                from io import StringIO
                salida=StringIO()
                call_command('actualizar_catalogo_pos_local',stdout=salida)
            except StopIteration:
                pass
            except Exception as exc:
                self.stderr.write('Actualización de catálogo diferida: '+str(exc)[:180])
            if not opts['continuo']: break
            time.sleep(max(15,min(300,opts['intervalo'])))
