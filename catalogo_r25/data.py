import hashlib, io, re, uuid
from pathlib import PurePosixPath, Path
from decimal import Decimal, InvalidOperation
from PIL import Image
from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError
from django.conf import settings
from marca.models import MarcaNegocio
from marca.visual_6a import FONT_STACKS
from pedidos.models import Categoria, Producto, PuntoVenta, Mozo, Configuracion, DistribucionSalon
from pedidos.salon_layout import _validar
from .models import Binding

from entregas_r25.models import PreferenciasPago, AjustesTicketEfectivo  # R25G4_PAGOS
MODELS = {'pagos':PreferenciasPago,'ticket_efectivo':AjustesTicketEfectivo,'categoria':Categoria,'puesto':PuntoVenta,'mozo':Mozo,'producto':Producto,'marca':MarcaNegocio,'config':Configuracion,'plano':DistribucionSalon}
BRAND = ('nombre','nombre_corto','subtitulo','color_principal','color_secundario','color_acento','colores_personalizados','tema_sistema','tema_publico','tema_unificado','menu_fuente','menu_titulo_px','menu_producto_px','menu_descripcion_px','menu_precio_px','menu_color_fondo','menu_color_boton','menu_mostrar_portada','menu_mostrar_fotos','menu_oscurecer','menu_tarjetas_iguales','menu_sombra_tarjetas','menu_borde_px','menu_boton_estilo','menu_diseno','menu_animaciones','menu_paleta_diseno','menu_formas_auto','menu_forma_foto')
CONFIG = ('numero_mesas_visibles','salon_habilitado','buffet_habilitado','mostrar_promociones','mostrar_opiniones','mostrar_google_reviews','mostrar_bienvenida')
OPTIONS = ('variantes','guarniciones','puntos_coccion','rellenos','salsas','adicionales','opcion_hielo')
FIELDS = {'pagos':('mercadopago','efectivo','mostrar_modo'),'ticket_efectivo':('activo',),'categoria':('nombre',),'puesto':('nombre','slug','telefono','abierto'),'mozo':('nombre',),'producto':('nombre','codigo_rapido','descripcion','precio','disponible','en_promocion','orden')+OPTIONS,'marca':BRAND,'config':CONFIG,'plano':('modo','mesas')}
ASSETS = {'foto':('producto','imagen',8*1024*1024), 'logo':('marca','logo_png',2*1024*1024),'logo_claro':('marca','logo_claro_png',2*1024*1024),'fondo':('marca','menu_fondo_archivo',5*1024*1024),'portada':('marca','menu_portada_archivo',3*1024*1024)}
KINDS = tuple(MODELS)+tuple(ASSETS)
SINGLE = {'pagos','ticket_efectivo','marca','config','plano','logo','logo_claro','fondo','portada'}
class MissingMapping(ValueError): pass

def sha(raw): return hashlib.sha256(raw).hexdigest()
def to_remote(kind, pk):
    r=Binding.objects.filter(kind=kind,local_id=pk,remote_id__isnull=False).first()
    if not r:
        from desktop6c.models import RemoteObjectMap
        old=list(RemoteObjectMap.objects.filter(kind=kind,local_id=pk).values_list('remote_id',flat=True))
        if len(old)==1:return old[0]
        raise MissingMapping('Dependencia de catálogo pendiente')
    return r.remote_id

def to_local(kind, pk):
    r=Binding.objects.filter(kind=kind,remote_id=pk).first()
    if not r: raise MissingMapping('Dependencia de catálogo pendiente')
    return r.local_id

def model(kind): return MODELS[ASSETS[kind][0]] if kind in ASSETS else MODELS[kind]
def ids(kind):
    q=model(kind).objects.all()
    if kind in SINGLE:q=q.filter(pk=1)
    return list(q.order_by('pk').values_list('pk',flat=True))

