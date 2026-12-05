from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from unittest.mock import patch
from .models import PreferenciasPago
from .pagos import disponibles, permitido

class PagosR25Tests(TestCase):
    def test_efectivo_desactivado(self):
        PreferenciasPago.objects.filter(pk=1).update(efectivo=False)
        self.assertFalse(permitido('efectivo'))
    def test_modo_nunca_habilitado(self):
        PreferenciasPago.objects.filter(pk=1).update(mostrar_modo=True)
        self.assertFalse(permitido('nave'))
    @patch('entregas_r25.pagos.mp_configurado',return_value=True)
    def test_mp_desactivado(self,_):
        PreferenciasPago.objects.filter(pk=1).update(mercadopago=False)
        self.assertFalse(permitido('mercadopago'))
    @patch('entregas_r25.pagos.mp_configurado',return_value=False)
    def test_mp_sin_credenciales(self,_):
        self.assertFalse(permitido('mercadopago'))
    def test_pin_no_autoriza(self):
        s=self.client.session;s['dashboard_auth']=True;s.save()
        self.assertEqual(self.client.post(reverse('pedidos:r25_pagos_configurar'),{'formulario':'r25g4'}).status_code,403)
    def test_propietario_guarda(self):
        u=get_user_model().objects.create_superuser(username='propietario_test',password='test-only-strong-password')
        self.client.force_login(u)
        r=self.client.post(reverse('pedidos:r25_pagos_configurar'),{'formulario':'r25g4','efectivo':'1'})
        self.assertEqual(r.status_code,302)
        p=PreferenciasPago.objects.get(pk=1);self.assertTrue(p.efectivo);self.assertFalse(p.mercadopago)
    def test_csrf(self):
        u=get_user_model().objects.create_superuser(username='propietario_csrf',password='test-only-strong-password')
        c=Client(enforce_csrf_checks=True);c.force_login(u)
        self.assertEqual(c.post(reverse('pedidos:r25_pagos_configurar'),{'formulario':'r25g4'}).status_code,403)
