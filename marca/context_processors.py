"""Identidad por instalación; los valores predeterminados conservan la estética original."""
from hashlib import sha256
from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError
from django.db.models import Exists
from django.templatetags.static import static
from django.urls import reverse
from .models import MarcaNegocio, NOMBRE_CORTO_PREDETERMINADO, NOMBRE_PREDETERMINADO
from .sterak_ui import CLAROS, TEMAS_ORIGINALES, modulo_ui, readable_ink, validar_apariencia

DEFAULTS = {
    'nombre': NOMBRE_PREDETERMINADO,
    'nombre_corto': NOMBRE_CORTO_PREDETERMINADO,
    'subtitulo': '',
    'color_principal': '#FF6600',
    'color_secundario': '#FF6600',
    'color_acento': '#FF8533',
    'colores_personalizados': False,
    # STERAK_R16_APARIENCIA
    'tema_sistema': 'clasico',
    'tema_publico': 'azulado',
    'tema_unificado': True,
    'menu_mostrar_fotos': True,
    # R25A_MENU_DISENO
    'menu_diseno': 'original',
    'menu_animaciones': True,
    'menu_paleta_diseno': True,
    'menu_formas_auto': True,
    'menu_forma_foto': 'auto',
    'menu_boton_estilo': 'normal',  # R25B4: public button style
    'menu_mostrar_portada': True,
    'menu_portada_mime': '',
    'apariencia_ui': {},
}


def datos_marca():
    try:
        perfil = MarcaNegocio.objects.filter(pk=1)
        row = perfil.annotate(
            tiene_logo=Exists(perfil.filter(logo_png__isnull=False).exclude(logo_png=b'')),
            tiene_logo_claro=Exists(perfil.filter(logo_claro_png__isnull=False).exclude(logo_claro_png=b'')),
        ).values(*DEFAULTS.keys(), 'actualizado', 'tiene_logo', 'tiene_logo_claro').first()
    except (OperationalError, ProgrammingError):
        row = None  # Antes de migrate, la web conserva su tema actual.
    return {**DEFAULTS, **(row or {})}


def url_logo_web(marca, claro=False):
    """Usa el recurso estático ligero o la versión del logo del negocio."""
    if claro and marca.get('tiene_logo_claro'):
        variante = 'claro'
    elif marca.get('tiene_logo'):
        variante = 'principal'
    else:
        variante = 'claro' if claro else 'principal'
        return static(f'img/logo-web-{variante}.webp') + '?v=1'
    version = marca['actualizado'].strftime('%Y%m%d%H%M%S%f')
    return reverse('marca:logo_web', args=[variante]) + '?v=' + version


TEMAS_VALIDOS = ('clasico', 'azulado', 'crema', 'blanco', 'bosque', 'vino', 'salvia')
TEMAS_CLAROS = ('crema', 'blanco', 'salvia')


def tema_efectivo(marca, publico=False):
    general = marca.get('tema_sistema')
    if general not in TEMAS_VALIDOS:
        general = 'clasico'
    if publico and not marca.get('tema_unificado', True):
        especifico = marca.get('tema_publico')
        if especifico in TEMAS_VALIDOS:
            return especifico
    return general


def marca_context(request):
    marca = datos_marca()
    # Sobrescribe el nombre genérico del contexto anterior sin modificar la vista.
    match = getattr(request, 'resolver_match', None)
    menu_publico = bool(match and match.namespace == 'pedidos' and match.url_name in (
        'bienvenida', 'inicio', 'carta_pos', 'seguimiento_pedido', 'pago_exitoso', 'pago_exitoso_nave'))
    menu_publico = menu_publico or bool(match and match.namespace == 'sterak_modules' and match.url_name == 'qr_mesa')
    wifi_publico = bool(match and match.namespace == 'marca' and match.url_name == 'wifi_publico')
    publico = menu_publico or wifi_publico
    carta = publico and (match.url_name in ('inicio', 'carta_pos') or getattr(request, 'sterak_ui_carta', False))
    tema = tema_efectivo(marca, publico)
    contexto = {'marca': marca, 'restaurant_name': marca['nombre'],
                'sf_tema': tema, 'sf_tema_base': 'light' if tema in TEMAS_CLAROS else 'dark',
                'sf_tema_publico': publico}
    if carta:
        diseno = marca.get('menu_diseno')
        if diseno in ('sterak_20','sterak_25','sterak_30','sterak_40'):
            contexto['sf_menu_diseno'] = diseno
            if diseno != 'sterak_40' and marca.get('menu_mostrar_portada', True):
                contexto['sf_menu_cover'] = MarcaNegocio.objects.filter(pk=1, menu_portada_archivo__isnull=False).exists()
            if marca.get('menu_paleta_diseno', True):
                contexto['sf_tema_base'] = 'dark' if diseno == 'sterak_30' else 'light'
    if menu_publico and match.url_name in ('bienvenida', 'inicio', 'carta_pos', 'qr_mesa'):
        from .wifi_invitados import wifi_publica
        contexto['wifi_en_navbar'] = True
        try:
            contexto['wifi_clientes'] = wifi_publica()
        except (OperationalError, ProgrammingError):
            contexto['wifi_clientes'] = None
    interfaz = validar_apariencia(marca['apariencia_ui'])
    modulo = modulo_ui(request, publico)
    preferencias_modulo = modulo if publico else 'admin'
    tema_ui = interfaz.get(f'tema_{preferencias_modulo}', tema)
    if tema_ui != tema:
        contexto['sf_tema'] = tema_ui if tema_ui in TEMAS_ORIGINALES else ('crema' if tema_ui in CLAROS else 'clasico')
    puesto = modulo if modulo in ('buffet', 'foodtruck') else 'buffet'
    distribucion = interfaz.get(f'lista_{puesto}', '') if carta else ''
    if tema_ui != tema or distribucion:
        contexto['sf_tema_base'] = 'light' if tema_ui in CLAROS else 'dark'
        if distribucion:
            contexto.pop('sf_menu_diseno', None)
    button = interfaz.get('color_botones')
    if button:
        contexto['sui_button_ink'] = readable_ink(button)
    contexto.update(
        sui_tema=tema_ui,
        sui_layout=distribucion,
        sui_densidad=interfaz.get(f'densidad_{preferencias_modulo}', 'compacta' if modulo == 'salon' else 'normal'),
        sui_modulo=modulo,
        sui_carta=carta,
        sui_preferencias=interfaz,
        logo_hero_url=url_logo_web(marca),
        logo_nav_url=url_logo_web(marca, claro=contexto['sf_tema_base'] == 'light'),
    )
    # #apariencia-interna: la elección de esta PC nunca modifica la carta ni la marca.
    if not publico:
        perfil_local = getattr(settings, 'DATA_DIR', None) if getattr(settings, 'STERAK_DESKTOP_MODE', False) else None
        perfil_web = getattr(settings, 'STERAK_SITE_PROFILE', {}) or {}
        identidad = str(perfil_local or perfil_web.get('slug') or request.get_host())
        contexto.update(
            sf_modo_interno=contexto['sf_tema_base'],
            sf_modo_clave=sha256(identidad.encode('utf-8')).hexdigest()[:24],
            sf_local_interno=bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)),
            logo_nav_claro=url_logo_web(marca, claro=True),
            logo_nav_oscuro=url_logo_web(marca),
        )
        if (getattr(request, 'session', {}).get('dashboard_auth') and request.GET.get('sf_modal') != '1'
                and request.GET.get('embed') != '1'):
            contexto['sf_shell'] = 'salon' if match and match.url_name == 'salon' else 'panel'
    return contexto
