"""Preferencias validadas de presentación. No cambian permisos ni lógica operativa."""
import re

TEMAS_ORIGINALES = {
    'clasico': 'Oscuro clásico', 'azulado': 'Oscuro azulado', 'crema': 'Crema', 'blanco': 'Blanco',
    'bosque': 'Verde bosque', 'vino': 'Borgoña', 'salvia': 'Salvia claro',
}
TEMAS_NUEVOS = {
    'premium-glow': 'Premium Glow', 'minimalist': 'Minimalist Premium',
    'delivery': 'Modern Delivery', 'dark-luxury': 'Dark Luxury', 'editorial': 'Editorial Gastronómico',
}
TEMAS = {**TEMAS_ORIGINALES, **TEMAS_NUEVOS}
CLAROS = ('crema', 'blanco', 'salvia', 'minimalist', 'delivery', 'editorial')
DISTRIBUCIONES = {
    'lista': 'Lista compacta', 'grilla': 'Cuadrícula', 'bento': 'Bento Grid',
    'editorial': 'Editorial', 'tradicional': 'Carta tradicional',
}
DENSIDADES = {'compacta': 'Compacta', 'normal': 'Normal', 'comoda': 'Cómoda'}
MODULOS = {
    'admin': 'Administración', 'operacion': 'Operación', 'salon': 'Salón POS y Caja Foodtruck',
    'buffet': 'Carta Buffet', 'foodtruck': 'Carta Foodtruck',
}
COLORES = {'texto': 'Texto', 'precios': 'Precios', 'fondo': 'Fondo', 'botones': 'Botones'}
CAMPOS = {
    **{f'tema_{modulo}': TEMAS for modulo in MODULOS},
    **{f'densidad_{modulo}': DENSIDADES for modulo in MODULOS},
    'lista_buffet': DISTRIBUCIONES,
    'lista_foodtruck': DISTRIBUCIONES,
    'foto': {'chica': 'Chica', 'normal': 'Normal', 'grande': 'Grande'},
    'descripciones': {'mostrar': 'Mostrar', 'ocultar': 'Ocultar'},
    'fotos_tradicional': {'mostrar': 'Mostrar', 'ocultar': 'Ocultar'},
    'brillo': {'suave': 'Suave', 'medio': 'Medio', 'alto': 'Alto'},
    'superficie': {'solida': 'Sólida', 'vidrio': 'Translúcida'},
}
HEX = re.compile(r'#[0-9a-fA-F]{6}\Z')


def validar_apariencia(datos, *, estricto=False):
    """Filtra también datos de versiones ajenas antes de aplicar el catálogo local."""
    if not isinstance(datos, dict):
        if estricto:
            raise ValueError('La apariencia debe contener opciones válidas.')
        return {}
    resultado = {}
    for clave, opciones in CAMPOS.items():
        valor = datos.get(clave, '')
        if isinstance(valor, str) and valor in opciones:
            resultado[clave] = valor
        elif valor and estricto:
            raise ValueError('Revisá las opciones de tema, distribución y densidad.')
    for clave in COLORES:
        valor = datos.get(f'color_{clave}', '')
        if isinstance(valor, str) and HEX.fullmatch(valor):
            resultado[f'color_{clave}'] = valor.upper()
        elif valor and estricto:
            raise ValueError('Los colores deben tener formato #RRGGBB.')
    return resultado


def apariencia_desde_formulario(post):
    return validar_apariencia({
        clave: post.get(f'ui_{clave}', '') for clave in (*CAMPOS, *(f'color_{c}' for c in COLORES))
    }, estricto=True)


def campos_formulario(preferencias):
    preferencias = validar_apariencia(preferencias)
    etiquetas = {
        **{f'tema_{clave}': f'Tema · {nombre}' for clave, nombre in MODULOS.items()},
        **{f'densidad_{clave}': f'Densidad · {nombre}' for clave, nombre in MODULOS.items()},
        'lista_buffet': 'Distribución Buffet', 'lista_foodtruck': 'Distribución Foodtruck',
        'foto': 'Tamaño de las fotos', 'descripciones': 'Descripciones',
        'fotos_tradicional': 'Fotos en carta tradicional',
        'brillo': 'Intensidad del brillo', 'superficie': 'Superficies públicas',
    }
    grupos = {f'{prefijo}_{modulo}': modulo for modulo in MODULOS for prefijo in ('tema', 'densidad', 'lista')}
    return [
        {'clave': clave, 'nombre': etiquetas[clave], 'opciones': opciones,
         'valor': preferencias.get(clave, ''), 'modulo': grupos.get(clave, '')}
        for clave, opciones in CAMPOS.items()
    ]


def modulo_ui(request, publico):
    match = request.resolver_match
    nombre = match.url_name if match else ''
    if publico:
        return 'foodtruck' if getattr(request, 'sterak_ui_puesto', None) == 'foodtruck' else 'buffet'
    if nombre in ('salon', 'caja_foodtruck', 'cuentas_ventana_salon', 'historial_ventas_6f12f', 'panel_menu_ventana', 'configuracion_operativa'):
        return 'salon'
    if nombre == 'panel_control' and request.GET.get('tab') in ('pedidos', 'cuentas', 'opiniones'):
        return 'operacion'
    return 'admin'
