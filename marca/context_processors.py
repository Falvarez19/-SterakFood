"""Identidad por instalación; los valores predeterminados conservan la estética original."""
from django.db.utils import OperationalError, ProgrammingError
from .models import MarcaNegocio

DEFAULTS = {
    'nombre': 'SterakFood',
    'nombre_corto': 'SterakFood',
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
}


def datos_marca():
    try:
        row = MarcaNegocio.objects.filter(pk=1).values(*DEFAULTS.keys()).first()
    except (OperationalError, ProgrammingError):
        row = None  # Antes de migrate, la web conserva su tema actual.
    return {**DEFAULTS, **(row or {})}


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
    publico = bool(match and match.namespace == 'pedidos' and match.url_name in (
        'bienvenida', 'inicio', 'seguimiento_pedido', 'pago_exitoso', 'pago_exitoso_nave'))
    tema = tema_efectivo(marca, publico)
    contexto = {'marca': marca, 'restaurant_name': marca['nombre'],
                'sf_tema': tema, 'sf_tema_base': 'light' if tema in TEMAS_CLAROS else 'dark',
                'sf_tema_publico': publico}
    if publico and match.url_name == 'inicio':
        from .wifi_invitados import wifi_publica
        try:
            contexto['wifi_clientes'] = wifi_publica()
        except (OperationalError, ProgrammingError):
            contexto['wifi_clientes'] = None
    return contexto
