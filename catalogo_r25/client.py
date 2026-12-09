"""Persistent catalog journal, independent of sales and tables."""
import json,uuid
from django.conf import settings
from django.db import transaction,DatabaseError
from django.utils import timezone
import requests
from desktop6c.models import DesktopLink,RemoteObjectMap,DesktopSyncEvent
from desktop6c.security import clean_server_url,decrypt_token,TOKEN_RE
from desktop6c.locking import sync_lock
from desktop6e.models import Desktop6eDevice
from .models import Binding,Control
from .decision import decide
from . import data as D

class RemoteError(RuntimeError):
    def __init__(self,status):self.status=status;super().__init__('Servidor catálogo HTTP '+str(status))

class Remote:
    def __init__(self,link,session=None):
        self.session=session
        self.link=link; self.base=clean_server_url(link.server_url)+'/desktop/api/v1/catalogo-r25/'
        device=Desktop6eDevice.objects.filter(pk=1).first()
        if not device:raise ValueError('Equipo no registrado')
        token=decrypt_token(link.token_ciphertext)
        if not TOKEN_RE.fullmatch(token):raise ValueError('Credencial inválida')
        self.headers={'Authorization':'Bearer '+token,'X-Sterak-Device':str(device.uid),'X-Sterak-Installation':str(link.web_instance_id),'Accept':'application/json'}
    def request(self,method,url,limit,**kwargs):
        send = self.session.request if self.session is not None else requests.request
        with send(method,url,headers=self.headers,timeout=(6,35),allow_redirects=False,stream=True,**kwargs) as r:
            if r.status_code!=200:raise RemoteError(r.status_code)
            b=bytearray()
            for chunk in r.iter_content(65536):
                b.extend(chunk)
                if len(b)>limit:raise ValueError('Respuesta demasiado grande')
            return bytes(b)
    def snapshot(self,kind):
        result=json.loads(self.request('GET',self.base,12*1024*1024,params={'kind':kind}))
        if result.get('schema')!=1 or result.get('installation')!=str(self.link.web_instance_id) or result.get('kind')!=kind or not isinstance(result.get('rows'),dict) or len(result['rows'])>5000:raise ValueError('Respuesta de otro negocio o incompatible')
        rows={}
        for key,value in result['rows'].items():
            if not key.isascii() or not key.isdecimal() or not 0<int(key)<2**63 or not isinstance(value,dict):raise ValueError('Identificador remoto inválido')
            D.validate(kind,value)
            if kind in D.ASSETS and (set(value)!={'sha'} or not isinstance(value['sha'],str) or (value['sha'] and (len(value['sha'])!=64 or any(c not in '0123456789abcdef' for c in value['sha'])))):raise ValueError('Huella inválida')
            rows[int(key)]=value
        return rows
    def send(self,pending,raw):
        files={'payload':(None,json.dumps(pending,ensure_ascii=False))}
        if raw:files['asset']=('image.bin',raw,'application/octet-stream')
        result=json.loads(self.request('POST',self.base,250000,files=files))
        if result.get('schema')!=1 or result.get('installation')!=str(self.link.web_instance_id) or result.get('operation')!=pending['operation'] or type(result.get('remote_id'))is not int or result['remote_id']<1 or result.get('value')!=pending['value'] or (pending['remote_id'] is not None and result['remote_id']!=pending['remote_id']):raise ValueError('Acuse incompatible; no se modifica el mapeo')
        return result
    def confirmed(self,operation):
        result=json.loads(self.request('GET',self.base,250000,params={'operation':operation}))
        if result.get('installation')!=str(self.link.web_instance_id) or result.get('operation')!=operation or type(result.get('confirmed')) is not bool:raise ValueError('Acuse incompatible')
        return result['confirmed']
    def image(self,kind,rid,value):
        raw=self.request('GET',self.base+'asset/'+kind+'/'+str(rid)+'/',D.ASSETS[kind][2]);D.validate_blob(kind,value,raw);return raw

def link_current():
    if not getattr(settings,'STERAK_DESKTOP_MODE',False):raise ValueError('Solo Desktop')
    link=DesktopLink.objects.first()
    if not link:raise ValueError('Desktop no vinculado')
    return link

