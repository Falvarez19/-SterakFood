"""Copia de cuentas corrientes y sus movimientos entre terminales vinculadas."""
import json
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from pedidos.models import BajaCuentaSincronizada, CuentaCorriente, MovimientoCuentaCorriente

from .capture import encolar


TAMANO_PAGINA = 100


class ConflictoCuenta(ValueError):
    pass


def _uuid(valor):
    try:
        return UUID(valor)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError('Identidad de cuenta inválida.') from exc


def _texto(datos, campo, maximo):
    valor = datos.get(campo)
    if not isinstance(valor, str) or len(valor) > maximo or '\0' in valor:
        raise ValueError(f'{campo.capitalize()} de cuenta inválido.')
    return valor


def _fecha(valor):
    instante = parse_datetime(valor) if isinstance(valor, str) else None
    if instante is None or timezone.is_naive(instante):
        raise ValueError('Fecha de cuenta inválida.')
    return instante


def _monto(datos):
    try:
        monto = Decimal(datos['monto_firmado'])
    except (InvalidOperation, KeyError, ValueError, TypeError) as exc:
        raise ValueError('Monto de cuenta inválido.') from exc
    if not monto.is_finite() or abs(monto) > Decimal('9999999999.99') or monto.as_tuple().exponent < -2:
        raise ValueError('Monto de cuenta fuera de rango.')
    return monto


def registrar_baja(objeto, registro):
    if objeto.sync_uid:
        BajaCuentaSincronizada.objects.get_or_create(sync_uid=objeto.sync_uid, defaults={'registro': registro})
        if registro == 'cuenta':
            # Una baja de cuenta también cubre sus movimientos en esta base.
            movimientos = objeto.movimientos.exclude(sync_uid__isnull=True).values_list('sync_uid', flat=True)
            BajaCuentaSincronizada.objects.bulk_create([
                BajaCuentaSincronizada(sync_uid=uid, registro='movimiento') for uid in movimientos
            ], ignore_conflicts=True)
        encolar('cuenta.baja', f'baja:{objeto.sync_uid}', {'uid': str(objeto.sync_uid), 'registro': registro})


def _cuenta(objeto):
    return {
        'uid': str(objeto.sync_uid), 'nombre': objeto.nombre, 'telefono': objeto.telefono, 'nota': objeto.nota,
        'activa': objeto.activa, 'fecha': objeto.fecha_actualizacion.isoformat(),
    }


def _movimiento(objeto):
    return {
        'uid': str(objeto.sync_uid), 'cuenta_uid': str(objeto.cuenta.sync_uid), 'tipo_movimiento': objeto.tipo,
        'descripcion': objeto.descripcion, 'monto_firmado': str(objeto.monto), 'fecha': objeto.fecha.isoformat(),
        'operacion_id': objeto.operacion_id or '',
    }


def _baja(objeto):
    return {'uid': str(objeto.sync_uid), 'registro': objeto.registro}


def _aplicar_cuenta(uid, datos, copia):
    fecha = _fecha(datos.get('fecha'))
    nombre = _texto(datos, 'nombre', 120)
    telefono = _texto(datos, 'telefono', 30)
    nota = _texto(datos, 'nota', 20000)
    activa = datos.get('activa')
    if not nombre.strip() or type(activa) is not bool:
        raise ValueError('Estado de cuenta inválido.')
    cuenta = CuentaCorriente.objects.select_for_update().filter(sync_uid=uid).first()
    valores = {'nombre': nombre, 'telefono': telefono, 'nota': nota, 'activa': activa}
    if cuenta:
        if cuenta.fecha_actualizacion < fecha:
            CuentaCorriente.objects.filter(pk=cuenta.pk).update(fecha_actualizacion=fecha, **valores)
        return
    if not copia and CuentaCorriente.objects.filter(nombre__iexact=nombre, activa=True, telefono__in=('', telefono)).exists():
        raise ConflictoCuenta('Ya existe una cuenta con ese nombre. Verificá su identidad antes de vincular el saldo.')
    nueva = CuentaCorriente(sync_uid=uid, sync_importado=copia, **valores)
    CuentaCorriente.objects.bulk_create([nueva])
    CuentaCorriente.objects.filter(sync_uid=uid).update(fecha_creacion=fecha, fecha_actualizacion=fecha)


