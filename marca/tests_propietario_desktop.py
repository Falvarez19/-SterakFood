"""Owner login is independent from the operational PIN in both environments."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import MarcaNegocio


@override_settings(SM_LOCAL_MODE=True, STERAK_DESKTOP_MODE=True)
class PropietarioDesktopR175C2(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_superuser(
            username='propietario-local', password='ClaveLocalPrueba123!',
            email='owner@example.test')
        self.staff = User.objects.create_user(
            username='cajero-local', password='ClaveCajeroPrueba123!', is_staff=True)

    def test_pin_operativo_no_es_propietario(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        response = self.client.post(reverse('marca:configurar'), {'nombre':'No autorizado'})
        self.assertRedirects(response, reverse('marca:acceso'), fetch_redirect_response=False)
        self.assertFalse(MarcaNegocio.objects.exists())

    def test_propietario_puede_ingresar_y_guardar(self):
        response = self.client.post(reverse('marca:acceso'), {
            'username':'propietario-local','password':'ClaveLocalPrueba123!'})
        self.assertRedirects(response, reverse('marca:configurar'))
        response = self.client.post(reverse('marca:configurar'), {
            'nombre':'Restaurante de prueba','nombre_corto':'Prueba',
            'color_principal':'#FF6600','color_secundario':'#FF6600',
            'color_acento':'#FF8533','tema_sistema':'bosque',
            'tema_publico_modo':'general','menu_fuente':'caligrafica'})
        self.assertRedirects(response, reverse('marca:configurar'), fetch_redirect_response=False)
        marca = MarcaNegocio.objects.get(pk=1)
        self.assertEqual(marca.tema_sistema,'bosque')
        self.assertEqual(marca.menu_fuente,'caligrafica')
        self.assertTrue(marca.tema_unificado)

    def test_cajero_no_puede_ingresar(self):
        response = self.client.post(reverse('marca:acceso'), {
            'username':'cajero-local','password':'ClaveCajeroPrueba123!'})
        self.assertContains(response,'no tiene permiso')
        self.client.force_login(self.staff)
        self.assertRedirects(self.client.get(reverse('marca:configurar')),
                             reverse('marca:acceso'), fetch_redirect_response=False)

    def test_propietario_inactivo_no_puede_ingresar(self):
        self.owner.is_active=False
        self.owner.save(update_fields=['is_active'])
        response=self.client.post(reverse('marca:acceso'), {
            'username':'propietario-local','password':'ClaveLocalPrueba123!'})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('_auth_user_id',self.client.session)
