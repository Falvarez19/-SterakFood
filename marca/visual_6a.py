"""SterakFood 6A: personalización visual por instalación.

No guarda medios en MEDIA_ROOT para evitar pérdidas en Render.
No modifica POS ni la configuración fiscal.
"""
from __future__ import annotations
import io
import re
from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError
from django.http import HttpResponse, HttpResponseRedirect
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from PIL import Image, ImageOps, UnidentifiedImageError

FONT_STACKS = {
    'original': None,
    'editorial': '"Cambria", "Liberation Serif", Georgia, serif',
    'bistro': '"Verdana", "DejaVu Sans", Arial, sans-serif',
    'compacta': '"Arial Narrow", "Liberation Sans Narrow", "Roboto Condensed", Arial, sans-serif',
    'moderna': '"Trebuchet MS", "Segoe UI", Arial, sans-serif',
    'clasica': 'Georgia, "Times New Roman", serif',
    'elegante': '"Palatino Linotype", "Book Antiqua", Georgia, serif',
    'cursiva': '"Segoe Script", "Brush Script MT", cursive',
    'caligrafica': '"Lucida Handwriting", "Snell Roundhand", "Apple Chancery", "URW Chancery L", "Brush Script MT", cursive',
    'suave': '"Segoe UI", "Century Gothic", sans-serif',
}
HEX6 = re.compile(r'^#[0-9a-fA-F]{6}$')
MIME_TYPES = {'GIF': 'image/gif', 'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp'}


def _int_choice(request, name, current, low, high):
    value = request.POST.get(name)
    if value is None:
        return current
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError('Revisá el valor de ' + name.replace('menu_', '').replace('_', ' ') + '.')
    if not low <= n <= high:
        raise ValueError('El tamaño o ajuste de ' + name.replace('menu_', '').replace('_', ' ') + ' está fuera de rango.')
    return n


def _image_upload(file, *, animated=False):
    """Valida la imagen real, no la extensión ni el tipo HTTP recibido."""
    if not file:
        return None
    maximum = 3 * 1024 * 1024 if animated else 5 * 1024 * 1024
    if not 0 < file.size <= maximum:
        raise ValueError('La imagen supera el límite permitido (GIF 3 MB; fondo 5 MB).')
    raw = file.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError('El archivo excede el tamaño permitido.')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            fmt = im.format
            if fmt not in MIME_TYPES:
                raise ValueError('Usá PNG, JPG, WebP o GIF.')
            w, h = im.size
            if w > 5000 or h > 5000 or w * h > 10_000_000:
                raise ValueError('La imagen es demasiado grande (máximo 10 megapíxeles).')
            frames = getattr(im, 'n_frames', 1)
            if animated and frames > 80:
                raise ValueError('El GIF supera el límite de 80 cuadros.')
            if not animated and frames > 1:
                raise ValueError('El fondo debe ser una imagen fija (PNG, JPG o WebP).')
            if animated and fmt == 'GIF':
                # La animación se conserva: se inspeccionan los cuadros antes de guardar.
                if w * h * frames > 90_000_000:
                    raise ValueError('El GIF es demasiado pesado para el menú.')
                for i in range(frames):
                    im.seek(i)
                    im.load()
                return raw, 'image/gif'
            im.seek(0)
            im.load()
            im = ImageOps.exif_transpose(im)
            im.thumbnail((2000 if not animated else 1600, 2000 if not animated else 1600), Image.Resampling.LANCZOS)
            if im.mode not in ('RGB', 'RGBA'):
                im = im.convert('RGBA' if 'A' in im.getbands() else 'RGB')
            out = io.BytesIO()
            im.save(out, format='WEBP', quality=84, method=5)
            if out.tell() > 3 * 1024 * 1024:
                raise ValueError('La imagen comprimida sigue siendo demasiado pesada.')
            return out.getvalue(), 'image/webp'
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError('No se pudo leer la imagen. Verificá el archivo.') from exc


