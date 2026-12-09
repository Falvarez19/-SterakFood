from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from desktop6c.models import RemoteObjectMap
from desktop6e.models import Desktop6eDevice,Desktop6f12SyncCheckpoint
from catalogo_r25 import data as D
from catalogo_r25.models import Binding,Control
from catalogo_r25.client import Remote,RemoteError,link_current,run_sync_r25,replay
from desktop6c.locking import sync_lock
from django.db import transaction

class Command(BaseCommand):
    help='Catálogo R25: plan sin cambios comerciales, activación explícita y diagnóstico.'
    def add_arguments(self,p):
        g=p.add_mutually_exclusive_group(required=True)
        g.add_argument('--status',action='store_true');g.add_argument('--plan',action='store_true');g.add_argument('--enable',action='store_true');g.add_argument('--pause',action='store_true');g.add_argument('--sync',action='store_true')
        g.add_argument('--prefer-local',metavar='TIPO:ID');g.add_argument('--prefer-remote',metavar='TIPO:ID');g.add_argument('--review-rejected',metavar='TIPO:ID')
    def handle(self,*args,**o):
        try:link=link_current()
        except ValueError as exc:raise CommandError(str(exc))
        c=Control.objects.filter(pk=1).first(); device=Desktop6eDevice.objects.filter(pk=1).first()
        self.stdout.write('=== CATALOGO R25 ===')
        self.stdout.write('Equipo: '+str(device.uid if device else 'NO REGISTRADO'))
        self.stdout.write('Activo: '+str(bool(c and c.enabled and c.installation==link.web_instance_id)))
        if o['status']:
            for k in D.KINDS:self.stdout.write(f'{k}: locales {len(D.ids(k))}; vinculados {Binding.objects.filter(kind=k,remote_id__isnull=False).count()}')
            for b in Binding.objects.exclude(error='')[:100]:self.stdout.write(f'REVISAR {b.kind}:{b.local_id}: {b.error}')
            for b in Binding.objects.filter(pending__isnull=False)[:100]:self.stdout.write(f'PENDIENTE {b.kind}:{b.local_id}')
            for p in D.Producto.objects.exclude(pk__in=RemoteObjectMap.objects.filter(kind='producto').values('local_id')):self.stdout.write(f'SIN MAPEO producto:{p.pk} {p.nombre}')
            ck=Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
            if ck:self.stdout.write(f'Mesas: local {ck.local_version}; remoto {ck.remote_version}; conflicto {ck.conflict}; {ck.last_error}')
            return
        if o['pause']:
            Control.objects.update_or_create(pk=1,defaults={'enabled':False,'installation':link.web_instance_id});self.stdout.write('Pausado. No se reactiva la descarga antigua.');return
        try:
            r=Remote(link)
            if o['plan'] or o['enable']:
                self.stdout.write('Consultando servidor central sin enviar cambios...')
                for k in D.KINDS:
                    remote=r.snapshot(k); self.stdout.write(f'{k}: SQLite {len(D.ids(k))}, Neon {len(remote)}')
                    if k in ('categoria','puesto','producto'):
                        mapped=set(RemoteObjectMap.objects.filter(kind=k).values_list('local_id',flat=True))
                        for lid in set(D.ids(k))-mapped:self.stdout.write(f'ALTA POSIBLE {k}:{lid} (se comprobaran duplicados)')
                        for lid,rid in RemoteObjectMap.objects.filter(kind=k).values_list('local_id','remote_id'):
                            try:local=D.read(k,lid,True)
                            except (ValueError,OSError):self.stdout.write(f'REVISAR {k}:{lid}: dependencia o archivo pendiente');continue
                            web=remote.get(rid)
                            if local!=web:
                                fields=sorted(f for f in set(local or {})|set(web or {}) if (local or {}).get(f)!=(web or {}).get(f))
                                self.stdout.write(f'DIFERENCIA {k}:{lid} -> {rid}: '+','.join(fields))
                    elif k in D.SINGLE:
                        try:local=D.read(k,1,True);web=remote.get(1)
                        except (ValueError,OSError):self.stdout.write(f'REVISAR {k}:1');continue
                        if local!=web:self.stdout.write(f'DIFERENCIA {k}:1 (se conserva hasta elegir origen)')
                if o['plan']:
                    self.stdout.write('PLAN OK: no se aplicaron cambios. Las diferencias de registros mapeados se conservarán para revisión.');return
                if c and c.installation!=link.web_instance_id and Binding.objects.exists():raise CommandError('No se puede reutilizar la cola para otro negocio.')
                Control.objects.update_or_create(pk=1,defaults={'enabled':True,'installation':link.web_instance_id});self.stdout.write('Activado. Ejecutá --sync o abrí Desktop.');return
            if not c or not c.enabled or c.installation!=link.web_instance_id:raise CommandError('Catálogo no activado; ejecutar primero --plan y --enable.')
            if o['review_rejected']:
                k,sep,lid=o['review_rejected'].partition(':')
                if not sep or k not in D.KINDS or not lid.isdecimal():raise CommandError('Registro inválido')
                with sync_lock(settings.DATA_DIR) as acquired:
                    if not acquired:raise CommandError('Sincronizador ocupado')
                    b=Binding.objects.get(kind=k,local_id=int(lid),pending__isnull=False)
                    try:replay(b,r);self.stdout.write('Acuse recuperado; se conserva el mapeo.');return
                    except RemoteError as exc:
                        if exc.status!=409 or r.confirmed(b.pending['operation']):raise CommandError('No hay prueba de rechazo definitivo; se conserva la cola.')
                    with transaction.atomic():
                        b=Binding.objects.get(pk=b.pk);b.pending=None;b.pending_blob=None;b.error='Rechazo confirmado; revisar la diferencia';b.save(update_fields=['pending','pending_blob','error'])
                    self.stdout.write('Operación rechazada sin acuse; cambios originales locales intactos. Revisá antes de volver a sincronizar.');return
            resolve=None
            if o['prefer_local'] or o['prefer_remote']:
                key=o['prefer_local'] or o['prefer_remote'];k,sep,lid=key.partition(':')
                    if k in ('plano', 'mozo') and getattr(settings, 'DESKTOP_INSTALL_NAME', ''):
                        raise CommandError('El plano y el personal se descargan desde la web.')
                if not sep or k not in D.KINDS or not lid.isdecimal() or not Binding.objects.filter(kind=k,local_id=int(lid),remote_id__isnull=False,pending__isnull=True).exists():raise CommandError('Registro no conciliable o con operación pendiente.')
                resolve=(key,'push' if o['prefer_local'] else 'pull')
            ok=run_sync_r25(resolve)
            self.stdout.write('OK' if ok else 'REVISAR: ejecutar --status. No se borraron registros por diferencias.')
        except CommandError:raise
        except Exception as exc:raise CommandError('No se pudo completar el comando ('+type(exc).__name__+'). Comprobá autorización, despliegue y conexión; no se imprime la credencial.') from None
