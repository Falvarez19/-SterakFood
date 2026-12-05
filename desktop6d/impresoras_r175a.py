"""R17.5A: inventario y prueba física local, sin ruteo ni cola comercial."""
from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import ImpresoraAdicional
from .views import _ip_local
from . import printing


def validar(data):
    nombre = str(data.get('nombre','')).strip()
    if not nombre or len(nombre) > 80 or any(ord(c) < 32 for c in nombre):
        raise ValueError('Indicá un nombre de hasta 80 caracteres.')
    modo = data.get('modo')
    if modo not in ('windows','tcp'):
        raise ValueError('Conexión inválida.')
    ancho = int(data.get('ancho',80))
    if ancho not in (58,80):
        raise ValueError('Papel inválido.')
    cola, ip = '', None
    if modo == 'windows':
        cola = str(data.get('cola_windows','')).strip()
        if not cola or len(cola) > 120 or any(ord(c) < 32 for c in cola):
            raise ValueError('Indicá el nombre de la cola instalada en Windows.')
    else:
        ip = _ip_local(data.get('ip',''))
    return dict(nombre=nombre, modo=modo, cola_windows=cola, ip=ip, ancho=ancho)


def prueba_bytes(imp):
    import textwrap
    columnas = 32 if imp.ancho == 58 else 40
    return printing._raw([
        'STERAKFOOD', 'PRUEBA NO FISCAL',
        *textwrap.wrap(imp.nombre, width=columnas),
        'PAPEL: ' + str(imp.ancho) + ' mm',
        '-' * columnas,
        'SIN VENTA NI COMANDA',
    ])


@require_POST
def administrar_adicionales(request):
    if not (getattr(settings,'STERAK_DESKTOP_MODE',False)
            and request.session.get('dashboard_auth')
            and request.user.is_authenticated and request.user.is_active
            and request.user.is_superuser):
        return HttpResponseForbidden('Solo el propietario de Desktop local.')
    accion = request.POST.get('accion')
    ident = request.POST.get('id')
    if ident and (not ident.isascii() or not ident.isdecimal() or len(ident)>18):
        return HttpResponseForbidden('Identificador inválido.')
    imp = get_object_or_404(ImpresoraAdicional,pk=int(ident)) if ident else None
    try:
        if accion == 'guardar':
            datos = validar(request.POST)
            with transaction.atomic():
                otros = ImpresoraAdicional.objects.filter(nombre__iexact=datos['nombre'])
                if imp:
                    otros = otros.exclude(pk=imp.pk)
                if otros.exists():
                    raise ValueError('Ya existe una impresora con ese nombre.')
                if imp:
                    for campo, valor in datos.items():
                        setattr(imp,campo,valor)
                    imp.save(update_fields=[*datos,'actualizado'])
                else:
                    ImpresoraAdicional.objects.create(**datos)
            messages.success(request,'Impresora guardada. Las categorías conservan su destino.')
        elif accion == 'eliminar' and imp:
            if request.POST.get('confirmar') != 'si':
                raise ValueError('Confirmá que querés quitar la impresora.')
            from .models import AjustesDesktop6D, ImpresionLocal6D
            destino = 'extra:' + str(imp.pk)
            with transaction.atomic():
                ajuste = AjustesDesktop6D.objects.filter(pk=1).first()
                if ajuste and destino in (ajuste.rutas_categorias or {}).values():
                    raise ValueError('Quitá primero la asignación de categorías de esta impresora.')
                if ImpresionLocal6D.objects.filter(destino=destino).exclude(estado='enviado').exists():
                    raise ValueError('Esta impresora tiene trabajos pendientes o inciertos.')
                imp.delete()
            messages.success(request,'Registro quitado. Windows no fue modificado.')
        elif accion == 'probar' and imp:
            if request.POST.get('confirmar') != 'si':
                raise ValueError('Confirmá el envío de la prueba.')
            ahora = timezone.now().timestamp()
            if ahora - float(request.session.get('sf69_test_ts',0)) < 12:
                raise ValueError('Esperá unos segundos antes de otra prueba.')
            request.session['sf69_test_ts'] = ahora
            try:
                datos = prueba_bytes(imp)
                if imp.modo == 'windows':
                    printing._send_windows(imp.cola_windows,datos)
                elif imp.modo == 'tcp':
                    printing._send_network(_ip_local(imp.ip),datos)
                else:
                    raise ValueError('Conexión inválida.')
            except Exception:
                messages.error(request,'Resultado no confirmado. Revisá el papel antes de repetir.')
            else:
                messages.success(request,'Prueba enviada. Verificá físicamente que salió.')
        else:
            raise ValueError('Acción inválida.')
    except (ValueError,TypeError,OverflowError,IntegrityError) as exc:
        messages.error(request,'No se guardó: ' + ('Nombre duplicado.' if isinstance(exc,IntegrityError) else str(exc)))
    return redirect('pedidos:impresoras_unificadas')
