import hashlib
import os
import re
import json
import requests
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from .models import Contacto
from .service import phone_key, clean


def result(data, status=200):
    r=JsonResponse(data,status=status);r['Cache-Control']='private, no-store';return r


def throttle(request, group, limit):
    # Best effort per server/cache, not a replacement for perimeter rate limits.
    addr=request.META.get('REMOTE_ADDR','')
    key='sf-r25-entrega:'+group+':'+hashlib.sha256(addr.encode()).hexdigest()
    if cache.add(key,1,timeout=60): return False
    try: return cache.incr(key)>limit
    except ValueError: return True


@never_cache
@require_POST
def contacto(request):
    from pedidos.para_llevar import _autorizado
    denied=_autorizado(request)
    if denied is not None: return denied
    if throttle(request,'contacto',40):return result({'status':'error'},429)
    try: key=phone_key(request.POST.get('telefono',''))
    except ValueError: return result({'status':'error','mensaje':'Teléfono inválido'},400)
    row=Contacto.objects.filter(pk=key).first()
    return result({'status':'ok','cliente':None if row is None else {'nombre':row.nombre,'direccion':row.direccion,'piso_depto':row.piso_depto}})


@never_cache
@require_POST
def direcciones(request):
    if throttle(request,'georef',30):return result({'status':'error','sugerencias':[]},429)
    province=os.environ.get('SF_GEOREF_PROVINCIA','').strip()
    if not province:return result({'status':'ok','sugerencias':[]})
    try: q=clean(request.POST.get('direccion',''),120,True)
    except ValueError:return result({'status':'error','sugerencias':[]},400)
    if not re.search(r'\d',q) or len(q)<5:return result({'status':'ok','sugerencias':[]})
    params={'direccion':q,'provincia':province,'max':5}
    if os.environ.get('SF_GEOREF_LOCALIDAD','').strip():params['localidad']=os.environ['SF_GEOREF_LOCALIDAD'].strip()
    try:
        with requests.get('https://apis.datos.gob.ar/georef/api/v2.0/direcciones',params=params,timeout=(3,5),allow_redirects=False,stream=True) as r:
            if r.status_code!=200: return result({'status':'ok','sugerencias':[]})
            raw=bytearray()
            for chunk in r.iter_content(8192):
                raw.extend(chunk)
                if len(raw)>128000: raise ValueError('Respuesta extensa')
        rows=json.loads(raw).get('direcciones',[])
        values=[]
        for row in rows[:5]:
            name=row.get('nomenclatura') or ''
            if isinstance(name,str) and 0<len(name)<=240 and name not in values and not any(ord(c)<32 for c in name): values.append(name)
        return result({'status':'ok','sugerencias':values})
    except (requests.RequestException,ValueError,TypeError,AttributeError):return result({'status':'ok','sugerencias':[]})
