"""Pantallas web de consulta para propietarios autenticados."""
import json
from datetime import date
from functools import wraps

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.models import Session
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from marca.pwa import manifest, nombre_gestion
from marca.views import autorizado
from pedidos.contingencia import contexto_contingencia
from pedidos.models import GestionSesion, GestionSuscripcion, Pedido

from .datos import caja_jornada, consumos_centrales, cuentas_activas, inicio_gestion
from .push import habilitado as push_habilitado
from .push import validar_suscripcion


def _sesion(request):
    clave = request.session.session_key
    cliente = request.headers.get('User-Agent', '')
    equipo = next((tipo for tipo in ('iPhone', 'iPad', 'Android', 'Windows', 'Mac', 'Linux')
                   if tipo in cliente), 'Navegador')
    sesion, _ = GestionSesion.objects.get_or_create(clave_sesion=clave, usuario=request.user,
                                                    defaults={'dispositivo': equipo,
                                                              'vence': request.session.get_expiry_date()})
    return sesion


def propietario(vista):
    @never_cache
    @wraps(vista)
    def protegida(request, *args, **kwargs):
        if getattr(settings, 'STERAK_DESKTOP_MODE', False):
            raise Http404
        if not autorizado(request):
            if request.method == 'POST':
                return JsonResponse({'error': 'Volvé a iniciar sesión como propietario.'}, status=403)
            destino = request.resolver_match.url_name
            parametros = {'seccion': destino} if destino != 'inicio' else None
            return redirect(reverse('gestion:acceso', query=parametros))
        return vista(request, *args, **kwargs)
    return protegida


def _pagina(request, pantalla, datos=None, tab=None):
    return render(request, f'gestion/{pantalla}.html',
                  {'gestion_nombre': nombre_gestion(), 'tab': tab or pantalla, **(datos or {})})


@require_GET
def manifiesto(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        raise Http404
    return manifest(privado=True)


@propietario
@require_GET
def inicio(request):
    _sesion(request)
    return _pagina(request, 'inicio', inicio_gestion())


@propietario
@require_GET
def mesas(request):
    return _pagina(request, 'mesas', {'mesas': consumos_centrales()})


@propietario
@require_GET
def caja(request):
    return _pagina(request, 'caja', caja_jornada())


@propietario
@require_GET
def historial(request):
    hoy = timezone.localdate()
    try:
        fecha = date.fromisoformat(request.GET.get('fecha', ''))
    except ValueError:
        fecha = hoy
    fecha = min(fecha, hoy)
    return _pagina(request, 'caja', {**caja_jornada(fecha), 'fecha': fecha, 'hoy': hoy}, tab='mas')


@propietario
@require_GET
def cuentas(request):
    filtro = request.GET.get('q', '').strip()[:80]
    queryset = cuentas_activas()
    if filtro:
        queryset = queryset.filter(nombre__icontains=filtro)
    return _pagina(request, 'cuentas', {'cuentas': queryset[:100], 'filtro': filtro})


@propietario
@require_GET
def cuenta(request, cuenta_id):
    cuenta = get_object_or_404(cuentas_activas(), pk=cuenta_id)
    return _pagina(request, 'cuenta', {'cuenta': cuenta, 'movimientos': cuenta.movimientos.all()[:100]}, tab='cuentas')


@propietario
@require_GET
def pedidos(request):
    lista = (Pedido.objects.filter(estado__in=('pendiente_confirmacion', 'pendiente', 'preparacion', 'listo'))
             .exclude(tipo_pago__in=('ticket_salon_temporal', 'pendiente_para_llevar'))
             .select_related('punto_venta').order_by('-fecha_creacion')[:60])
    return _pagina(request, 'pedidos', {'pedidos': lista}, tab='mas')


@propietario
@require_GET
def mas(request):
    return _pagina(request, 'mas')


@propietario
@require_GET
def contingencia(request):
    return _pagina(request, 'contingencia', contexto_contingencia(), tab='mas')


@propietario
@require_GET
def dispositivos(request):
    actual = _sesion(request)
    otros_activos = Session.objects.filter(expire_date__gt=timezone.now()).values('session_key')
    sesiones = request.user.gestionsesion_set.filter(clave_sesion__in=otros_activos).order_by('-creado')[:50]
    suscripciones = actual.suscripciones.order_by('-creada')
    return _pagina(request, 'dispositivos', {'actual': actual, 'sesiones': sesiones, 'suscripciones': suscripciones,
                    'vapid': settings.SM_VAPID_PUBLICA if push_habilitado() else ''}, tab='mas')


@propietario
@require_POST
def revocar(request, pk):
    with transaction.atomic():
        sesion = get_object_or_404(request.user.gestionsesion_set.select_for_update(), pk=pk)
        clave = sesion.clave_sesion
        sesion.delete()
        Session.objects.filter(session_key=clave).delete()
    if request.session.session_key == clave:
        logout(request)
        return redirect('gestion:acceso')
    return redirect('gestion:dispositivos')


@propietario
@require_POST
def configurar_push(request):
    sesion = _sesion(request)
    if len(request.body) > 4096:
        return JsonResponse({'error': 'Solicitud demasiado grande.'}, status=413)
    try:
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise TypeError('Solicitud inválida.')
        if datos.get('accion') == 'desactivar':
            sesion.suscripciones.all().delete()
        elif push_habilitado():
            endpoint, claves, eventos = validar_suscripcion(datos)
            GestionSuscripcion.objects.update_or_create(endpoint=endpoint,
                defaults={'sesion': sesion, 'claves': claves, 'eventos': eventos})
        else:
            return JsonResponse({'error': 'Notificaciones sin configurar en el servidor.'}, status=503)
    except (TypeError, ValueError, KeyError):
        return JsonResponse({'error': 'No se pudo validar la suscripción.'}, status=400)
    return JsonResponse({'ok': True})


@propietario
@require_POST
def salir(request):
    request.user.gestionsesion_set.filter(clave_sesion=request.session.session_key).delete()
    logout(request)
    return redirect('gestion:acceso')
