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
}


def datos_marca():
    try:
        row = MarcaNegocio.objects.filter(pk=1).values(*DEFAULTS.keys()).first()
    except (OperationalError, ProgrammingError):
        row = None  # Antes de migrate, la web conserva su tema actual.
    return {**DEFAULTS, **(row or {})}


def marca_context(request):
    marca = datos_marca()
    # Sobrescribe el nombre genérico del contexto anterior sin modificar la vista.
    match = getattr(request, 'resolver_match', None)
    publico = bool(match and match.namespace == 'pedidos' and match.url_name in (
        'bienvenida', 'inicio', 'seguimiento_pedido', 'pago_exitoso', 'pago_exitoso_nave'))
    tema = marca['tema_publico' if publico else 'tema_sistema']
    if tema not in ('clasico', 'azulado', 'crema', 'blanco'):
        tema = 'azulado' if publico else 'clasico'
    return {'marca': marca, 'restaurant_name': marca['nombre'],
            'sf_tema': tema, 'sf_tema_base': 'light' if tema in ('crema','blanco') else 'dark',
            'sf_tema_publico': publico}
