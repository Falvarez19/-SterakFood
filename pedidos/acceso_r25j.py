"""R25J: identidad Django para POS, sin convertir el PIN en permiso de usuario.
El interruptor es reversible; las rutas de equipos mantienen su autenticación propia.
"""
from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm, UserCreationForm
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

CASHIER_GROUP = 'SterakFood Cajeros'

# Denegación por defecto para cajeros. Las rutas nuevas necesitan revisión explícita.
CASHIER_ROUTES = {
    'pedidos:salon': {'GET', 'HEAD'},
    'pedidos:catalogo_salon_api': {'GET', 'HEAD'},
    'pedidos:salon_layout_api': {'GET', 'HEAD'},
    'pedidos:estado_enlace_salon': {'GET', 'HEAD'},
    'pedidos:salon_resumen_ventas_api': {'GET', 'HEAD'},
    'pedidos:historial_ventas_6f12f': {'GET', 'HEAD'},
    'pedidos:historial_ticket_r42': {'GET', 'HEAD'},
    'pedidos:estado_ticket_salon': {'GET', 'HEAD'},
    'pedidos:estado_cobro_salon': {'GET', 'HEAD'},
    'pedidos:salon_pedidos_web_api': {'GET', 'HEAD'},
    'pedidos:imprimir_ticket_salon': {'POST'},
    'pedidos:cobrar_mesa_salon': {'POST'},
    'pedidos:respaldo_mesas_local_api': {'GET', 'HEAD', 'POST'},
    'pedidos:sf12d_mesas_compartidas': {'GET', 'HEAD', 'POST'},
    'sf12_estado_web': {'GET', 'HEAD'},
    'pedidos:pedidos_para_llevar': {'GET', 'HEAD', 'POST'},
    'pedidos:cobrar_para_llevar': {'POST'},
    'pedidos:estado_para_llevar': {'POST'},
    'pedidos:r25_contacto': {'GET', 'HEAD', 'POST'},
    'pedidos:r25_direcciones': {'GET', 'HEAD', 'POST'},
    'pedidos:cuentas_ventana_salon': {'GET', 'HEAD'},
    'pedidos:crear_cuenta_corriente': {'POST'},
    'pedidos:agregar_movimiento_cuenta': {'POST'},
    'pedidos:saldar_cuenta_corriente': {'POST'},
    'pedidos:imprimir_comprobante_cuenta': {'POST'},
    'pedidos:imprimir_estado_cuenta': {'POST'},
    'pedidos:login_dashboard': {'GET', 'HEAD', 'POST'},
    'pedidos:r25j_logout': {'POST'},
    'desktop6c:home': {'GET', 'HEAD'},
    'pedidos:panel_control': {'GET', 'HEAD'},
    'pedidos:inicio': {'GET', 'HEAD'},
    'pedidos:bienvenida': {'GET', 'HEAD'},
    'pedidos:foto_optimizada_r174': {'GET', 'HEAD'},
    'marca:logo': {'GET', 'HEAD'},
    'marca:logo_claro': {'GET', 'HEAD'},
    'marca:tema_css': {'GET', 'HEAD'},
    'marca:menu_tema_css_6a': {'GET', 'HEAD'},
    'marca:menu_fondo_6a': {'GET', 'HEAD'},
    'marca:menu_portada_6a': {'GET', 'HEAD'},
    'marca:manifiesto': {'GET', 'HEAD'},
    'marca:wifi_publico': {'GET', 'HEAD'},
    'marca:wifi_qr': {'GET', 'HEAD'},
}

def enabled():
    return getattr(settings, 'STERAK_AUTH_R25J', False) is True

def role(user):
    if not user.is_authenticated or not user.is_active:
        return ''
    if user.is_superuser:
        return 'owner'
    if not user.is_staff and user.groups.filter(name=CASHIER_GROUP).exists():
        return 'cashier'
    return ''

def denied():
    return HttpResponseForbidden('Esta acción requiere permiso de propietario.',
                                 headers={'Cache-Control': 'private, no-store'})