def _aplicar_movimiento(uid, datos, copia):
    monto = _monto(datos)
    operacion = _texto(datos, 'operacion_id', 64) or None
    descripcion = _texto(datos, 'descripcion', 180)
    tipo = datos.get('tipo_movimiento')
    fecha = _fecha(datos.get('fecha'))
    if tipo not in dict(MovimientoCuentaCorriente.TIPO_CHOICES):
        raise ValueError('Tipo de movimiento inválido.')
    cuenta_uid = _uuid(datos.get('cuenta_uid'))
    cuenta = CuentaCorriente.objects.select_for_update().filter(sync_uid=cuenta_uid).first()
    if not cuenta:
        if copia:
            return
        raise ConflictoCuenta('La cuenta de este movimiento todavía no está vinculada o fue eliminada.')
    anteriores = MovimientoCuentaCorriente.objects.filter(sync_uid=uid)
    previo = anteriores.first()
    if previo is None and operacion:
        previo = MovimientoCuentaCorriente.objects.filter(operacion_id=operacion).first()
    if previo:
        if (previo.cuenta_id, previo.monto, previo.tipo) != (cuenta.pk, monto, tipo):
            raise ConflictoCuenta('El identificador del movimiento pertenece a otro cobro.')
        if copia and previo.sync_uid != uid:
            MovimientoCuentaCorriente.objects.filter(pk=previo.pk).update(sync_uid=uid)
        return
    movimiento = MovimientoCuentaCorriente(
        sync_uid=uid, sync_importado=copia, cuenta=cuenta, tipo=tipo, monto=monto,
        descripcion=descripcion, operacion_id=operacion,
    )
    MovimientoCuentaCorriente.objects.bulk_create([movimiento])
    MovimientoCuentaCorriente.objects.filter(sync_uid=uid).update(fecha=fecha)


@transaction.atomic
def aplicar(tipo, datos, *, copia=False):
    uid = _uuid(datos.get('uid'))
    if tipo == 'cuenta.baja':
        registro = datos.get('registro')
        modelo = {'cuenta': CuentaCorriente, 'movimiento': MovimientoCuentaCorriente}.get(registro)
        if not modelo:
            raise ValueError('Baja de cuenta inválida.')
        anterior, _ = BajaCuentaSincronizada.objects.get_or_create(sync_uid=uid, defaults={'registro': registro})
        if anterior.registro != registro:
            raise ConflictoCuenta('La baja corresponde a otro tipo de registro.')
        modelo.objects.filter(sync_uid=uid).delete()
    elif not BajaCuentaSincronizada.objects.filter(sync_uid=uid).exists():
        if tipo == 'cuenta.estado':
            _aplicar_cuenta(uid, datos, copia)
        elif tipo == 'cuenta.movimiento':
            _aplicar_movimiento(uid, datos, copia)


SECCIONES = {
    'bajas': (BajaCuentaSincronizada, _baja, 'cuenta.baja'),
    'cuentas': (CuentaCorriente, _cuenta, 'cuenta.estado'),
    'movimientos': (MovimientoCuentaCorriente, _movimiento, 'cuenta.movimiento'),
}


@never_cache
@require_GET
def descargar(request):
    from desktop6c.api import _authenticate, _denied
    from desktop6e.cobros_6f12f import RechazoCobro, _identidad_registrada

    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or connection.vendor != 'postgresql':
        return JsonResponse({'error': 'Disponible en el servidor central.'}, status=404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        instalacion, _ = _identidad_registrada(request, token)
    except RechazoCobro as exc:
        return JsonResponse({'error': str(exc)}, status=exc.status)
    seccion = request.GET.get('seccion')
    try:
        modelo, serializar, _ = SECCIONES[seccion]
        despues = int(request.GET.get('despues', '0'))
        if not 0 <= despues < 2**63:
            raise ValueError
    except (KeyError, ValueError):
        return JsonResponse({'error': 'Página de cuentas inválida.'}, status=400)
    consulta = modelo.objects.filter(pk__gt=despues, sync_uid__isnull=False)
    if modelo is MovimientoCuentaCorriente:
        consulta = consulta.select_related('cuenta').exclude(cuenta__sync_uid__isnull=True)
    pagina = list(consulta.order_by('pk')[:TAMANO_PAGINA + 1])
    return JsonResponse({
        'instalacion': str(instalacion), 'seccion': seccion,
        'registros': [serializar(obj) for obj in pagina[:TAMANO_PAGINA]],
        'siguiente': pagina[TAMANO_PAGINA - 1].pk if len(pagina) > TAMANO_PAGINA else None,
    })


def actualizar_cuentas():
    from catalogo_r25.client import Remote
    from desktop6c.locking import sync_lock
    from desktop6c.models import DesktopLink

    link = DesktopLink.objects.first()
    if not link:
        return
    with sync_lock(settings.DATA_DIR / 'cuentas') as disponible:
        if not disponible:
            return
        remoto = Remote(link)
        url = remoto.base.removesuffix('catalogo-r25/') + 'cuentas-corrientes/'
        for seccion, (_, _, tipo) in SECCIONES.items():
            despues = 0
            while despues is not None:
                datos = json.loads(remoto.request('GET', url, 16 * 1024 * 1024,
                                                  params={'seccion': seccion, 'despues': despues}))
                registros, siguiente = datos.get('registros'), datos.get('siguiente')
                if (datos.get('instalacion') != str(link.web_instance_id) or datos.get('seccion') != seccion
                        or not isinstance(registros, list) or len(registros) > TAMANO_PAGINA
                        or (siguiente is not None and (type(siguiente) is not int or siguiente <= despues))):
                    raise ValueError('La página de cuentas no corresponde al vínculo de esta caja.')
                for fila in registros:
                    aplicar(tipo, fila, copia=True)
                despues = siguiente
