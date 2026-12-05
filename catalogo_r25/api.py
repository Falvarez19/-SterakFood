"""New, explicitly granted bearer-only endpoint. No fiscal/payment/credential access."""
import os,json,hashlib,uuid
from django.conf import settings
from django.db import connection,transaction,DatabaseError,IntegrityError
from django.http import JsonResponse,HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods,require_GET
from desktop6c.api import _authenticate,_denied
from desktop6c.models import DesktopRegisteredDevice,WebInstallation
from .models import Receipt
from . import data as D

def reply(obj,status=200):
    r=JsonResponse(obj,status=status);r['Cache-Control']='private, no-store';r['X-Content-Type-Options']='nosniff';return r

def authorize(request):
    if getattr(settings,'STERAK_DESKTOP_MODE',False) or connection.vendor!='postgresql':return None,reply({'error':'Solo servidor central'},404)
    token=_authenticate(request)
    if not token:return None,_denied()
    try:
        uid=uuid.UUID(request.headers.get('X-Sterak-Device','')); inst=uuid.UUID(request.headers.get('X-Sterak-Installation',''))
        allowed={uuid.UUID(x.strip()) for x in os.environ.get('STERAK_CATALOG_R25_DEVICES','').split(',') if x.strip()}
    except (ValueError,TypeError,AttributeError):return None,reply({'error':'Identidad inválida'},403)
    if uid not in allowed or not WebInstallation.objects.filter(pk=1,instance_id=inst).exists() or not DesktopRegisteredDevice.objects.filter(token=token,device_uid=uid,installation_id=inst,revoked_at__isnull=True).exists():
        return None,reply({'error':'Equipo no autorizado para catálogo R25'},403)
    return (uid,inst),None

def lock_tables(kind):
    # Lock writes to the selected model, including writes from normal Web views.
    # Names are from Django model metadata, never from request input.
    names={D.model(kind)._meta.db_table,Receipt._meta.db_table}
    if kind=='producto':names.add(D.Producto.puntos_venta.through._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout = '5s'")
        cursor.execute('LOCK TABLE '+', '.join(connection.ops.quote_name(n) for n in sorted(names))+' IN SHARE ROW EXCLUSIVE MODE')

@csrf_exempt
@never_cache
@require_http_methods(['GET','POST'])
def catalog(request):
    identity,error=authorize(request)
    if error:return error
    uid,inst=identity
    if request.method=='GET':
        # Metadata only. Read one kind per request to cap time and memory.
        operation=request.GET.get('operation')
        if operation:
            try: op=uuid.UUID(operation)
            except (ValueError,TypeError):return reply({'error':'Operación inválida'},400)
            ack=Receipt.objects.filter(pk=op).first()
            if ack and ack.device!=uid:return reply({'error':'Operación inválida'},403)
            return reply({'installation':str(inst),'operation':str(op),'confirmed':bool(ack)})
        kind=request.GET.get('kind','')
        if kind not in D.KINDS:return reply({'error':'Tipo inválido'},400)
        try:
            ids=D.ids(kind)
            if len(ids)>5000:return reply({'error':'Catálogo demasiado grande'},413)
            rows={str(pk):D.read(kind,pk) for pk in ids}
            return reply({'schema':1,'installation':str(inst),'kind':kind,'rows':rows})
        except (ValueError,OSError):return reply({'error':'No se pudo leer catálogo o imagen'},409)
    try:
        if request.content_type!='multipart/form-data' or not 0<int(request.META.get('CONTENT_LENGTH','0'))<=9*1024*1024:return reply({'error':'Solicitud fuera de límite'},413)
        if len(request.POST.get('payload',''))>200000 or set(request.FILES)-{'asset'}:raise ValueError('Solicitud inválida')
        body=json.loads(request.POST['payload']);
        if not isinstance(body,dict) or set(body)!={'schema','operation','kind','remote_id','expected','value'} or body['schema']!=1:raise ValueError('Protocolo inválido')
        op=uuid.UUID(body['operation']); kind=body['kind']; rid=body['remote_id']; value=body['value']; expected=body['expected']
        if kind not in D.KINDS or (rid is not None and (type(rid)is not int or not 1<=rid<2**63)) or not isinstance(value,dict):raise ValueError('Identificador inválido')
        if kind in D.SINGLE and rid not in (None,1):raise ValueError('Identificador de configuración inválido')
        if kind in D.ASSETS and rid is None:raise ValueError('Imagen sin objeto')
        if rid is None and expected is not None:raise ValueError('Creación incompatible')
        if kind not in D.ASSETS and request.FILES:raise ValueError('Archivo no permitido')
        f=request.FILES.get('asset'); raw=f.read(D.ASSETS[kind][2]+1) if f else b''
        D.validate(kind,value)
        if kind in D.ASSETS:D.validate_blob(kind,value,raw)
        digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()+b'\0'+raw).hexdigest()
        with transaction.atomic():
            lock_tables(kind)
            receipt=Receipt.objects.filter(pk=op).first()
            if receipt:
                if receipt.device!=uid or receipt.digest!=digest:return reply({'error':'Operación incompatible'},409)
                return reply(receipt.result)
            target=1 if kind in D.SINGLE else rid
            current=D.read(kind,target)
            if current!=expected:return reply({'error':'El registro remoto cambió; revisar'},409)
            new_id=D.apply(kind,target,value,raw)
            result={'schema':1,'installation':str(inst),'operation':str(op),'remote_id':new_id,'value':D.read(kind,new_id)}
            Receipt.objects.create(pk=op,device=uid,digest=digest,result=result)
            return reply(result)
    except (ValueError,KeyError,TypeError,AttributeError,OSError,IntegrityError) as exc:
        # No raw request, media name, token or database error in the HTTP response.
        return reply({'error':'Datos rechazados o duplicados; requiere revisión'},409)
    except DatabaseError:return reply({'error':'Base ocupada; reintentar'},503)

@never_cache
@require_GET
def asset(request,kind,pk):
    identity,error=authorize(request)
    if error:return error
    if kind not in D.ASSETS or (kind in D.SINGLE and pk!=1):return reply({'error':'Imagen inválida'},404)
    row=D.model(kind).objects.filter(pk=pk).first()
    if row is None:return reply({'error':'Imagen inexistente'},404)
    try:
        raw=D.asset_bytes(kind,row)
        D.validate_blob(kind,{'sha':D.sha(raw) if raw else ''},raw)
    except (ValueError,OSError):return reply({'error':'Imagen rechazada'},409)
    r=HttpResponse(raw,content_type='application/octet-stream');r['Cache-Control']='private, no-store';r['X-Content-Type-Options']='nosniff';r['Content-Security-Policy']="default-src 'none'; sandbox";return r
