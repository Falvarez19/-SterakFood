"""Personalización opcional. No modifica ventas, precios, fiscales ni impresión."""
from __future__ import annotations

import io
import hashlib
import re
from PIL import Image, ImageOps, UnidentifiedImageError
from django.conf import settings
from django.contrib import messages
from django.db.utils import OperationalError, ProgrammingError
from django.http import Http404, HttpResponse, HttpResponseNotModified, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.http import parse_etags
from django.core.cache import cache
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .context_processors import datos_marca, DEFAULTS
from .models import MarcaNegocio
from .pwa import manifest as manifest_pwa, nombre_gestion
from .sterak_ui import COLORES, apariencia_desde_formulario, campos_formulario

HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_IMAGE_SIDE = 1024


def autorizado(request):
    # Desktop vinculado valida la identidad web por su backend exclusivo.
    # El PIN operativo (dashboard_auth) nunca concede este permiso.
    return bool(request.user.is_authenticated and request.user.is_active
                and request.user.is_superuser)


def _leer_png(fichero):
    if fichero.size > MAX_UPLOAD_BYTES:
        raise ValueError('La imagen supera 2 MB. Usá PNG, JPG o WebP más liviano.')
    if not fichero.size:
        raise ValueError('El archivo está vacío.')
    contenido = fichero.read(MAX_UPLOAD_BYTES + 1)
    try:
        with Image.open(io.BytesIO(contenido)) as img:
            if img.format not in ('PNG', 'JPEG', 'WEBP'):
                raise ValueError('Solo se aceptan imágenes PNG, JPG o WebP.')
            w, h = img.size
            if w > 4000 or h > 4000 or w * h > 5_000_000:
                raise ValueError('La imagen es demasiado grande. Usá una imagen de hasta 4000 píxeles y 5 megapíxeles.')
            img = ImageOps.exif_transpose(img)
            img.load()
            img = img.convert('RGBA')
            img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
            salida = io.BytesIO()
            img.save(salida, format='PNG', optimize=True)
            if salida.tell() > MAX_UPLOAD_BYTES:
                raise ValueError('La imagen resultante supera 2 MB.')
            return salida.getvalue()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError('No se pudo leer la imagen. Probá otra imagen PNG, JPG o WebP.') from exc


def _marca_destino(request, nombre):
    url = reverse(nombre)
    if request.GET.get('sf_modal') == '1':
        url += '?sf_modal=1'
    return redirect(url)