def map_binding(kind,lid,rid):
    if kind in ('categoria','puesto','producto'):
        # No reassigning a mapping owned by another record.
        if RemoteObjectMap.objects.filter(kind=kind,remote_id=rid).exclude(local_id=lid).exists() or RemoteObjectMap.objects.filter(kind=kind,local_id=lid).exclude(remote_id=rid).exists():raise ValueError('Mapeo incompatible')
        RemoteObjectMap.objects.get_or_create(kind=kind,remote_id=rid,defaults={'local_id':lid})

def initialize(kind,remote):
    if kind in ('categoria','puesto','producto'):
        for lid,rid in RemoteObjectMap.objects.filter(kind=kind).values_list('local_id','remote_id'):
            b,_=Binding.objects.get_or_create(kind=kind,local_id=lid,defaults={'remote_id':rid})
            if b.remote_id!=rid:raise ValueError('Mapeo existente incompatible')
    if kind in D.SINGLE and (D.ids(kind) or remote):
        Binding.objects.get_or_create(kind=kind,local_id=1,defaults={'remote_id':1})
    if kind=='foto':
        for parent in Binding.objects.filter(kind='producto',remote_id__isnull=False):
            Binding.objects.get_or_create(kind=kind,local_id=parent.local_id,defaults={'remote_id':parent.remote_id})
    if kind=='mozo':
        # Only exact identity for pre-existing personnel, never fuzzy matching.
        for lid in D.ids(kind):
            if Binding.objects.filter(kind=kind,local_id=lid).exists():continue
            value=D.read(kind,lid)
            matches=[rid for rid,v in remote.items() if v==value and not Binding.objects.filter(kind=kind,remote_id=rid).exists()]
            if len(matches)==1:Binding.objects.create(kind=kind,local_id=lid,remote_id=matches[0])
    if kind not in D.ASSETS:
        for lid in D.ids(kind):Binding.objects.get_or_create(kind=kind,local_id=lid)

def done(b,local,remote):
    b.initialized=True;b.base_local=local;b.base_remote=remote;b.pending=None;b.pending_blob=None;b.error='';b.save()

def new_asset_baselines(kind,lid,rid):
    # A freshly created product/brand starts with empty images on the new side.
    empty={'sha':''}
    for k,(parent,_,__) in D.ASSETS.items():
        if parent==kind:
            Binding.objects.get_or_create(kind=k,local_id=lid,defaults={'remote_id':rid,'initialized':True,'base_local':empty,'base_remote':empty})

def replay(b,remote):
    if not b.pending:return
    pending=b.pending; result=remote.send(pending,bytes(b.pending_blob or b''));rid=result['remote_id']
    with transaction.atomic():
        b=Binding.objects.get(pk=b.pk)
        if b.pending!=pending:raise ValueError('La operación local cambió')
        was_new=pending['expected'] is None
        map_binding(b.kind,b.local_id,rid)
        b.remote_id=rid
        done(b,pending['value'],result['value'])
        if was_new:new_asset_baselines(b.kind,b.local_id,rid)

def push(b,local,current,remote):
    # Immutable operation and bytes persisted BEFORE network I/O.
    with transaction.atomic():
        b=Binding.objects.get(pk=b.pk)
        if b.pending:raise ValueError('Operación pendiente')
        if D.read(b.kind,b.local_id,True)!=local:raise ValueError('Registro local cambió; reintentar')
        raw=b''
        if b.kind in D.ASSETS:
            row=D.model(b.kind).objects.get(pk=b.local_id);raw=D.asset_bytes(b.kind,row);D.validate_blob(b.kind,local,raw)
        b.pending={'schema':1,'operation':str(uuid.uuid4()),'kind':b.kind,'remote_id':b.remote_id,'expected':current,'value':local}
        b.pending_blob=raw or None;b.save(update_fields=['pending','pending_blob'])
    replay(b,remote)

def pull(b,local,current,remote):
    raw=remote.image(b.kind,b.remote_id,current) if b.kind in D.ASSETS else b''
    with transaction.atomic():
        b=Binding.objects.get(pk=b.pk)
        if b.pending or D.read(b.kind,b.local_id,True)!=local:raise ValueError('Registro local cambió; reintentar')
        lid=D.apply(b.kind,b.local_id,current,raw,local=True)
        if lid!=b.local_id:raise ValueError('Identidad local cambió')
        done(b,D.read(b.kind,lid,True),current)