def cambios_visuales(request, registro):
    """Devuelve cambios validados; la vista los guarda junto a la identidad existente."""
    changes = {}
    # R25A_MENU_DISENO — explicit choices, old forms preserve saved preferences.
    diseno = request.POST.get('menu_diseno')
    if diseno is not None:
        if diseno not in dict(registro._meta.get_field('menu_diseno').choices):
            raise ValueError('Elegí un diseño de menú válido.')
        changes['menu_diseno'] = diseno
    if request.POST.get('menu_diseno_ajustes') == '1':
        for campo in ('menu_animaciones', 'menu_paleta_diseno'):
            changes[campo] = request.POST.get(campo) == 'on'
    # STERAK_R16_APARIENCIA: validar ambos temas en el formulario del propietario.
    from .context_processors import TEMAS_VALIDOS
    for field in ('tema_sistema', 'tema_publico'):
        value = request.POST.get(field)
        if value is not None:
            if value not in TEMAS_VALIDOS:
                raise ValueError('Elegí un tema válido.')
            changes[field] = value
    modo_tema = request.POST.get('tema_publico_modo')
    if modo_tema is not None:
        if modo_tema not in ('general', 'personalizado'):
            raise ValueError('Elegí un modo de tema válido.')
        changes['tema_unificado'] = modo_tema == 'general'
    nombre = request.POST.get('menu_fuente')
    if nombre is not None:
        if nombre not in FONT_STACKS:
            raise ValueError('Elegí una fuente válida.')
        changes['menu_fuente'] = nombre
    for key, low, high in (
        ('menu_titulo_px', 20, 62), ('menu_producto_px', 12, 30),
        ('menu_descripcion_px', 11, 24), ('menu_precio_px', 12, 36),
        ('menu_borde_px', 0, 30), ('menu_oscurecer', 0, 85),
    ):
        changes[key] = _int_choice(request, key, getattr(registro, key), low, high)
    for key in ('menu_color_fondo', 'menu_color_boton'):
        value = request.POST.get(key)
        if value is not None:
            if not HEX6.fullmatch(value):
                raise ValueError('El color del menú debe tener formato #RRGGBB.')
            changes[key] = value.upper()
    if 'menu_ajustes_6a' in request.POST:
        for key in ('menu_tarjetas_iguales', 'menu_sombra_tarjetas', 'menu_mostrar_portada'):
            changes[key] = request.POST.get(key) == 'on'
    if request.POST.get('menu_fotos_ajustes') == '1':
        changes['menu_mostrar_fotos'] = request.POST.get('menu_mostrar_fotos') == 'on'
    # R25B4: explicit form marker keeps older clients compatible.
    if request.POST.get('menu_formas_ajustes') == '1':
        changes['menu_formas_auto'] = request.POST.get('menu_formas_auto') == 'on'
    photo_shape = request.POST.get('menu_forma_foto')
    if photo_shape is not None:
        if photo_shape not in ('auto', 'square', 'rounded', 'circle'):
            raise ValueError('Elegí una forma de foto válida.')
        changes['menu_forma_foto'] = photo_shape
    estilo = request.POST.get('menu_boton_estilo')
    if estilo is not None:
        if estilo not in ('normal', 'redondo', 'recto', 'circular'):
            raise ValueError('Estilo de botón inválido.')
        changes['menu_boton_estilo'] = estilo

    for field, key, kind in (
        ('archivo_fondo_menu', 'menu_fondo_archivo', False),
        ('archivo_portada_menu', 'menu_portada_archivo', True),
    ):
        archivo = request.FILES.get(field)
        if archivo:
            body, mime = _image_upload(archivo, animated=kind)
            changes[key] = body
            if kind:
                changes['menu_portada_mime'] = mime
        elif request.POST.get('borrar_' + field) == '1':
            changes[key] = None
            if kind:
                changes['menu_portada_mime'] = ''
    return changes


def _registro(*fields, fondo_flag=False):
    from .models import MarcaNegocio
    from django.db.models import Exists
    try:
        qs = MarcaNegocio.objects.filter(pk=1)
        if fields:
            qs = qs.only(*fields)
        if fondo_flag:
            qs = qs.annotate(sf_has_fondo=Exists(MarcaNegocio.objects.filter(pk=1, menu_fondo_archivo__isnull=False).exclude(menu_fondo_archivo=b'')))
        return qs.first()
    except (OperationalError, ProgrammingError):
        return None