@never_cache
@require_http_methods(['GET', 'POST'])
def configurar(request):
    from django.db import transaction
    from pedidos.publicaciones import guardar_multimedia, multimedia_configuracion
    if not autorizado(request):
        return _marca_destino(request, 'marca:acceso')
    registro, _ = MarcaNegocio.objects.get_or_create(pk=1)
    # MI_NEGOCIO_SIMPLE
    seccion = request.POST.get('seccion_negocio') or request.GET.get('seccion')
    mostrador = request.POST.get('mostrador_negocio') or request.GET.get('mostrador', '')
    if not (mostrador.isascii() and mostrador.isdecimal() and len(mostrador) <= 18):
        mostrador = ''
    from entregas_r25.models import PreferenciasEntrega
    from entregas_r25.service import preferencias_entrega
    from sterak_modules.authorization import operational_access
    gestionar_entregas = not getattr(settings, 'STERAK_DESKTOP_MODE', False) and operational_access(request)['sterak_pedidos']
    if seccion == 'entregas' and request.method == 'POST':
        if not gestionar_entregas:
            return HttpResponse(status=403)
        PreferenciasEntrega.objects.update_or_create(pk=1, defaults={
            'retiro': request.POST.get('retiro_web') == '1',
            'domicilio': request.POST.get('domicilio_web') == '1',
        })
        messages.success(request, 'Modalidades de entrega guardadas.')
        destino = _marca_destino(request, 'marca:configurar')
        destino['Location'] += ('&' if request.GET.get('sf_modal') == '1' else '?') + 'seccion=entregas'
        return destino
    if seccion not in ('datos', 'multimedia', 'apariencia', 'entregas') or (seccion == 'entregas' and not gestionar_entregas):
        seccion = 'datos'
    if request.method == 'POST':
        try:
            nombre = (request.POST.get('nombre') or '').strip()
            nombre_corto = (request.POST.get('nombre_corto') or '').strip()
            subtitulo = (request.POST.get('subtitulo') or '').strip()
            if not (2 <= len(nombre) <= 90 and 2 <= len(nombre_corto) <= 45 and len(subtitulo) <= 160):
                raise ValueError('Revisá el nombre, el nombre corto y el subtítulo.')
            campos = {}
            for key in ('color_principal', 'color_secundario', 'color_acento'):
                color = (request.POST.get(key) or '').strip()
                if not HEX.fullmatch(color):
                    raise ValueError('Los colores deben tener formato #RRGGBB.')
                campos[key] = color.upper()
            logos = {}
            for key, field in (('logo_png', 'logo'), ('logo_claro_png', 'logo_claro')):
                archivo = request.FILES.get(field)
                if archivo:
                    logos[key] = _leer_png(archivo)
                elif request.POST.get(f'borrar_{field}') == '1':
                    logos[key] = None
            # STERAKFOOD_6A_PERSONALIZACION_VISUAL
            from .visual_6a import cambios_visuales
            visual_6a = cambios_visuales(request, registro)
            if request.POST.get('ui_ajustes') == '1':
                visual_6a['apariencia_ui'] = apariencia_desde_formulario(request.POST, registro.apariencia_ui)
            registro.nombre = nombre
            registro.nombre_corto = nombre_corto
            registro.subtitulo = subtitulo
            for key, value in {**campos, **logos, **visual_6a}.items():
                setattr(registro, key, value)
            registro.colores_personalizados = any(
                campos[k].upper() != DEFAULTS[k].upper()
                for k in ('color_principal', 'color_secundario', 'color_acento')
            )
            with transaction.atomic():
                guardar_multimedia(request)
                registro.save()
            messages.success(request, 'Cambios guardados.')
            destino = _marca_destino(request, 'marca:configurar')
            if request.POST.get('seccion_negocio'):
                separador = '&' if request.GET.get('sf_modal') == '1' else '?'
                destino['Location'] += f'{separador}seccion={seccion}'
                if mostrador and seccion == 'multimedia':
                    destino['Location'] += f'&mostrador={mostrador}'
            return destino
        except ValueError as exc:
            messages.error(request, str(exc))
    from pedidos.models import Configuracion
    from pedidos.ventas_jornada import resumen_cajas

    return render(request, 'marca/configurar.html', {
        'seccion_negocio': seccion,
        'entregas_web': preferencias_entrega() if gestionar_entregas else None,
        'mostrador_negocio': mostrador,
        'marca_actual': registro,
        'multimedia': multimedia_configuracion(),
        'cajas_mostradores': resumen_cajas()['cajas'].values(),
        'salon_habilitado': Configuracion.objects.filter(pk=1).values_list(
            'salon_habilitado', flat=True).first() is not False,
        'sui_campos': campos_formulario(registro.apariencia_ui),
        'sui_colores': [(key, name, registro.apariencia_ui.get('color_' + key, ''))
                        for key, name in COLORES.items()],
        'puede_vincular_equipos': not getattr(settings, 'STERAK_DESKTOP_MODE', False),
    })


