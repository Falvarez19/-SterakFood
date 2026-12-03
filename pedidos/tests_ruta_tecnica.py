from django.contrib import admin
from django.conf import settings
from django.test import SimpleTestCase
from django.urls import resolve, reverse, Resolver404


class RutaTecnicaTests(SimpleTestCase):
    def test_admin_usa_ruta_configurada(self):
        self.assertEqual(reverse('admin:index'), '/' + settings.STERAK_ADMIN_PATH + '/')
        self.assertEqual(resolve(reverse('admin:index')).namespace, 'admin')

    def test_ruta_anterior_no_expone_django_admin(self):
        try:
            match = resolve('/admin/')
        except Resolver404:
            return
        self.assertNotEqual(match.namespace, 'admin')

    def test_admin_sigue_requiriendo_autenticacion(self):
        response = self.client.get(reverse('admin:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('admin:login'), response.url)