def _respuesta_imagen(contenido, mime):
    response = HttpResponse(bytes(contenido), content_type=mime)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'public, max-age=300'
    return response


@never_cache
@require_GET
def menu_fondo(request):
    row = _registro('menu_fondo_archivo')
    if row and row.menu_fondo_archivo:
        return _respuesta_imagen(row.menu_fondo_archivo, 'image/webp')
    return HttpResponse(status=404)


@never_cache
@require_GET
def menu_portada(request):
    row = _registro('menu_portada_archivo', 'menu_mostrar_portada', 'menu_portada_mime')
    if row and row.menu_portada_archivo and row.menu_mostrar_portada:
        mime = row.menu_portada_mime if row.menu_portada_mime in ('image/webp', 'image/gif') else 'image/webp'
        return _respuesta_imagen(row.menu_portada_archivo, mime)
    return HttpResponseRedirect(static('img/fondo-buffet-menu.webp'))


@never_cache
@require_GET
def menu_tema_css(request):
    # No transferir los logos, el GIF o el fondo binario al generar texto CSS.
    row = _registro('menu_fuente', 'menu_titulo_px', 'menu_producto_px',
                    'menu_descripcion_px', 'menu_precio_px', 'menu_color_fondo',
                    'menu_oscurecer', 'menu_diseno', 'menu_color_boton', 'menu_borde_px',
                    'menu_sombra_tarjetas', 'menu_boton_estilo', 'menu_tarjetas_iguales',
                    'color_principal', 'color_secundario', 'color_acento', 'colores_personalizados',
                    'menu_forma_foto', 'menu_formas_auto', fondo_flag=True)
    if not row:
        return HttpResponse('/* Sin ajustes de menú 6A. */', content_type='text/css; charset=utf-8')
    font = FONT_STACKS.get(row.menu_fuente)
    styles = ['/* SterakFood 6A — configuración visual del menú público */']
    scope = '.menu-principal-moderno'
    if font:
        styles.append(f'{scope}, .hero-menu-moderno {{ font-family:{font} !important; }}')
        styles.append(f'{scope} button, {scope} input, {scope} select {{ font-family:{font} !important; }}')
    sizes = {
        'menu_titulo_px': '.hero-menu-moderno h1, .menu-principal-moderno .seccion-titulo, .menu-principal-moderno .categoria-encabezado h2',
        'menu_producto_px': f'{scope} .tarjeta-cuerpo h3, {scope} .tarjeta-producto h3',
        'menu_descripcion_px': f'{scope} .tarjeta-producto .descripcion',
        'menu_precio_px': f'{scope} .tarjeta-producto .precio',
    }
    custom_sizes = {
        field: int(getattr(row, field)) for field in sizes
        if row.menu_diseno != 'original' or getattr(row, field) != row._meta.get_field(field).default
    }
    for field, px in custom_sizes.items():
        styles.append(f'{sizes[field]} {{ font-size:{px}px !important; }}')
    if not row.sf_has_fondo and HEX6.fullmatch(row.menu_color_fondo) and row.menu_color_fondo.upper() != '#121212':
        styles.append(f'body[data-sf-scope="publico"][data-sf-theme][data-theme] {{ background-color:{row.menu_color_fondo} !important; background-image:none !important; }}')
    if row.sf_has_fondo:
        opacity = min(85, max(0, int(row.menu_oscurecer))) / 100
        fondo_url = reverse('marca:menu_fondo_6a')
        # El encabezado usa Fondo, no la portada ni una foto del catálogo.
        styles.append(f'#sf-r25-menu-hero {{ --sf-hero-fondo: url("{fondo_url}"); --sf-hero-sombra: {max(0.45, opacity):.2f}; }}')
    if row.sf_has_fondo and not settings.STERAK_MENU_FONDO_SOLO_ENCABEZADO:
        # Solo se carga este CSS en inicio.html: no modifica el POS ni el panel.
        styles.append(
            'body[data-sf-scope="publico"][data-sf-theme][data-theme] { '
            f'background-image:linear-gradient(rgba(0,0,0,{opacity:.2f}),rgba(0,0,0,{opacity:.2f})),var(--sf-menu-fondo,url("{fondo_url}")) !important; '
            f'background-color:{row.menu_color_fondo if HEX6.fullmatch(row.menu_color_fondo) else "#121212"} !important; '
            'background-position:center top !important; background-repeat:no-repeat !important; '
            'background-size:cover !important; background-attachment:fixed !important; }'
        )
        styles.append('.menu-principal-moderno { background:transparent !important; }')
    # R25G2: geometria antigua exclusivamente para el menu Original.
    legacy_geometry = row.menu_diseno == 'original'
    if legacy_geometry:
        if HEX6.fullmatch(row.menu_color_boton):
            styles.append(f'{scope} .btn-agregar {{ background-color:{row.menu_color_boton} !important; }}')
        radius = min(30, max(0, int(row.menu_borde_px)))
        styles.append(f'{scope} .tarjeta-producto {{ border-radius:{radius}px !important; overflow:hidden; }}')
        shadow = '0 8px 25px rgba(0,0,0,.22)' if row.menu_sombra_tarjetas else 'none'
        styles.append(f'{scope} .tarjeta-producto {{ box-shadow:{shadow} !important; }}')
        btn_radius = ('999px' if row.menu_boton_estilo == 'redondo' else '3px' if row.menu_boton_estilo == 'recto' else f'{radius}px')
        styles.append(f'{scope} .btn-agregar {{ border-radius:{btn_radius} !important; }}')
        if row.menu_tarjetas_iguales:
            styles.append(f'''
    {scope} .menu-horizontal > .tarjeta-producto,
    {scope} .productos-grid > .tarjeta-producto,
    {scope} .menu-grid > .tarjeta-producto,
    {scope} .grid-productos > .tarjeta-producto {{
        display:flex !important; flex-direction:column !important; height:auto !important;
        align-self:stretch; min-height:100%;
    }}
    {scope} .menu-grid {{ align-items:stretch; }}
    {scope} .tarjeta-producto .tarjeta-imagen {{ width:100%; flex-shrink:0; overflow:hidden; }}
    {scope} .tarjeta-producto .tarjeta-imagen img {{ width:100%; height:180px; object-fit:cover; display:block; }}
    {scope} .tarjeta-producto .tarjeta-cuerpo {{ flex:1 0 auto; display:flex; flex-direction:column; }}
    {scope} .tarjeta-producto .tarjeta-cuerpo h3 {{ line-height:1.3; min-height:2.6em; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; }}
    {scope} .tarjeta-producto .descripcion {{ line-height:1.4; min-height:4.2em; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:3; overflow:hidden; }}
    {scope} .tarjeta-producto .tarjeta-pie {{ margin-top:auto !important; display:flex; flex-direction:column; justify-content:flex-end; gap:9px; width:100%; }}
    {scope} .tarjeta-producto .btn-agregar {{ width:100%; min-height:38px; }}
    @media(max-width:600px) {{ {scope} .tarjeta-producto .tarjeta-imagen img {{ height:155px; }} }}
    ''')
    # Compatibilidad visual: aplica el tema aunque el menú no use las clases antiguas.
    # El JS añade sf6a-menu solamente en la portada del menú público.
    generic = '.sf6a-menu .producto-card, .sf6a-menu .card-producto, .sf6a-menu .menu-card, .sf6a-menu .producto-tarjeta'
    if font:
        styles.append(f'body.sf6a-menu main, body.sf6a-menu main button {{ font-family:{font} !important; }}')
    compat_sizes = {
        'menu_titulo_px': 'body.sf6a-menu main h2',
        'menu_producto_px': 'body.sf6a-menu main .producto-card h3, body.sf6a-menu main .card-producto h3, body.sf6a-menu main .menu-card h3',
        'menu_descripcion_px': 'body.sf6a-menu main .producto-card .descripcion, body.sf6a-menu main .card-producto .descripcion',
        'menu_precio_px': 'body.sf6a-menu main .producto-card .precio, body.sf6a-menu main .card-producto .precio',
    }
    for field, px in custom_sizes.items():
        styles.append(f'{compat_sizes[field]} {{ font-size:{px}px !important; }}')
    if legacy_geometry:
        styles.append(f'{generic} {{ border-radius:{radius}px !important; box-shadow:{shadow} !important; overflow:hidden; }}')
        if HEX6.fullmatch(row.menu_color_boton):
            styles.append(f'body.sf6a-menu main .btn-agregar, body.sf6a-menu main .agregar-producto {{ background-color:{row.menu_color_boton} !important; border-radius:{btn_radius} !important; }}')
        if row.menu_tarjetas_iguales:
            styles.append('''
    .sf6a-menu .productos-grid > .producto-card, .sf6a-menu .productos-grid > .card-producto,
    .sf6a-menu .menu-grid > .producto-card, .sf6a-menu .menu-grid > .card-producto {
      display:flex !important;flex-direction:column !important;align-self:stretch;height:100%;
    }
    .sf6a-menu .producto-card img, .sf6a-menu .card-producto img {object-fit:cover;}
    .sf6a-menu .producto-card .btn-agregar, .sf6a-menu .card-producto .btn-agregar {margin-top:auto;}
    ''')
    # R25B2: apply explicit brand colors only outside preset palettes.
    custom = (row.color_principal, row.color_secundario, row.color_acento)
    if row.colores_personalizados and all(HEX6.fullmatch(c or '') for c in custom):
        primary, secondary, accent = custom
        def readable_ink(hex_color):
            channels = [int(hex_color[i:i+2], 16) / 255 for i in (1, 3, 5)]
            channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
            return '#000' if sum(v*w for v,w in zip(channels, (.2126,.7152,.0722))) > .179 else '#fff'
        on_primary, on_secondary = readable_ink(primary), readable_ink(secondary)
        new = 'body[data-sf-menu-design][data-sf-scope="publico"][data-sf-theme][data-sf-menu-palette="existing"]'
        original = 'body.sf-menu-qr-premium[data-sf-scope="publico"][data-sf-theme]:not([data-sf-menu-design])'
        styles.append(f'{new} {{ --s25-button:{primary}; --s25-on:{on_primary}; --s25-cart:{secondary}; --s25-cart-ink:{on_secondary}; --s25-line:{accent}; }}')
        styles.append(f'{original} {{ --sf-qr-acento:{primary}; }}')
        styles.append(f'{original} .sf-qr-categorias button.is-active {{ background:{primary}!important; color:{on_primary}!important; border-color:{accent}!important; }}')
        styles.append(f'{original} .menu-principal-moderno .tarjeta-producto .tarjeta-pie>.btn-agregar {{ background:{primary}!important; color:{on_primary}!important; }}')
        styles.append(f'{original} .sf-qr-pedido-fijo {{ background:{secondary}!important; border-color:{accent}!important; }} {original} .sf-qr-pedido-fijo__abrir {{ background:transparent!important; color:{on_secondary}!important; }}')
        styles.append(f'{original} .menu-principal-moderno .tarjeta-producto {{ border-color:{accent}!important; }}')
        styles.append(f'{original} .menu-principal-moderno .tarjeta-producto .tarjeta-pie>.precio {{ color:var(--sf-qr-foreground)!important; }}')
    # R25B3: typography is independent of the selected layout and palette.
    # Use only server-defined font stacks and bounded integer sizes.
    root = 'body[data-sf-scope="publico"] #sf-r25-menu-root'
    hero = 'body[data-sf-scope="publico"] #sf-r25-menu-hero'
    for selectors, field, low, high in (
        (f'{hero} h1, {root} .seccion-titulo, {root} .menu-completo-header h2', 'menu_titulo_px', 20, 62),
        (f'{root} .tarjeta-producto .tarjeta-cuerpo h3', 'menu_producto_px', 12, 30),
        (f'{root} .tarjeta-producto .descripcion', 'menu_descripcion_px', 11, 24),
        (f'{root} .tarjeta-producto .tarjeta-pie .precio', 'menu_precio_px', 12, 36),
    ):
        if field not in custom_sizes:
            continue
        size = max(low, min(high, custom_sizes[field]))
        styles.append(f'{selectors} {{ font-size:{size}px !important; }}')
    if font:
        # IDs outrank the layout rules without disabling the original Elegance font.
        styles.append(f'{root}, {hero}, {root} :is(h2,h3,p,span,button,input,select,label), {hero} :is(h1,p,span,a) {{ font-family:{font} !important; }}')
        styles.append(f'{root} .tarjeta-producto .descripcion {{ font-family:{font} !important; }}')
        styles.append(f'body[data-sf-scope="publico"]:has(#sf-r25-menu-root) :is(.navbar .logo-texto,.sf-qr-pedido-fijo__abrir) {{ font-family:{font} !important; }}')
    # R25B4: independent geometry, strictly bounded values, public menu only.
    scope4 = 'body[data-sf-scope="publico"] #sf-r25-menu-root'
    photo_shape = row.menu_forma_foto
    if photo_shape in ('square', 'rounded', 'circle'):
        photo_radius = {'square': '0px', 'rounded': '16px', 'circle': '50%'}[photo_shape]
        styles.append(f'{scope4} .tarjeta-producto > .tarjeta-imagen {{ aspect-ratio:1 !important; height:auto !important; min-height:0 !important; max-height:none !important; border-radius:{photo_radius} !important; }}')
        styles.append(f'{scope4} .tarjeta-producto > .tarjeta-imagen img {{ border-radius:{photo_radius} !important; width:100% !important; height:100% !important; object-fit:cover !important; }}')
        styles.append(f'{scope4} .sf-r25b4-detail img {{ border-radius:{photo_radius} !important; }}')
    if not row.menu_formas_auto or row.menu_diseno == 'original':
        radius4 = max(0, min(30, int(row.menu_borde_px)))
        shadow4 = '0 5px 16px rgba(0,0,0,.16)' if row.menu_sombra_tarjetas else 'none'
        # Elegance is a letter-style list, not a boxed card; radius and shadow apply to other designs.
        styles.append(f'{scope4} .tarjeta-producto {{ border-radius:{radius4}px !important; box-shadow:{shadow4} !important; }}')
        if row.menu_diseno == 'sterak_40':
            styles.append(f'{scope4} .tarjeta-producto {{ border-radius:0 !important; box-shadow:none !important; }}')
        if row.menu_boton_estilo == 'circular':
            styles.append(f'{scope4} .tarjeta-producto .tarjeta-pie > .btn-agregar:not(:disabled) {{ border-radius:50% !important; min-width:44px !important; width:44px !important; height:44px !important; padding:0 !important; }}')
        else:
            button_radius4 = '999px' if row.menu_boton_estilo == 'redondo' else '3px' if row.menu_boton_estilo == 'recto' else f'{radius4}px'
            styles.append(f'{scope4} .tarjeta-producto .tarjeta-pie > .btn-agregar {{ border-radius:{button_radius4} !important; }}')
        # The explicit button color is independent of the layout palette.
        if not row.menu_formas_auto and HEX6.fullmatch(row.menu_color_boton or ''):
            color4 = row.menu_color_boton
            rgb4 = [int(color4[i:i+2], 16) / 255 for i in (1, 3, 5)]
            rgb4 = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb4]
            ink4 = '#000' if sum(v*w for v,w in zip(rgb4, (.2126,.7152,.0722))) > .179 else '#fff'
            styles.append(f'{scope4} .tarjeta-producto .tarjeta-pie > .btn-agregar:not(:disabled), {scope4} .sf-r17-product-dialog > .btn-agregar:not(:disabled) {{ background:{color4} !important; color:{ink4} !important; }}')
    # R25G3_ENTREGAS - retain explicit menu font in checkout.
    if font:
        styles.append(f'body[data-sf-scope="publico"] #modal-entrega, body[data-sf-scope="publico"] #modal-entrega :is(h2,h3,p,span,button,input,label,small,strong) {{ font-family:{font} !important; }}')
    response = HttpResponse('\n'.join(styles), content_type='text/css; charset=utf-8')
    response['Cache-Control'] = 'no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