@never_cache
def tema_css(request):
    colores = datos_marca()
    prim, sec, ac = (colores[k] for k in ('color_principal','color_secundario','color_acento'))
    # Los únicos valores interpolados son hex validados por el formulario.
    for c in (prim, sec, ac):
        if not HEX.fullmatch(c):
            return HttpResponse('/* Tema inválido */', content_type='text/css', status=422)
    # Sin cambios explícitos: no introducir override que cambie la paleta SterakFood.
    if not colores['colores_personalizados']:
        contenido = '/* Paleta predeterminada. */\n'
    else:
        contenido = (
            ':root, body[data-theme="dark"], body[data-theme="light"] {'
            f'--naranja-sterak:{prim}; --naranja-brillo:{ac};'
            f'--azul-sanmartin:{prim}; --verde-sanmartin:{sec}; --dorado-sanmartin:{ac};'
            f'--marca-principal:{prim}; --marca-secundario:{sec}; --marca-acento:{ac};'
            '}\n'
        )
    response = HttpResponse(contenido, content_type='text/css; charset=utf-8')
    response['Cache-Control'] = 'no-store'
    return response


def _entregar_logo(campo, fallback):
    try:
        # El logo no necesita descargar el fondo o el GIF de portada.
        campos = ('logo_png', 'logo_claro_png') if campo == 'logo_claro_png' else ('logo_png',)
        row = MarcaNegocio.objects.filter(pk=1).only(*campos).first()
    except (OperationalError, ProgrammingError):
        row = None
    contenido = getattr(row, campo, None) if row else None
    if not contenido and campo == 'logo_claro_png' and row:
        contenido = row.logo_png  # Logo principal para ambos temas si no hay segundo.
    if not contenido:
        response = HttpResponseRedirect(static(fallback) + '?v=20261220identidad')
        response['Cache-Control'] = 'no-store'
        return response
    response = HttpResponse(bytes(contenido), content_type='image/png')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


def logo(request):
    return _entregar_logo('logo_png', 'img/logo.png')


def logo_claro(request):
    return _entregar_logo('logo_claro_png', 'img/logo_2.png')


# #rendimiento-maqueta: derivados web pequeños y transparentes, con originales disponibles.
@require_safe
def logo_web(request, variante):
    if variante not in ('principal', 'claro'):
        raise Http404
    campo = 'logo_claro_png' if variante == 'claro' else 'logo_png'
    respuesta = _entregar_logo(campo, 'img/logo_2.png' if variante == 'claro' else 'img/logo.png')
    if respuesta.status_code == 302:
        return HttpResponseRedirect(static(f'img/logo-web-{variante}.webp') + '?v=1')
    original = respuesta.content
    huella = hashlib.sha256(original).hexdigest()
    etag = f'"logo-web-v1-{huella}"'
    etiquetas = parse_etags(request.headers.get('If-None-Match', ''))
    if '*' in etiquetas or etag in etiquetas:
        resultado = HttpResponseNotModified()
    else:
        clave = f'logo-web-v1:{huella}'
        contenido = cache.get(clave)
        if contenido is None:
            try:
                with Image.open(io.BytesIO(original)) as imagen:
                    logo = imagen.convert('RGBA')
                    logo = logo.crop(logo.getbbox() or (0, 0, logo.width, logo.height))
                    logo.thumbnail((320, 320), Image.Resampling.LANCZOS)
                    salida = io.BytesIO()
                    logo.save(salida, format='WEBP', quality=90, method=6)
                    contenido = salida.getvalue()
            except (OSError, ValueError, Image.DecompressionBombError):
                return HttpResponseRedirect(static(f'img/logo-web-{variante}.webp') + '?v=1')
            cache.set(clave, contenido, 300)
        resultado = HttpResponse(contenido, content_type='image/webp')
    resultado['ETag'] = etag
    resultado['Cache-Control'] = 'public, max-age=300'
    resultado['X-Content-Type-Options'] = 'nosniff'
    return resultado


def manifiesto(request):
    return manifest_pwa()