class AccessMiddleware:
    """Revalidar en cada solicitud; una sesión PIN anterior no autoriza el POS."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.sf_auth_unified = enabled()
        request.sf_auth_role = ''
        if not request.sf_auth_unified:
            if request.session.pop('r25j_identity', False):
                request.session.pop('dashboard_auth', None)
            return self.get_response(request)
        request.sf_auth_role = role(request.user)
        # Invalidate the old PIN session. The compatibility bit exists only in
        # memory during this request, never in the saved Django session.
        # Django 5.2 SessionBase._session is the loaded dict; using it here
        # avoids a database write on every read-only POS polling request.
        request.session.pop('dashboard_auth', None)
        request.session.pop('r25j_identity', None)
        loaded = request.session._session
        if request.sf_auth_role:
            loaded['dashboard_auth'] = True
        try:
            return self.get_response(request)
        finally:
            loaded.pop('dashboard_auth', None)
            request.session.pop('dashboard_auth', None)
            request.session.pop('r25j_identity', None)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not request.sf_auth_unified or request.sf_auth_role != 'cashier':
            return None
        name = request.resolver_match.view_name
        # Un cajero navega al salón, nunca al dashboard de administración.
        if name == 'pedidos:panel_control' and request.method in ('GET', 'HEAD'):
            return redirect('pedidos:salon')
        if request.method in CASHIER_ROUTES.get(name, set()):
            return None
        # Archivos públicos: la vista original conserva la validación de rutas.
        if request.method in ('GET', 'HEAD') and request.path_info.startswith(
            ('/media/', '/desktop-assets/', '/static/')
        ):
            return None
        if request.method in ('GET', 'HEAD') and request.path_info in ('/manifest.json', '/sw.js'):
            return None
        return denied()

def _destination(request, user_role):
    wanted = request.POST.get('next') or request.GET.get('next')
    if user_role == 'cashier':
        return 'pedidos:salon'
    if wanted == reverse('marca:configurar'):
        return 'marca:configurar'
    if wanted == reverse('pedidos:salon'):
        return 'pedidos:salon'
    return 'pedidos:panel_control'

@never_cache
@require_http_methods(['GET', 'POST'])
def unified_login(request):
    if not enabled():
        raise Http404
    current = role(request.user)
    if current:
        return redirect(_destination(request, current))
    form = AuthenticationForm(request, data=request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        user_role = role(user)
        if user_role:
            login(request, user)
            request.session.set_expiry(0)
            return redirect(_destination(request, user_role))
        form.add_error(None, 'Esta cuenta no tiene acceso operativo.')
    wanted = request.POST.get('next') or request.GET.get('next') or ''
    if wanted not in (reverse('pedidos:salon'), reverse('marca:configurar')):
        wanted = ''
    return render(request, 'pedidos/acceso_unificado_r25j.html', {'form': form, 'destino': wanted})

@never_cache
@require_POST
def cerrar_sesion(request):
    if not enabled():
        raise Http404
    logout(request)
    return redirect('pedidos:login_dashboard')

def _cashiers():
    return get_user_model().objects.filter(groups__name=CASHIER_GROUP,
                                          is_superuser=False, is_staff=False).distinct()

@never_cache
@require_http_methods(['GET', 'POST'])
def usuarios(request):
    if not enabled():
        raise Http404
    if role(request.user) != 'owner':
        return denied()
    form = UserCreationForm()
    reset_form = None
    selected = None
    error = ''
    if request.method == 'POST':
        # Reautenticar con la misma cuenta, no con un segundo PIN.
        if not request.user.check_password(request.POST.get('owner_password', '')):
            return HttpResponseForbidden('Contraseña del propietario incorrecta.',
                                         headers={'Cache-Control': 'private, no-store'})
        action = request.POST.get('action')
        if action == 'create':
            form = UserCreationForm(request.POST)
            if form.is_valid():
                try:
                    with transaction.atomic():
                        user = form.save(commit=False)
                        user.is_staff = False
                        user.is_superuser = False
                        user.save()
                        group, _ = Group.objects.get_or_create(name=CASHIER_GROUP)
                        user.groups.add(group)
                    return redirect('marca:r25j_usuarios')
                except IntegrityError:
                    form.add_error('username', 'Este usuario ya existe.')
        elif action in ('activate', 'deactivate', 'reset'):
            raw_id = request.POST.get('user_id', '')
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 18:
                return denied()
            with transaction.atomic():
                selected = get_object_or_404(_cashiers(), pk=int(raw_id))
                if action == 'reset':
                    reset_form = SetPasswordForm(selected, request.POST)
                    if reset_form.is_valid():
                        reset_form.save()
                        return redirect('marca:r25j_usuarios')
                else:
                    selected.is_active = action == 'activate'
                    selected.save(update_fields=['is_active'])
                    return redirect('marca:r25j_usuarios')
        else:
            error = 'Operación no reconocida.'
    return render(request, 'marca/usuarios_r25j.html', {
        'form': form, 'cajeros': _cashiers().order_by('username'),
        'reset_form': reset_form, 'selected': selected, 'error': error,
    })
