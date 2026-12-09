"""Lectura de estados ya confirmados por los protocolos de sincronización."""
from datetime import timedelta
from django.conf import settings
from django.db.models import Max
from django.utils import timezone
from desktop6c.models import WebInstallation
from desktop6e.models import (
    Desktop6eInbox, Desktop6eOutbox, Desktop6f12ManagedDevice,
    Desktop6f12MesaMirror, Desktop6f12SyncCheckpoint, WebSharedSalon,
)
from .models import CuentaCorriente, RespaldoMesasLocal

AVISO = 'Revisá los datos antes de continuar. Los consumos y pagos pendientes de sincronización pueden faltar.'
AVISO_REMOTO = 'Copia de Desktop. Puede faltar actividad, incluidos ajustes o movimientos eliminados en esa computadora.'


def escritorio():
    return bool(getattr(settings, 'STERAK_DESKTOP_MODE', False))


def instalacion():
    return WebInstallation.objects.filter(pk=1).values_list('instance_id', flat=True).first()


def copias_mesas():
    if escritorio():
        respaldo = RespaldoMesasLocal.objects.filter(pk=1).first()
        return [('salon', 'Respaldo local', respaldo.datos, respaldo.modificado)] if respaldo else []
    datos = []
    central = WebSharedSalon.objects.filter(pk=1).first()
    if central:
        datos.append(('salon', 'Salón web compartido', central.datos, central.modificado))
    vinculacion = instalacion()
    if vinculacion:
        importados = Desktop6f12ManagedDevice.objects.filter(
            installation_id=vinculacion, activated=True).values('device_id')
        espejos = Desktop6f12MesaMirror.objects.filter(installation_id=vinculacion).exclude(device_id__in=importados)
        datos.extend((str(e.device_id), e.token_label or 'Desktop vinculado', e.snapshot, e.updated_at)
                     for e in espejos.order_by('-updated_at')[:12])
    return datos


def copias_cuentas():
    if escritorio():
        return Desktop6eInbox.objects.none()
    return Desktop6eInbox.objects.filter(installation_id=instalacion(), tipo='cuenta.estado')


def cuentas_por_terminal():
    encontrados = set()
    cuentas = []
    for evento in copias_cuentas().order_by('-received_at')[:2000]:
        payload = evento.payload
        key = (evento.device_id, payload.get('local_id'))
        if key in encontrados:
            continue
        encontrados.add(key)
        if payload.get('activa'):
            cuentas.append(evento)
    return cuentas


def contexto_contingencia(*, copias=None, incluir_listados=True):
    copias = copias_mesas() if copias is None else copias
    respaldo = max((c[3] for c in copias), default=None)
    ultima = None
    if escritorio():
        checkpoint = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
        ultima = checkpoint.last_success if checkpoint else None
        if checkpoint and checkpoint.conflict:
            estado = 'Conflicto detectado'
        elif checkpoint and checkpoint.last_error:
            estado = 'Sin enlace confirmado'
        elif Desktop6eOutbox.objects.filter(status='pendiente').exists():
            estado = 'Pendiente de sincronización'
        else:
            estado = 'Sincronización confirmada' if ultima else 'Sin sincronización comprobada'
    else:
        vinculacion = instalacion()
        if vinculacion:
            ultima = max(filter(None, (
                Desktop6eInbox.objects.filter(installation_id=vinculacion).aggregate(a=Max('received_at'))['a'],
                Desktop6f12MesaMirror.objects.filter(installation_id=vinculacion).aggregate(a=Max('updated_at'))['a'],
                Desktop6f12ManagedDevice.objects.filter(installation_id=vinculacion, activated=True).aggregate(a=Max('last_seen_at'))['a'],
            )), default=None)
        estado = 'Recepción reciente' if ultima and timezone.now() - ultima < timedelta(minutes=5) else 'Sin recepción reciente'
    contexto = {'respaldo': respaldo, 'ultima': ultima, 'estado': estado, 'aviso': AVISO}
    if incluir_listados:
        mesas = [
            {'numero': numero, 'mozo': mesa.get('mozo_nombre', ''), 'fuente': fuente,
             'origen': origen, 'fecha': fecha}
            for origen, fuente, snapshot, fecha in copias
            for numero, mesa in snapshot.items()
            if isinstance(mesa, dict) and mesa.get('items')
        ]
        mesas.sort(key=lambda m: (m['fuente'], int(m['numero']) if m['numero'].isdecimal() else 0))
        contexto.update(mesas=mesas, cuentas_terminal=cuentas_por_terminal(),
                        cuentas=CuentaCorriente.objects.filter(activa=True).only('pk', 'nombre').order_by('nombre')[:300])
    return contexto