def import_row(kind,rid,current,remote):
    if kind in D.ASSETS:return # parent import created the binding
    with transaction.atomic():
        if Binding.objects.filter(kind=kind,remote_id=rid).exists():return
        lid=D.apply(kind,1 if kind in D.SINGLE else None,current,local=True)
        map_binding(kind,lid,rid)
        b=Binding.objects.create(kind=kind,local_id=lid,remote_id=rid)
        done(b,D.read(kind,lid,True),current);new_asset_baselines(kind,lid,rid)

def cycle(remote,resolve=None):
    issues=[]
    for kind in D.KINDS:
        if kind in ('plano', 'mozo') and getattr(settings, 'DESKTOP_INSTALL_NAME', ''):
            continue
        # Resolve pending creates before considering remote-only records; never import
        # a remote record whose create acknowledgment may have been lost.
        pending_failed=False
        for b in Binding.objects.filter(kind=kind,pending__isnull=False):
            try:replay(b,remote)
            except (RemoteError,ValueError,requests.RequestException,DatabaseError,OSError) as exc:
                b.error='Operación pendiente; requiere revisión' if isinstance(exc,RemoteError) and exc.status==409 else 'Operación pendiente; reintentar'
                b.save(update_fields=['error']);issues.append(f'{kind}:{b.local_id} {b.error}');pending_failed=True
        if pending_failed:continue
        try:rows=remote.snapshot(kind);initialize(kind,rows)
        except (RemoteError,ValueError,requests.RequestException,DatabaseError,OSError) as exc:
            issues.append(f'{kind}: no disponible ({type(exc).__name__})');continue
        # Only one kind at a time, parents first. Existing edits do not disappear.
        for b in Binding.objects.filter(kind=kind).order_by('local_id'):
            try:
                local=D.read(kind,b.local_id,True);current=rows.get(b.remote_id)
                action=decide(local,current,b.base_local,b.base_remote,b.initialized)
                if resolve and resolve[0]==f'{kind}:{b.local_id}' and local is not None and current is not None and not b.pending:action=resolve[1]
                if action=='equal':done(b,local,current)
                elif action in ('push','create_remote'):
                    push(b,local,current,remote)
                    # prevent same cycle import of new remote ID (not present in old snapshot anyway)
                elif action in ('pull','create_local'):pull(b,local,current,remote)
                else:
                    b.error='Diferencia inicial, edición simultánea o baja; revisar';b.save(update_fields=['error']);issues.append(f'{kind}:{b.local_id} {b.error}')
            except (RemoteError,ValueError,requests.RequestException,DatabaseError,OSError) as exc:
                b.error='Pendiente de catálogo o conciliación ('+type(exc).__name__+')';b.save(update_fields=['error']);issues.append(f'{kind}:{b.local_id} {b.error}')
        mapped=set(Binding.objects.filter(kind=kind,remote_id__isnull=False).values_list('remote_id',flat=True))
        for rid in sorted(set(rows)-mapped):
            # If an upload failed ambiguously, do not import the same entity as a new local record.
            if Binding.objects.filter(kind=kind,pending__isnull=False).exists():break
            try:import_row(kind,rid,rows[rid],remote)
            except (ValueError,DatabaseError,OSError) as exc:issues.append(f'{kind}: remoto {rid} requiere revisión ({type(exc).__name__})')
    return issues

def run_sync_r25(resolve=None):
    link=link_current();c=Control.objects.filter(pk=1,enabled=True,installation=link.web_instance_id).first()
    if not c:return False
    with sync_lock(settings.DATA_DIR) as acquired:
        if not acquired:return False
        try:
            # Reutilizar conexiones HTTPS dentro de un único ciclo, nunca entre negocios.
            with requests.Session() as session:
                issues=cycle(Remote(link,session=session),resolve)
        except (RemoteError,ValueError,requests.RequestException,DatabaseError,OSError) as exc:issues=['Sincronización pendiente ('+type(exc).__name__+')']
        summary=('Catálogo bidireccional R25 OK' if not issues else f'Catálogo R25: {len(issues)} pendientes; revisar catalogo_r25 --status')
        link.last_error=summary if issues else ''
        if not issues:link.last_sync_at=timezone.now()
        link.save(update_fields=['last_error','last_sync_at'])
        DesktopSyncEvent.objects.create(ok=not issues,summary=summary,products_count=D.Producto.objects.count())
        return not issues
