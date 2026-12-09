"""Regression: compact access windows preserve PIN/owner separation."""
import secrets
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from pedidos.models import Pedido, PuntoVenta

@override_settings(ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False,
                   PANEL_PIN='482761', PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CompactAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.pin = reverse('pedidos:login_dashboard')
        self.salon = reverse('pedidos:salon')
        self.owner_login = reverse('marca:acceso')
        self.config = reverse('marca:configurar')
        self.password = secrets.token_urlsafe(24)
        self.owner = get_user_model().objects.create_superuser(
            username='owner_test', password=self.password)

    def test_pin_starts_salon_without_owner_login(self):
        self.assertContains(self.client.get(self.pin), 'name="pin"')
        r = self.client.post(self.pin, {'pin':'482761', 'next':self.salon})
        self.assertRedirects(r,self.salon,fetch_redirect_response=False)
        self.assertTrue(self.client.session.get('dashboard_auth'))
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_pin_does_not_grant_owner_access(self):
        self.client.post(self.pin, {'pin':'482761'})
        r = self.client.get(self.config+'?sf_modal=1')
        self.assertRedirects(r,self.owner_login+'?sf_modal=1',fetch_redirect_response=False)

    def test_pedidos_filtra_por_mostrador_y_oculta_ventas_anuladas_del_corte(self):
        buffet = PuntoVenta.objects.create(slug='menu', nombre='Buffet / Menú')
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        pedido_buffet = Pedido.objects.create(punto_venta=buffet, tipo_pago='efectivo')
        pedido_foodtruck = Pedido.objects.create(punto_venta=foodtruck, tipo_pago='efectivo')
        anterior = Pedido.objects.create(tipo_pago='efectivo')
        anulado = Pedido.objects.create(punto_venta=foodtruck, estado='cancelado', archivado_ventas=True,
                                       tipo_entrega='para_llevar', tipo_pago='efectivo')
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        panel = reverse('pedidos:panel_control')

        for filtro, pedidos in (
            ('', [pedido_buffet, pedido_foodtruck, anterior]),
            ('menu', [pedido_buffet, anterior]),
            ('foodtruck', [pedido_foodtruck]),
            ('desconocido', [pedido_buffet, pedido_foodtruck, anterior]),
        ):
            with self.subTest(mostrador=filtro):
                pagina = self.client.get(panel, {'tab': 'pedidos', 'mostrador': filtro})
                self.assertEqual(set(pagina.context['pedidos']), set(pedidos))
                self.assertEqual(pagina.context['pedidos_pendientes_count'], 3)
                self.assertNotContains(pagina, f'id="pedido-{anulado.pk}"')
                self.assertContains(pagina, 'aria-label="Filtrar pedidos por mostrador"')

    def test_owner_login_preserves_modal(self):
        r = self.client.get(self.owner_login+'?sf_modal=1')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r['X-Frame-Options'],'SAMEORIGIN')
        self.assertContains(r,'data-sf-access-window="owner"')
        r = self.client.post(self.owner_login+'?sf_modal=1',
                             {'username':self.owner.username,'password':self.password})
        self.assertRedirects(r,self.config+'?sf_modal=1',fetch_redirect_response=False)

    def test_bad_owner_password_keeps_modal_and_no_identity(self):
        r = self.client.post(self.owner_login+'?sf_modal=1',
                             {'username':self.owner.username,'password':'incorrecta'})
        self.assertContains(r,'sf-access-embedded')
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_owner_access_outside_modal_keeps_original_redirect(self):
        r = self.client.post(self.owner_login,
                             {'username':self.owner.username,'password':self.password})
        self.assertRedirects(r,self.config,fetch_redirect_response=False)

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_linked_desktop_goes_to_protected_salon(self):
        with patch('desktop6c.views.DesktopLink.objects.exists',return_value=True):
            r = self.client.get(reverse('desktop6c:home'))
        self.assertRedirects(r,self.salon,fetch_redirect_response=False)
        r = self.client.get(self.salon)
        self.assertRedirects(r,self.pin+'?next='+self.salon,fetch_redirect_response=False)

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_unlinked_desktop_still_requires_pairing(self):
        with patch('desktop6c.views.DesktopLink.objects.exists',return_value=False):
            r = self.client.get(reverse('desktop6c:home'))
        self.assertRedirects(r,reverse('desktop6c:pair'),fetch_redirect_response=False)

    def test_close_owner_keeps_pos_and_requires_credentials_again(self):
        self.client.post(self.pin, {'pin':'482761','next':self.salon})
        self.client.post(self.owner_login+'?sf_modal=1',
                         {'username':self.owner.username,'password':self.password})
        self.assertIn('_auth_user_id',self.client.session)
        old_key = self.client.session.session_key
        endpoint = reverse('marca:cerrar_propietario')
        self.assertEqual(self.client.post(endpoint).status_code,204)
        self.assertNotIn('_auth_user_id',self.client.session)
        self.assertNotEqual(self.client.session.session_key,old_key)
        self.assertTrue(self.client.session.get('dashboard_auth'))
        self.assertRedirects(self.client.get(self.config+'?sf_modal=1'),
                             self.owner_login+'?sf_modal=1',fetch_redirect_response=False)
        self.assertContains(self.client.get(self.owner_login+'?sf_modal=1'),'name="password"')

    def test_logout_without_pos_cannot_grant_pin_permission(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(reverse('marca:cerrar_propietario')).status_code,204)
        self.assertNotIn('_auth_user_id',self.client.session)
        self.assertFalse(self.client.session.get('dashboard_auth'))

    def test_close_owner_requires_post_and_csrf(self):
        endpoint = reverse('marca:cerrar_propietario')
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.get(endpoint).status_code,405)
        self.assertEqual(client.post(endpoint).status_code,403)
        self.assertIn('_auth_user_id',client.session)
        client.get(self.pin)
        # The login form issues a cookie; an actual protected POST is required.
        token = client.cookies['csrftoken'].value
        self.assertEqual(client.post(endpoint, HTTP_X_CSRFTOKEN=token).status_code,204)
        self.assertNotIn('_auth_user_id',client.session)

    def test_repeated_close_without_owner_preserves_existing_pin(self):
        self.client.post(self.pin, {'pin':'482761'})
        endpoint = reverse('marca:cerrar_propietario')
        self.assertEqual(self.client.post(endpoint).status_code,204)
        self.assertEqual(self.client.post(endpoint).status_code,204)
        self.assertTrue(self.client.session.get('dashboard_auth'))

    def test_modal_ajax_bad_password_returns_visible_error(self):
        r = self.client.post(self.owner_login+'?sf_modal=1',
            {'username':self.owner.username,'password':'incorrecta'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code,401)
        self.assertFalse(r.json()['ok'])
        self.assertIn('error',r.json())
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_modal_ajax_success_preserves_pos_and_closes(self):
        self.client.post(self.pin, {'pin':'482761'})
        r = self.client.post(self.owner_login+'?sf_modal=1',
            {'username':self.owner.username,'password':self.password},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),{'ok':True,'next':self.config+'?sf_modal=1'})
        self.assertTrue(self.client.session.get('dashboard_auth'))
        self.assertEqual(self.client.get(r.json()['next']).status_code,200)
        self.assertEqual(self.client.post(reverse('marca:cerrar_propietario')).status_code,204)
        self.assertNotIn('_auth_user_id',self.client.session)
        self.assertTrue(self.client.session.get('dashboard_auth'))

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_carta_local_solo_consulta(self):
        url = reverse('pedidos:carta_pos') + '?sf_modal=1'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.post(self.pin, {'pin':'482761'})
        session = self.client.session
        session['carrito'] = {'test': {'cantidad': 2}}
        session.save()
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['X-Frame-Options'], 'SAMEORIGIN')
        self.assertFalse(r.context['buffet_habilitado'])
        self.assertTrue(r.context['carta_preview'])
        self.assertEqual(self.client.session['carrito'], {'test': {'cantidad': 2}})
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_cabecera_menu_usa_fondo_y_no_portada(self):
        from marca.models import MarcaNegocio
        marca, _ = MarcaNegocio.objects.get_or_create(pk=1)
        marca.menu_fondo_archivo = b'background-test'
        marca.menu_portada_archivo = b'cover-test'
        marca.menu_portada_mime = 'image/webp'
        for diseno in ('original', 'sterak_20', 'sterak_25', 'sterak_30', 'sterak_40'):
            marca.menu_diseno = diseno
            marca.save()
            with self.subTest(diseno=diseno):
                response = self.client.get(reverse('pedidos:inicio'))
                self.assertContains(response, 'id="sf-r25-menu-hero"')
                self.assertNotContains(response, 'class="sf-r25-hero-photo"')
                css = self.client.get(reverse('marca:menu_tema_css_6a'))
                self.assertContains(css, '--sf-hero-fondo: url("' + reverse('marca:menu_fondo_6a') + '")')
        marca.menu_fondo_archivo = None
        marca.save()
        css = self.client.get(reverse('marca:menu_tema_css_6a'))
        self.assertNotContains(css, '--sf-hero-fondo')

    def test_menu_r26_sin_pantalla_bloqueante_y_con_medicion(self):
        r = self.client.get(reverse('pedidos:inicio'))
        self.assertContains(r, 'id="sf-r25-menu-hero"')
        self.assertNotContains(r, 'id="pantalla-carga"')
        self.assertNotContains(r, 'img/wok.gif')
        self.assertRegex(r['Server-Timing'], r'^app;dur=\d+\.\d+$')

    def test_r26_css_no_descarga_imagenes_binarias(self):
        from marca.models import MarcaNegocio
        from marca.visual_6a import menu_tema_css
        from django.test import RequestFactory
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        marca, _ = MarcaNegocio.objects.get_or_create(pk=1)
        marca.menu_fondo_archivo = b'fondo-test'
        marca.menu_portada_archivo = b'portada-test'
        marca.logo_png = b'logo-test'
        marca.save()
        request = RequestFactory().get(reverse('marca:menu_tema_css_6a'))
        with CaptureQueriesContext(connection) as queries:
            response = menu_tema_css(request)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'--sf-hero-fondo:', response.content)
        self.assertEqual(len(queries), 1)
        sql = queries[0]['sql'].lower()
        self.assertNotIn('menu_portada_archivo', sql)
        self.assertNotIn('logo_png', sql)
        self.assertNotIn('logo_claro_png', sql)

    def test_r26_bundle_publico_y_pos_independientes(self):
        from generar_bundle_publico import FOLDER, bundle
        source = (FOLDER / 'sterakfood.js').read_text(encoding='utf-8')
        public = (FOLDER / 'sterakfood_publico.js').read_text(encoding='utf-8')
        self.assertEqual(public, bundle(source))
        self.assertLess(len(public), len(source) * .75)
        self.assertContains(self.client.get(reverse('pedidos:inicio')), 'script/sterakfood_publico.js')
        self.assertNotContains(self.client.get(reverse('pedidos:inicio')), 'script/sterakfood.js')
        self.client.post(self.pin, {'pin': '482761'})
        r = self.client.get(self.salon)
        self.assertContains(r, 'script/sterakfood.js')
        self.assertNotContains(r, 'script/sterakfood_publico.js')

    def test_r26_fotos_cache_no_omite_revision(self):
        from pedidos import fotos_r174 as fotos
        from django.test import RequestFactory
        request = RequestFactory().get('/catalogo/foto/320/productos_img/test.jpg')
        name = 'productos_img/test.jpg'
        fotos._VARIANT_CACHE.clear()
        self.addCleanup(fotos._VARIANT_CACHE.clear)
        with patch.object(fotos, '_neon', return_value=True), patch.object(
                fotos, '_source_info', return_value=('revision-a', 100)) as info, patch.object(
                fotos, 'get_variant', return_value=(b'foto-a', fotos._key(name, 'revision-a', 100, 320), False)) as variant:
            first = fotos.foto_optimizada(request, 320, name)
            second = fotos.foto_optimizada(request, 320, name)
            self.assertEqual(first.content, second.content)
            self.assertEqual(variant.call_count, 1)
            self.assertEqual(info.call_count, 2)
            info.return_value = ('revision-b', 100)
            variant.return_value = (b'foto-b', fotos._key(name, 'revision-b', 100, 320), False)
            third = fotos.foto_optimizada(request, 320, name)
            self.assertEqual(third.content, b'foto-b')
            self.assertNotEqual(first['ETag'], third['ETag'])
            self.assertEqual(variant.call_count, 2)

    def test_r26_carrito_agrupa_consultas_sin_aceptar_precio_cliente(self):
        from pedidos.models import Categoria, Producto
        from pedidos.views import ver_carrito
        from django.test import RequestFactory
        categoria = Categoria.objects.create(nombre='R26 cafe')
        producto = Producto.objects.create(nombre='R26 cafe', categoria=categoria, precio=120)
        request = RequestFactory().get('/carrito/ver/')
        request.session = {'carrito': {
            'a': {'producto_id': producto.pk, 'cantidad': 2, 'precio': 1},
            'b': {'producto_id': producto.pk, 'cantidad': 1, 'precio': 1},
            'invalido': {'producto_id': producto.pk, 'cantidad': 100},
            'faltante': {'producto_id': 2**62, 'cantidad': 1},
        }}
        import json
        with self.assertNumQueries(1):
            response = ver_carrito(request)
        data = json.loads(response.content)
        self.assertEqual(data['total_general'], 360.0)
        self.assertEqual(len(data['items']), 2)