def asset_bytes(kind, row):
    _,f,limit=ASSETS[kind]
    val=getattr(row,f)
    if not val:return b''
    if kind=='foto':
        name=val.name; p=PurePosixPath(name)
        if len(p.parts)<2 or p.parts[0]!='productos_img' or p.is_absolute() or '\\' in name or any(x.startswith('.') for x in p.parts): raise ValueError('Ruta de foto no admitida')
        # A filesystem backend must also reject symlinks escaping the media tree.
        try:path=Path(val.path).resolve()
        except NotImplementedError:path=None
        if path is not None and not path.is_relative_to(Path(settings.MEDIA_ROOT).resolve()/'productos_img'):raise ValueError('Ruta de foto fuera de media')
        with val.open('rb') as fobj:raw=fobj.read(limit+1)
    else:raw=bytes(val)
    if len(raw)>limit:raise ValueError('Imagen supera el límite de sincronización')
    return raw

def read(kind, pk, local=False):
    if pk is None:return None
    row=model(kind).objects.filter(pk=pk).first()
    if row is None:return None
    if kind in ASSETS:
        raw=asset_bytes(kind,row)
        return {'sha':sha(raw) if raw else ''}
    result={f:getattr(row,f) for f in FIELDS[kind]}
    if kind=='producto':
        result['precio']=format(row.precio,'.2f')
        for f in ('codigo_rapido','descripcion')+OPTIONS: result[f]=result[f] or ''
        result['categoria_id']=to_remote('categoria',row.categoria_id) if local else row.categoria_id
        places=list(row.puntos_venta.values_list('pk',flat=True))
        result['puestos']=sorted(to_remote('puesto',p) if local else p for p in places)
    if kind=='plano':
        result['modo'],result['mesas']=_validar(result)
    return result

def validate_blob(kind, data, raw):
    if set(data)!={'sha'} or not isinstance(data['sha'],str) or data['sha']!=(sha(raw) if raw else ''):raise ValueError('Huella de imagen inválida')
    if not raw:return None
    if len(raw)>ASSETS[kind][2]:raise ValueError('Imagen demasiado grande')
    formats={'foto':{'PNG','JPEG','WEBP','GIF'},'logo':{'PNG'},'logo_claro':{'PNG'},'fondo':{'WEBP'},'portada':{'WEBP','GIF'}}[kind]
    with Image.open(io.BytesIO(raw)) as im:
        fmt=im.format; n=getattr(im,'n_frames',1); w,h=im.size
        if fmt not in formats or w*h>10_000_000 or max(w,h)>5000 or n>80 or w*h*n>90_000_000 or (kind not in ('foto','portada') and n!=1):raise ValueError('Formato o dimensiones inválidas')
        for i in range(n):im.seek(i); im.load()
    return fmt

def validate(kind, data):
    if not isinstance(data,dict):raise ValueError('Registro inválido')
    if kind in ASSETS:return
    expected=set(FIELDS[kind])|({'categoria_id','puestos'} if kind=='producto' else set())
    if set(data)!=expected:raise ValueError('Campos incompatibles')
    if kind=='plano':_validar(data);return
    for f in FIELDS[kind]:
        field=model(kind)._meta.get_field(f); value=data[f]
        t=field.get_internal_type()
        if t=='BooleanField' and type(value)is not bool:raise ValueError('Booleano inválido')
        if t in ('PositiveSmallIntegerField','IntegerField') and type(value)is not int:raise ValueError('Número inválido')
        if t in ('CharField','SlugField','TextField') and (not isinstance(value,str) or len(value)>(field.max_length or 20000) or '\x00' in value):raise ValueError('Texto inválido')
        if field.choices and value not in dict(field.flatchoices):raise ValueError('Opción inválida')
    if 'nombre' in data and not data['nombre'].strip():raise ValueError('Nombre obligatorio')
    if kind=='producto':
        try:p=Decimal(data['precio'])
        except (InvalidOperation,TypeError,ValueError):raise ValueError('Precio inválido')
        if not isinstance(data['precio'],str) or not p.is_finite() or not 0<=p<=Decimal('99999999.99') or p.as_tuple().exponent < -2:raise ValueError('Precio fuera de rango')
        if type(data['categoria_id'])is not int or data['categoria_id']<1 or not isinstance(data['puestos'],list) or len(data['puestos'])>100 or any(type(i)is not int or i<1 for i in data['puestos']) or len(set(data['puestos']))!=len(data['puestos']):raise ValueError('Relaciones inválidas')
        if abs(data['orden'])>1000000:raise ValueError('Orden fuera de rango')
    if kind=='puesto' and not re.fullmatch(r'[a-zA-Z0-9_-]+',data['slug']):raise ValueError('Slug inválido')
    if kind=='config' and not 1<=data['numero_mesas_visibles']<=200:raise ValueError('Cantidad de mesas inválida')
    if kind=='marca':
        for f in ('color_principal','color_secundario','color_acento','menu_color_fondo','menu_color_boton'):
            if not re.fullmatch(r'#[0-9a-fA-F]{6}',data[f]):raise ValueError('Color inválido')
        for f,lo,hi in [('menu_titulo_px',20,62),('menu_producto_px',12,30),('menu_descripcion_px',11,24),('menu_precio_px',12,36),('menu_borde_px',0,30),('menu_oscurecer',0,85)]:
            if not lo<=data[f]<=hi:raise ValueError('Tamaño inválido')
        if data['menu_fuente'] not in FONT_STACKS or data['menu_boton_estilo'] not in ('normal','redondo','recto','circular'):raise ValueError('Tipografía o botón inválido')
        if not 2<=len(data['nombre'].strip()) or not 2<=len(data['nombre_corto'].strip()):raise ValueError('Nombre de negocio inválido')