# STERAKFOOD_4B_ACCESO_PROPIETARIO_START
@xframe_options_sameorigin
@never_cache
@require_http_methods(['GET', 'POST'])
def acceso(request, gestion=False):
    """Autenticación dentro de SterakFood, sin enviar al Django Admin.

    NO sustituir por el PIN del cajero: identidad visual y logos son ajustes
    de propietario. La sesión utiliza autenticación Django estándar + CSRF.
    """
    from django.contrib.auth import login as iniciar_sesion
    from django.contrib.auth.forms import AuthenticationForm

    if gestion and getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return HttpResponse(status=404)

    seccion = request.GET.get('seccion', '')
    if seccion not in ('mesas', 'caja', 'cuentas', 'pedidos', 'contingencia', 'dispositivos', 'historial'):
        seccion = ''

    def destino():
        if gestion:
            return redirect('gestion:' + (seccion or 'inicio'))
        return _marca_destino(request, 'marca:configurar')

    ajax = (not gestion and request.method == 'POST' and request.GET.get('sf_modal') == '1'
            and (request.headers.get('X-Requested-With') == 'XMLHttpRequest'
                 or request.GET.get('sf_ajax') == '1'))
    if autorizado(request):
        if ajax:
            return JsonResponse({'ok': True, 'next': reverse('marca:configurar') + '?sf_modal=1'})
        return destino()
    form = AuthenticationForm(request=request, data=request.POST or None)
    try:
        valid = request.method == 'POST' and form.is_valid()
    except (OperationalError, ProgrammingError) as exc:
        # Never log submitted credentials. Fail closed on database errors.
        import logging
        logging.getLogger(__name__).error('Acceso propietario: error de base (%s)', type(exc).__name__)
        if ajax:
            return JsonResponse({'ok': False, 'error': 'No se pudo guardar la identidad. Revisá el diagnóstico del sistema.'}, status=503)
        return HttpResponse('No se pudo validar el acceso. Revisá el diagnóstico.', status=503)
    if valid:
        usuario = form.get_user()
        if usuario.is_superuser and usuario.is_active:
            pos_activo = request.session.get('dashboard_auth') is True
            iniciar_sesion(request, usuario)
            if pos_activo:
                request.session['dashboard_auth'] = True
                request.session.set_expiry(0)
            if ajax:
                return JsonResponse({'ok': True, 'next': reverse('marca:configurar') + '?sf_modal=1'})
            return destino()
        form.add_error(None, 'Esta cuenta no tiene permiso para administrar la identidad del negocio.')
    if ajax:
        return JsonResponse({'ok': False, 'error': 'Usuario o contraseña incorrectos, o acceso no disponible. Verificá tus credenciales de la web.'}, status=401)
    # A linked Desktop may not authenticate with its old bootstrap password.
    propietario_central = False
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        from desktop6c.models import DesktopLink
        propietario_central = DesktopLink.objects.exists()
    return render(request, 'marca/acceso.html', {'form': form, 'sf_modal': not gestion and request.GET.get('sf_modal') == '1',
                                               'gestion_nombre': nombre_gestion() if gestion else '',
                                               'gestion_seccion': seccion if gestion else '',
                                               'propietario_central': propietario_central})
# STERAKFOOD_4B_ACCESO_PROPIETARIO_END

@never_cache
@require_POST
def cerrar_propietario(request):
    """Revoca la identidad Django, sin convertirla en autorización del POS."""
    from django.contrib.auth import logout

    pos_activo = request.session.get('dashboard_auth') is True
    if request.user.is_authenticated or '_auth_user_id' in request.session:
        # Django invalida la sesión anterior. Solo conservamos el permiso
        # operativo que ya existía; nunca se concede a partir del propietario.
        logout(request)
        if pos_activo:
            request.session['dashboard_auth'] = True
            request.session.set_expiry(0)
    if request.POST.get('volver') == 'panel':
        return redirect('pedidos:panel_control')
    return HttpResponse(status=204)


