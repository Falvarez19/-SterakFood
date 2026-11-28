"""Instalador offline sin dependencias. Modifica solo archivos allowlist y hace backup."""
from __future__ import annotations
import datetime
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent
BASE = pathlib.Path.cwd()
TAG = 'SF_6F12D_WEB_SHARED'


def swap(text, old, new, path, count=1):
    actual = text.count(old)
    if actual != count:
        raise RuntimeError(f'ANCLA NO ENCONTRADA ({actual} vs {count}): {path}; NO se modificó nada.')
    return text.replace(old, new, count)


def main():
    if not (BASE / 'manage.py').is_file():
        raise RuntimeError('Extraé el ZIP en la carpeta del proyecto, junto a manage.py.')
    targets = ['desktop6e/models.py', 'pedidos/views.py', 'pedidos/urls.py',
               'pedidos/templates/pedidos/salon.html', 'pedidos/static/script/script.js',
               'pedidos/static/script/mesas_remotas_6f12.js', 'SisPedidos/settings.py',
               'desktop6e/web_shared_salon_6f12d.py',
               'desktop6e/migrations/0003_web_shared_salon_6f12d.py']
    for path in targets[:-2]:
        if not (BASE / path).is_file():
            raise RuntimeError('Falta archivo del proyecto: ' + path)
    if TAG in (BASE / 'SisPedidos/settings.py').read_text(encoding='utf-8'):
        print('SF6F12D_YA_INSTALADO: no se repite el parche.'); return 0
    originals = {p: (BASE / p).read_text(encoding='utf-8') for p in targets[:-2]}
    modified = dict(originals)

    p = 'desktop6e/models.py'
    modified[p] += '''\n\n# SF_6F12D_WEB_SHARED — Solo Neon WEB; Desktop mantiene su SQLite local.\nclass WebSharedSalon(models.Model):\n    """Snapshot versionado del Salón WEB; siempre CAS antes de escribir."""\n    version = models.PositiveBigIntegerField(default=0)\n    datos = models.JSONField(default=dict)\n    modificado = models.DateTimeField(auto_now=True)\n\n    class Meta:\n        verbose_name = 'Mesas compartidas del Salón web'\n'''

    p = 'SisPedidos/settings.py'
    modified[p] += '''\n\n# SF_6F12D_WEB_SHARED — piloto APAGADO hasta comprobar deploy y respaldo.\nSTERAK_WEB_MESAS_COMPARTIDAS = (\n    os.environ.get('STERAK_WEB_MESAS_COMPARTIDAS', '0').strip() == '1'\n)\n'''

    p = 'pedidos/urls.py'
    modified[p] += '''\n\n# SF_6F12D_WEB_SHARED\nfrom desktop6e.web_shared_salon_6f12d import api as _sf12d_salon_api\nurlpatterns.append(path('salon/api/mesas-compartidas-6f12d/', _sf12d_salon_api, name='sf12d_mesas_compartidas'))\n'''

    p = 'pedidos/views.py'
    modified[p] = swap(modified[p], 'from .models import RespaldoMesasLocal  # SterakFood 6D.7 - respaldo de mesas local',
        'from .models import RespaldoMesasLocal  # SterakFood 6D.7 - respaldo de mesas local\n'
        'from desktop6e.web_shared_salon_6f12d import (activo as _sf12d_activo, preparar_cobro as _sf12d_preparar, '
        'confirmar_cobro as _sf12d_confirmar, ConflictoWeb as _Sf12dConflicto)', p)
    modified[p] = swap(modified[p], "        'sm_local_mode': bool(getattr(settings, 'SM_LOCAL_MODE', False)),\n    })", 
        "        'sm_local_mode': bool(getattr(settings, 'SM_LOCAL_MODE', False)),\n"
        "        'sf12d_web_shared': _sf12d_activo(),\n    })", p)
    # Guard version and deduct *inside* same transaction as charge, after idempotency check.
    fn_start = modified[p].index('def cobrar_mesa_salon(request):')
    fn_end = modified[p].index('\n# ===========================================================================', fn_start)
    fn = modified[p][fn_start:fn_end]
    fn = swap(fn, '            filas_pos = []',
        '''            # SF_6F12D_WEB_SHARED: una sola caja cobra cada version de la mesa.\n            estado_compartido = None\n            cobrado_compartido = None\n            if _sf12d_activo():\n                estado_compartido, cobrado_compartido = _sf12d_preparar(data, mesa, items)\n            filas_pos = []''', p)
    fn = swap(fn, '            respuesta = {',
        '''            # El descuento de la mesa y la venta se confirman atomicos.\n            version_cobro_compartido = None\n            if estado_compartido is not None:\n                version_cobro_compartido = _sf12d_confirmar(\n                    estado_compartido, mesa, cobrado_compartido)\n            respuesta = {''', p)
    fn = swap(fn, "            if es_cuenta_corriente:\n                respuesta.update({", 
        "            if version_cobro_compartido is not None:\n"
        "                respuesta['web_shared_version'] = version_cobro_compartido\n"
        "            if es_cuenta_corriente:\n                respuesta.update({", p)
    fn = swap(fn, '    except ValueError as exc:\n        return JsonResponse',
        '''    except _Sf12dConflicto as exc:\n        return JsonResponse({'status': 'error', 'mensaje': str(exc)}, status=409)\n    except ValueError as exc:\n        return JsonResponse''', p)
    modified[p] = modified[p][:fn_start] + fn + modified[p][fn_end:]

    p = 'pedidos/templates/pedidos/salon.html'
    modified[p] = swap(modified[p],
        '''    {% if sm_local_mode %}data-backup-url="{% url 'pedidos:respaldo_mesas_local_api' %}"{% endif %}''',
        '''    {% if sm_local_mode %}data-backup-url="{% url 'pedidos:respaldo_mesas_local_api' %}"{% elif sf12d_web_shared %}data-backup-url="{% url 'pedidos:sf12d_mesas_compartidas' %}" data-sf12-web-shared="1"{% endif %}''', p)
    modified[p] = swap(modified[p],
        '''            {% if sm_local_mode %}<span id="sm-local-save-state" class="sm-local-save">Cargando respaldo de mesas...</span>{% endif %}''',
        '''            {% if sm_local_mode or sf12d_web_shared %}<span id="sm-local-save-state" class="sm-local-save">Cargando mesas...</span>{% endif %}''', p)
    # 6F12C puede haber cambiado esta version a 6f12c.
    original_tag = None
    for ver in ('6f12c', '6f12a'):
        candidate = "'script/mesas_remotas_6f12.js' %}?v=" + ver
        if candidate in modified[p]:
            original_tag = candidate
            break
    if original_tag is None:
        raise RuntimeError('Version del script de mesas remotas desconocida; no se toca el HTML.')
    modified[p] = swap(modified[p], original_tag,
                       "'script/mesas_remotas_6f12.js' %}?v=6f12d", p)
    # The big script is loaded from base.html; version needs unique query there if cached.

    p = 'pedidos/static/script/mesas_remotas_6f12.js'
    modified[p] = swap(modified[p],
        "  if (!salon || salon.hasAttribute('data-backup-url')) return; // no corre en Desktop",
        "  if (!salon || (salon.hasAttribute('data-backup-url') && salon.getAttribute('data-sf12-web-shared') !== '1')) return; // solo web; Desktop nunca", p)

    p = 'pedidos/static/script/script.js'
    modified[p] = swap(modified[p],
        "    var respaldoUrl = root.getAttribute('data-backup-url') || '';",
        "    var respaldoUrl = root.getAttribute('data-backup-url') || '';\n"
        "    var sf12dWeb = root.getAttribute('data-sf12-web-shared') === '1';\n"
        "    var ultimaFirmaGuardada = null; // no enviar guardados si solo se re-renderizo", p)
    modified[p] = swap(modified[p],
        "        respaldoBloqueado = true;\n        root.style.pointerEvents = 'none';",
        "        respaldoBloqueado = true;\n"
        "        if (sf12dWeb) {\n"
        "            try { localStorage.setItem('sf12d_copia_pendiente', JSON.stringify({fecha:Date.now(),cuentas:cuentas})); } catch(e) {}\n"
        "        }\n"
        "        root.style.pointerEvents = 'none';", p)
    modified[p] = swap(modified[p],
        "        indicarRespaldo('Guardando mesas en esta PC...');",
        "        indicarRespaldo(sf12dWeb ? 'Guardando mesas en Neon...' : 'Guardando mesas en esta PC...');", p)
    modified[p] = swap(modified[p],
        "                indicarRespaldo('Mesas respaldadas en esta PC · versión ' + respaldoVersion);",
        "                indicarRespaldo((sf12dWeb ? 'Mesas guardadas en Neon' : 'Mesas respaldadas en esta PC') + ' · versión ' + respaldoVersion);", p)
    modified[p] = swap(modified[p],
        "        programarRespaldo();\n        try {\n            localStorage.setItem(storageKey, JSON.stringify(cuentas));",
        "        var firmaActual = JSON.stringify(cuentas);\n"
        "        if (ultimaFirmaGuardada !== firmaActual) {\n"
        "            ultimaFirmaGuardada = firmaActual;\n"
        "            programarRespaldo();\n"
        "        }\n"
        "        try {\n            localStorage.setItem(storageKey, firmaActual);", p)
    # Wait for successful snapshot save before charging; no side effect for legacy web.
    charge_from = modified[p].index('    function registrarCobroSalon(items, tipoPago, modoFiscal, cuentaCorrienteId)')
    charge_end = modified[p].index('    function mostrarError(error)', charge_from)
    charge = modified[p][charge_from:charge_end]
    charge = swap(charge, '        return fetch(url, {',
        '        return esperarRespaldoAntesDeCobrar().then(function () { return fetch(url, {', p)
    charge = swap(charge, '                items: items\n            })',
        '                items: items,\n                web_shared_version: sf12dWeb ? respaldoVersion : null\n            })', p)
    charge = swap(charge, '        }).then(function (response) {',
        '        }); }).then(function (response) {', p)
    charge = swap(charge, '        function confirmarCobroLocal(data) {',
        '''        function confirmarCobroLocal(data) {\n                if (sf12dWeb && Number.isSafeInteger(Number(data.web_shared_version))) {\n                    respaldoVersion = Number(data.web_shared_version);\n                }''', p)
    modified[p] = modified[p][:charge_from] + charge + modified[p][charge_end:]
    # En web: carga de Neon debe reemplazar el estado previo del navegador.
    old = '''            if (respaldoVersion > 0) {\n                cuentas = d.cuentas;\n                try { localStorage.setItem(storageKey,JSON.stringify(cuentas)); }catch(e){}\n            }\n            respaldoPreparado = true;'''
    new = '''            if (sf12dWeb) {\n                // En el primer arranque, nunca importar antiguas mesas web sin preguntar.\n                var habiaCuentas = Object.keys(cuentas).some(function (k) {\n                    var c = cuentas[k];\n                    return c && Array.isArray(c.items) && c.items.some(function(i){return Number(i.cantidad)>0;});\n                });\n                if (respaldoVersion === 0 && habiaCuentas) {\n                    try { localStorage.setItem('sf12d_respaldo_navegador_previo', JSON.stringify(cuentas)); } catch(e) {}\n                    if (window.confirm('Neon todavía no tiene mesas web. ¿Importar las mesas que estaban guardadas EN ESTE NAVEGADOR? Rechazá si ya las cobraste.')) {\n                        respaldoPendiente = true;\n                    } else { cuentas = d.cuentas; }\n                } else { cuentas = d.cuentas; }\n                ultimaFirmaGuardada = JSON.stringify(cuentas);\n                try { localStorage.setItem(storageKey, ultimaFirmaGuardada); }catch(e){}\n            } else if (respaldoVersion > 0) {\n                cuentas = d.cuentas;\n                try { localStorage.setItem(storageKey,JSON.stringify(cuentas)); }catch(e){}\n            }\n            respaldoPreparado = true;'''
    modified[p] = swap(modified[p], old, new, p)
    modified[p] = swap(modified[p],
        "            indicarRespaldo(respaldoVersion ? 'Mesas recuperadas de esta PC' : 'Caja local lista');",
        "            indicarRespaldo(sf12dWeb ? 'Mesas compartidas en Neon · versión ' + respaldoVersion : (respaldoVersion ? 'Mesas recuperadas de esta PC' : 'Caja local lista'));\n"
        "            if (sf12dWeb && respaldoPendiente) enviarRespaldo();", p)
    modified[p] = swap(modified[p],
        "            if (sf12dWeb && respaldoPendiente) enviarRespaldo();\n            sincronizarPedidosWebSalon(pedidosWebIniciales);",
        "            if (sf12dWeb && respaldoPendiente) enviarRespaldo();\n"
        "            if (sf12dWeb) ultimaFirmaPedidosWebSalon = null; // rehidratar pedidos QR en la copia Neon\n"
        "            sincronizarPedidosWebSalon(pedidosWebIniciales);", p)
    # Poll only when idle; never overwrite active, unsaved or editing modal.
    modified[p] = swap(modified[p],
        "    enfocarMesaRapida();\n})();\n\n// ==========================================================================\n// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO",
        '''    // SF_6F12D_WEB_SHARED: refrescar otras cajas, SIN pisar ediciones locales.\n    if (sf12dWeb) window.setInterval(function () {\n        if (!respaldoPreparado || respaldoBloqueado || respaldoGuardando ||\n            respaldoPendiente || enviando || modalEstaAbierto() || document.hidden) return;\n        fetch(respaldoUrl, {credentials:'same-origin',cache:'no-store'})\n        .then(function (res) { if (!res.ok) throw new Error('No disponible'); return res.json(); })\n        .then(function (d) {\n            if (d.status !== 'ok' || Number(d.version) === respaldoVersion) return;\n            // Un cambio remoto mientras el operador miraba una mesa: solo refresco si no hay edicion activa.\n            if (respaldoGuardando || respaldoPendiente || enviando || modalEstaAbierto()) return;\n            cuentas = d.cuentas;\n            respaldoVersion = Number(d.version);\n            ultimaFirmaGuardada = JSON.stringify(cuentas);\n            try { localStorage.setItem(storageKey, ultimaFirmaGuardada); }catch(e){}\n            actualizarMesas();\n            indicarRespaldo('Mesas actualizadas desde Neon · versión ' + respaldoVersion);\n        }).catch(function () { /* sin red: conservar estado, el CAS bloqueara el proximo cambio obsoleto */ });\n    }, 9000);\n    enfocarMesaRapida();\n})();\n\n// ==========================================================================\n// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO''', p)
    # El query de cache va FUERA del tag Django {% static %}; de lo contrario
    # el signo ? se transforma en parte del nombre del archivo.
    p = 'pedidos/templates/pedidos/base.html'
    if not (BASE / p).is_file():
        raise RuntimeError('Falta ' + p)
    originals[p] = (BASE / p).read_text(encoding='utf-8')
    modified[p] = originals[p]
    lineas = modified[p].splitlines(keepends=True)
    indices = [i for i, linea in enumerate(lineas)
               if "static 'script/script.js'" in linea]
    if len(indices) != 1:
        raise RuntimeError('No se encontro una unica carga de script.js en base.html')
    import re
    j = indices[0]
    if re.search(r'\?v=[^"\s]+', lineas[j]):
        lineas[j] = re.sub(r'\?v=[^"\s]+', '?v=6f12d', lineas[j], count=1)
    else:
        lineas[j] = lineas[j].replace("'script/script.js' %}",
                                     "'script/script.js' %}?v=6f12d")
    modified[p] = ''.join(lineas)

    # Fail closed before touching disk: make no changes if optional target exists.
    for p in targets[-2:]:
        if (BASE / p).exists():
            raise RuntimeError('Ya existe ' + p + ': no se pisa código manual.')
    # Validate only Python syntax, JS via node can run if available.
    for p, val in modified.items():
        if p.endswith('.py'):
            compile(val, p, 'exec')
    for p in targets[-2:]:
        compile((ROOT / 'src' / p).read_text(encoding='utf-8'), p, 'exec')
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup = BASE / '.sterak_backups' / ('6f12d_' + stamp)
    backup.mkdir(parents=True, exist_ok=False)
    for p in originals:
        dest = backup / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BASE / p, dest)
    for p, value in modified.items():
        (BASE / p).write_text(value, encoding='utf-8')
    for p in targets[-2:]:
        dst = BASE / p
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / 'src' / p, dst)
    print('SF6F12D_INSTALACION_OK')
    print('Respaldo original:', backup)
    print('Habilitación en Render APAGADA hasta que agregues STERAK_WEB_MESAS_COMPARTIDAS=1.')
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('INSTALACION CANCELADA:', exc)
        sys.exit(1)
