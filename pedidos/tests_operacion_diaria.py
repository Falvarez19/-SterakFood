from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.operativa import _aplicar_cierres
from desktop6c.models import WebInstallation
from desktop6e.cuentas_sync import aplicar
from desktop6e.models import Desktop6eInbox, Desktop6eOutbox
from desktop6e.protocol import sha
from desktop6e.sender import enviar_pendientes

from .horarios_mostrador import acepta_pedidos
from .models import (ArqueoCajaDiario, CuentaCorriente, MovimientoCuentaCorriente, OperacionCobroSalon, Pedido,
                     PuntoVenta)
from .ventas_jornada import resumen_cajas


class OperacionDiariaTests(TestCase):
    def test_horario_de_madrugada_y_apertura_excepcional(self):
        puesto = PuntoVenta(slug='terraza', horario_pedidos={'0': ['18:00', '02:00']})
        hora = datetime(2026, 12, 8, 1, tzinfo=ZoneInfo('America/Argentina/Buenos_Aires'))
        self.assertTrue(acepta_pedidos(puesto, hora))
        self.assertFalse(acepta_pedidos(puesto, hora + timedelta(hours=1)))
        puesto.apertura_hasta = hora + timedelta(hours=4)
        self.assertTrue(acepta_pedidos(puesto, hora + timedelta(hours=2)))
        puesto.abierto = False
        self.assertFalse(acepta_pedidos(puesto, hora))

    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_venta_de_salon_llega_una_vez_y_conserva_el_dia_despues_de_archivar(self):
        instalacion = WebInstallation.objects.create()
        operacion = str(uuid4())
        ahora = timezone.now()
        datos = {'operacion_id': operacion, 'fecha': ahora.isoformat(), 'total': '600', 'medio': 'efectivo', 'mesa': '24'}
        for indice in (1, 2):
            Desktop6eInbox.objects.create(
                event_id=uuid4(), device_id=uuid4(), installation_id=instalacion.instance_id,
                tipo='venta.salon', origen=f'pedido:{indice}', payload=datos, digest='ensayo')
        self.assertEqual(resumen_cajas()['cajas']['menu']['efectivo'], 600)
        owner = get_user_model().objects.create_superuser('propietario-ensayo')
        self.client.force_login(owner)
        url = reverse('gestion:arqueo_diario')
        self.assertRedirects(self.client.post(url, {
            'mostrador': 'menu', 'menu-contado': '650', 'menu-fondo': '100',
            'menu-retiros': '30', 'menu-nota': 'Ensayo',
        }), url)
        conteo = ArqueoCajaDiario.objects.get()
        self.assertEqual(conteo.esperado, 670)
        self.assertEqual(conteo.diferencia, -20)
        borrar = reverse('gestion:limpiar_todas', query={'volver': 'caja'})
        operacion_cierre = self.client.get(borrar).context['operacion']
        self.client.post(borrar, {'operacion': str(operacion_cierre), 'confirmacion': 'archivar'})
        self.assertEqual(resumen_cajas()['total'], 0)
        self.assertEqual(resumen_cajas(incluir_archivadas=True)['total'], 600)
        OperacionCobroSalon.objects.create(operacion_id=operacion, mesa='24', tipo_pago='efectivo',
                                          firma='ensayo', respuesta={'status': 'ok'})
        Pedido.objects.create(tipo_entrega='mesa', estado='entregado', tipo_pago='efectivo', total=600)
        self.assertEqual(resumen_cajas(incluir_archivadas=True)['total'], 600)

    def test_cierre_central_en_desktop_conserva_venta_posterior(self):
        anterior = Pedido.objects.create(estado='entregado', tipo_pago='efectivo', total=800)
        limite = timezone.now()
        posterior = Pedido.objects.create(estado='entregado', tipo_pago='efectivo', total=900)
        _aplicar_cierres([{'mostrador': 'menu', 'hasta': limite.isoformat()}])
        anterior.refresh_from_db()
        posterior.refresh_from_db()
        self.assertTrue(anterior.archivado_ventas)
        self.assertFalse(posterior.archivado_ventas)

    def test_cuentas_aplican_movimiento_y_baja_de_forma_idempotente(self):
        cuenta_uid, movimiento_uid = str(uuid4()), str(uuid4())
        fecha = timezone.now().isoformat()
        datos = {'uid': cuenta_uid, 'nombre': 'Cliente de prueba', 'telefono': '', 'nota': '', 'activa': True, 'fecha': fecha}
        aplicar('cuenta.estado', datos)
        movimiento = {'uid': movimiento_uid, 'cuenta_uid': cuenta_uid, 'tipo_movimiento': 'consumo',
                      'descripcion': 'Debito de ensayo', 'monto_firmado': '-500', 'fecha': fecha, 'operacion_id': ''}
        aplicar('cuenta.movimiento', movimiento)
        aplicar('cuenta.movimiento', movimiento, copia=True)
        self.assertEqual(CuentaCorriente.objects.get(sync_uid=cuenta_uid).saldo_actual, -500)
        aplicar('cuenta.baja', {'uid': movimiento_uid, 'registro': 'movimiento'}, copia=True)
        aplicar('cuenta.movimiento', movimiento, copia=True)
        self.assertFalse(MovimientoCuentaCorriente.objects.exists())

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_rechazo_de_una_venta_no_detiene_la_siguiente(self):
        errores = []
        for pk in (1, 2):
            origen = f'pedido:{pk}'
            datos = {'origen': origen, 'tipo': 'venta.salon', 'total': '500'}
            errores.append(Desktop6eOutbox.objects.create(
                tipo='venta.salon', origen=origen, payload=datos, digest=sha(datos)))
        rechazo, acuse = MagicMock(status_code=409, content=b'{}'), MagicMock(status_code=201, content=b'{}')
        rechazo.json.return_value = {'error': 'Conflicto de ensayo'}
        acuse.json.return_value = {'status': 'ok', 'event_id': str(errores[1].event_id)}
        for respuesta in (rechazo, acuse):
            respuesta.__enter__.return_value = respuesta
        link = MagicMock(web_instance_id=uuid4())
        with (patch('desktop6e.sender.comprobar_receptor'), patch('desktop6e.sender._datos_vinculo',
              return_value=(link, 'https://ensayo.invalid', 'simulado')),
              patch('desktop6e.sender.requests.post', side_effect=[rechazo, acuse]) as enviar):
            resultado = enviar_pendientes(habilitacion_requerida=False)
        self.assertEqual(enviar.call_count, 2)
        self.assertEqual(resultado['enviados'], 1)
        errores[0].refresh_from_db()
        errores[1].refresh_from_db()
        self.assertEqual((errores[0].status, errores[1].status), ('revision', 'confirmado'))

    def test_caja_instalada_cobra_sin_necesitar_la_ruta_online(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        with override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True, STERAK_6F12F_R52_DESKTOP=False,
                               DESKTOP_INSTALL_NAME='Buffet de ensayo'):
            response = self.client.get(reverse('pedidos:estado_cobro_salon'), {'operacion_id': str(uuid4())})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['confirmado'])