# STERAKFOOD_PASO_4E_ARCA_SOLO_PROPIETARIO
# Credenciales ARCA NUNCA se transmiten desde esta pagina ni se registran.
@never_cache
@require_http_methods(['GET', 'POST'])
def arca_propietario(request):
    """Administracion fiscal. No admite el PIN del cajero como autorizacion."""
    from django.contrib import messages as mensajes
    from pedidos.models import ConfiguracionFiscal

    if not autorizado(request):
        return redirect('marca:acceso')
    fiscal, _ = ConfiguracionFiscal.objects.get_or_create(pk=1)
    if request.method == 'POST':
        from pedidos.views import _cuit_valido
        razon = (request.POST.get('razon_social') or '').strip()
        cuit = (request.POST.get('cuit') or '').replace(' ', '').replace('-', '')
        condicion = (request.POST.get('condicion_iva') or '').strip()
        domicilio = (request.POST.get('domicilio_fiscal') or '').strip()
        pv_raw = (request.POST.get('punto_venta_referencia') or '').strip()
        if len(razon) > 180 or len(domicilio) > 220:
            mensajes.error(request, 'Los datos fiscales superan la longitud permitida.')
        elif cuit and not _cuit_valido(cuit):
            mensajes.error(request, 'El CUIT no es valido.')
        elif condicion not in dict(ConfiguracionFiscal.CONDICIONES_IVA):
            mensajes.error(request, 'Condicion impositiva no valida.')
        elif pv_raw and (not pv_raw.isascii() or not pv_raw.isdigit() or not 1 <= int(pv_raw) <= 99999):
            mensajes.error(request, 'El punto de venta debe estar entre 1 y 99999.')
        else:
            # STERAKFOOD_5A_VISTA_INTEGRADA
            _cambio_fiscal_5a = (fiscal.cuit != cuit or fiscal.condicion_iva != condicion
                or fiscal.punto_venta_referencia != (int(pv_raw) if pv_raw else None)
                or fiscal.razon_social != razon or fiscal.domicilio_fiscal != domicilio)
            fiscal.razon_social = razon
            fiscal.cuit = cuit
            fiscal.condicion_iva = condicion
            fiscal.domicilio_fiscal = domicilio
            fiscal.punto_venta_referencia = int(pv_raw) if pv_raw else None
            fiscal.save()
            if _cambio_fiscal_5a:
                from .arca_vault_5a import invalidar_por_cambio_fiscal
                invalidar_por_cambio_fiscal()
            mensajes.success(request, 'Datos fiscales guardados. La emision sigue su configuracion independiente.')
            return redirect('marca:arca_propietario')
    # SOLO indicadores booleanos, nunca P12, contrasenas, token o clave privada.
    # STERAKFOOD_5C_RESUMEN_FISCAL
    # Reflejar únicamente las credenciales de Mi negocio, no variables legadas.
    estado = {
        'entorno': 'homologacion',
        'emision_habilitada': False,
        'certificado_configurado': False,
        'punto_venta_configurado': False,
    }
    from .models import ArcaCredencial
    try:
        _estado_5a = ArcaCredencial.objects.filter(activa=True).first()
        if ArcaCredencial.objects.exists():
            estado['emision_habilitada'] = bool(_estado_5a)
            estado['certificado_configurado'] = True
            estado['punto_venta_configurado'] = True
            estado['entorno'] = _estado_5a.entorno if _estado_5a else 'pendiente de activar'
    except (OperationalError, ProgrammingError):
        pass
    from .arca_compatibilidad_5c import resumen_fiscal_5c
    from .arca_vault_5a import boveda_disponible, estado_lectura_5a
    return render(request, 'marca/arca_propietario.html', {
        'compatibilidad_5c': resumen_fiscal_5c(fiscal.condicion_iva),
        'boveda_5a': boveda_disponible(),
        'arca_credenciales_5a': estado_lectura_5a(),
        'fiscal': fiscal,
        'condiciones_iva': ConfiguracionFiscal.CONDICIONES_IVA,
        'estado': estado,
    })
