"""R20: throttle login POSTs before password verification.

This is an application-level safeguard, per cache backend/process. Do not
trust X-Forwarded-For supplied by the client. A reverse proxy can group users
under one address; production also needs a trusted edge rate limiter.
"""
import hashlib
import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.urls import reverse


class LimiteAccesoMiddleware:
    WINDOW = 300
    LIMIT = 20

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method != 'POST':
            return self.get_response(request)
        path = request.path_info.rstrip('/')
        rutas = {
            reverse('pedidos:login_dashboard').rstrip('/'): 'pin',
            reverse('pedidos:ayuda_pin').rstrip('/'): 'ayuda_pin',
            reverse('marca:acceso').rstrip('/'): 'propietario',
            reverse('gestion:acceso').rstrip('/'): 'propietario',
            reverse('admin:login').rstrip('/'): 'admin',
        }
        rutas.update({
            reverse('desktop6c:pair').rstrip('/'): 'vinculacion_local',
            reverse('desktop6c:canjear_codigo').rstrip('/'): 'codigo_equipo',
            reverse('desktop6c:verify_owner').rstrip('/'): 'propietario_equipo',
            reverse('pedidos:procesar_pedido').rstrip('/'): 'checkout',
            reverse('pedidos:enviar_opinion').rstrip('/'): 'opinion',
        })
        scope = rutas.get(path)
        if not scope:
            return self.get_response(request)
        limit = {'checkout': 60, 'opinion': 30, 'codigo_equipo': 20, 'ayuda_pin': 4}.get(scope, self.LIMIT)
        # Fixed window, shared by sessions; cookie deletion cannot reset it.
        source = request.META.get('REMOTE_ADDR', '') or 'unknown'
        digest = hashlib.sha256(source.encode('utf-8')).hexdigest()
        window = int(time.time()) // self.WINDOW
        key = f'sf-r20-login:{scope}:{digest}:{window}'
        if cache.add(key, 1, timeout=self.WINDOW + 5):
            count = 1
        else:
            try:
                count = cache.incr(key)
            except ValueError:
                return HttpResponse('Acceso temporalmente limitado.', status=429,
                                    headers={'Retry-After': str(self.WINDOW), 'Cache-Control': 'no-store'})
        if count > limit:
            return HttpResponse('Demasiados intentos. Probá nuevamente en unos minutos.', status=429,
                                headers={'Retry-After': str(self.WINDOW), 'Cache-Control': 'no-store'})
        return self.get_response(request)


class PrivacidadOperativaMiddleware:
    """No almacenar paneles, sesiones y respuestas privadas en cachés HTTP.

    Las views mantienen sus comprobaciones de PIN, propietario o Bearer;
    esta capa evita divulgar resultados por caché compartida.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path_info
        private = (path.startswith(('/dashboard/', '/salon/', '/desktop/', '/api/', '/carrito/',
                                  '/seguimiento/', '/exito/', '/exito-nave/', '/procesar/', '/ticket-mesa/'))
                   or path.startswith('/' + settings.STERAK_ADMIN_PATH + '/')
                   or (path.startswith('/mi-negocio/') and not path.startswith(
                       ('/mi-negocio/logo', '/mi-negocio/tema.css', '/mi-negocio/menu-',
                        '/mi-negocio/manifest.webmanifest')) and path not in ('/mi-negocio/wifi/', '/mi-negocio/wifi/qr.png')))
        if private or (path.startswith('/gestion/') and request.resolver_match
                       and request.resolver_match.url_name not in ('manifest', 'worker')):
            response['Cache-Control'] = 'private, no-store'
        return response
