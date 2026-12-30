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
MODULOS = ('admin', 'buffet', 'foodtruck')
MODULOS_ANTERIORES = ('operacion', 'salon')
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


def readable_ink(color):
    """Contraste de texto sobre un color personalizado ya validado."""
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
    luminance = sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))
    return '#000' if luminance > .179 else '#fff'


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
    for ajuste, opciones in (('tema', TEMAS), ('densidad', DENSIDADES)):
        clave_panel = f'{ajuste}_admin'
        if clave_panel in resultado:
            continue
        # Los perfiles anteriores podían personalizar el salón o los pedidos por separado.
        for modulo in MODULOS_ANTERIORES:
            valor = datos.get(f'{ajuste}_{modulo}')
            if isinstance(valor, str) and valor in opciones:
                resultado[clave_panel] = valor
                break
    for clave in COLORES:
        valor = datos.get(f'color_{clave}', '')
        if isinstance(valor, str) and HEX.fullmatch(valor):
            resultado[f'color_{clave}'] = valor.upper()
        elif valor and estricto:
            raise ValueError('Los colores deben tener formato #RRGGBB.')
    return resultado


def apariencia_desde_formulario(post, anterior=None):
    """Actualiza solo campos enviados, incluso cuando se desmarca un ajuste."""
    claves = (*CAMPOS, *(f'color_{c}' for c in COLORES))
    enviados = {clave: post.get(f'ui_{clave}', '') for clave in claves if f'ui_{clave}' in post}
    cambios = validar_apariencia(enviados, estricto=True)
    resultado = dict(anterior) if isinstance(anterior, dict) else {}
    for clave in enviados:
        resultado.pop(clave, None)
        if clave in ('tema_admin', 'densidad_admin'):
            prefijo = clave.split('_')[0]
            for modulo in MODULOS_ANTERIORES:
                resultado.pop(f'{prefijo}_{modulo}', None)
    resultado.update(cambios)
    return resultado


def campos_formulario(preferencias):
    preferencias = validar_apariencia(preferencias)
    etiquetas = {
        **{f'tema_{clave}': 'Tema' for clave in MODULOS},
        **{f'densidad_{clave}': 'Espaciado' for clave in MODULOS},
        'lista_buffet': 'Distribución', 'lista_foodtruck': 'Distribución',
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