def apply(kind, pk, data, raw=b'', local=False, remote_import=None):
    validate(kind,data)
    M=model(kind)
    if kind in SINGLE:pk=1
    row=M.objects.filter(pk=pk).first() if pk else None
    if kind in ASSETS:
        if not row:raise ValueError('Registro de imagen inexistente')
        fmt=validate_blob(kind,data,raw); f=ASSETS[kind][1]
        if kind=='foto':
            if raw:
                ext={'PNG':'png','JPEG':'jpg','WEBP':'webp','GIF':'gif'}[fmt]
                row.imagen.save('r25_'+uuid.uuid4().hex+'.'+ext,ContentFile(raw),save=False)
            else:row.imagen=None
            row.save(update_fields=['imagen'])
        else:
            setattr(row,f,raw or None)
            if kind=='portada':row.menu_portada_mime=('image/gif' if fmt=='GIF' else 'image/webp') if raw else ''
            row.save()  # actualizado invalidates the existing brand hash cache
        return row.pk
    if kind in ('categoria','mozo','puesto','producto'):
        # Conservative duplicate detection: don't bind different records by guessing.
        q=M.objects.exclude(pk=pk) if pk else M.objects.all()
        if kind in ('categoria','mozo') and q.filter(nombre__iexact=data['nombre']).exists():raise ValueError('Nombre duplicado; conciliación manual')
        if kind=='puesto' and q.filter(slug=data['slug']).exists():raise ValueError('Puesto duplicado; conciliación manual')
        if kind=='producto' and not row:
            if local and remote_import is not None:
                # Names and quick codes can repeat in the central catalog.
                # Only ignore collisions already bound to a different web record.
                mapped = Binding.objects.filter(kind='producto', remote_id__isnull=False).exclude(
                    remote_id=remote_import
                ).values('local_id')
                q = q.exclude(pk__in=mapped)
            if q.filter(nombre__iexact=data['nombre']).exists() or (data['codigo_rapido'] and q.filter(codigo_rapido__iexact=data['codigo_rapido']).exists()):raise ValueError('Producto posiblemente duplicado; conciliación manual')
    if not row:
        if pk and kind not in SINGLE:raise ValueError('Registro eliminado; no recrear automáticamente')
        row=M(pk=pk) if pk else M()
    for f in FIELDS[kind]:setattr(row,f,data[f])
    if kind=='producto':
        row.precio=Decimal(data['precio']); row.codigo_rapido=data['codigo_rapido'] or None
        row.categoria_id=to_local('categoria',data['categoria_id']) if local else data['categoria_id']
        places=[to_local('puesto',p) if local else p for p in data['puestos']]
        if not Categoria.objects.filter(pk=row.categoria_id).exists() or PuntoVenta.objects.filter(pk__in=places).count()!=len(places):raise ValueError('Dependencia inexistente')
    if kind=='plano':row.modo,row.mesas=_validar(data);row.version+=1
    row.save()
    if kind=='producto':row.puntos_venta.set(places)
    return row.pk
