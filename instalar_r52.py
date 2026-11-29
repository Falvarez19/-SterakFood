"""R5.2: parche transaccional de código. No cambia base, flags ni ventas.

Validación de anclas ANTES de cualquier escritura, copia de seguridad, tests,
rollback ante fallas; ignora rutas de usuario y no utiliza git reset.
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MARK = 'SF_6F12F_R52_ONLINE'
EXISTENTES = (
    'pedidos/views.py',
    'pedidos/static/script/script.js',
    'pedidos/templates/pedidos/base.html',
    'pedidos/templates/pedidos/salon.html',
    'desktop6e/preflight_cobro_6f12f.py',
    'desktop6c/urls.py',
    'SisPedidos/settings_desktop.py',
)
NUEVOS = {
    'desktop6e/cobros_online_r52.py': 'cobros_online_r52.py',
    'desktop6e/estado_cobro_servidor_r52.py': 'estado_cobro_servidor_r52.py',
    'desktop6e/tests_cobros_online_r52.py': 'tests_cobros_online_r52.py',
}


def raiz_proyecto():
    for d in (HERE, *HERE.parents):
        if (d / 'manage.py').is_file() and (d / 'SisPedidos' / 'settings_desktop.py').is_file():
            return d
    raise RuntimeError('No encuentro SterakFood. Extraé esta carpeta junto a manage.py.')


def once(source, old, new, ruta):
    n = source.count(old)
    if n != 1:
        raise RuntimeError('%s: ancla cambió (encontrada %s vez/veces). No se modificó nada.' % (ruta, n))
    return source.replace(old, new, 1)


def cambiar(rel, source):
    if MARK in source:
        raise RuntimeError(rel + ' ya contiene R5.2; revisar antes de reinstalar.')
    if rel == 'pedidos/views.py':
        start = '''def cobrar_mesa_salon(request):
    # SF_6F12E_PILOTO_COBROS_BLOQUEADOS: solo pruebas de comandas.
    if (getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        return JsonResponse({'status': 'error', 'mensaje':
            'Piloto 6F.12E: cobros locales deshabilitados hasta conciliación 6F.12F.'}, status=409)
'''
        replaced = '''def cobrar_mesa_salon(request):
    # SF_6F12F_R52_ONLINE: cobro Desktop sólo tras validar sesión y método.
'''
        source = once(source, start, replaced, rel)
        prefix, suffix = source.split('def cobrar_mesa_salon(request):', 1)
        anchor = "    if request.method != 'POST':\n        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)\n"
        inject = anchor + '''    if (getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        from desktop6e.cobros_online_r52 import cobrar_desktop_r52
        return cobrar_desktop_r52(request)
'''
        suffix = once(suffix, anchor, inject, rel + ' (POST piloto)')
        source = prefix + 'def cobrar_mesa_salon(request):' + suffix
        # En Desktop consultar Neon para recuperar acuses de POST sin HTTP 200.
        prefix, suffix = source.split('def estado_cobro_salon(request):', 1)
        anchor2 = "    operacion = (OperacionCobroSalon.objects.filter(operacion_id=operacion_id)\n"
        inject2 = '''    if (getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        from desktop6e.cobros_online_r52 import estado_cobro_desktop_r52
        return estado_cobro_desktop_r52(operacion_id)
''' + anchor2
        suffix = once(suffix, anchor2, inject2, rel + ' (estado remoto)')
        source = prefix + 'def estado_cobro_salon(request):' + suffix
        anchor3 = "        'sf12e_desktop': bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)\n                               and getattr(settings, 'STERAK_6F12E_PILOTO', False)),"
        inject3 = anchor3 + "\n        'sf12f_r52_desktop_ready': bool(getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False)),"
        return once(source, anchor3, inject3, rel + ' (contexto plantilla)')

    if rel == 'desktop6e/preflight_cobro_6f12f.py':
        source = once(source, 'def revisar_mesa(numero):',
                      'def revisar_mesa(numero, *, exigir_cobros_habilitados=False):\n    # SF_6F12F_R52_ONLINE: el diagnóstico R3 sigue esperando False por defecto.', rel)
        source = once(source,
            "    if status.get('cobros_habilitados') is not False:\n        raise PreflightNoListo('El receptor R2 no está bloqueado; detener pruebas y revisar configuración.')",
            "    if status.get('cobros_habilitados') is not bool(exigir_cobros_habilitados):\n        raise PreflightNoListo('La activación del receptor de cobros no coincide con el modo requerido.')", rel)
        return once(source, "            'cobros_habilitados': False, 'ventas_creadas': 0}",
                    "            'cobros_habilitados': bool(exigir_cobros_habilitados), 'ventas_creadas': 0}", rel)

    if rel == 'desktop6c/urls.py':
        return source.rstrip() + '''

# SF_6F12F_R52_ONLINE: consultar acuse de pago sin repetir POST.
from desktop6e.estado_cobro_servidor_r52 import estado_cobro_desktop_api_r52 as _r52_estado
urlpatterns.append(path('api/v1/cobros-6f12f/estado/<uuid:operacion_id>/',
                        _r52_estado, name='cobros_estado_r52'))
'''

    if rel == 'SisPedidos/settings_desktop.py':
        return source.rstrip() + '''

# SF_6F12F_R52_ONLINE: OFF por defecto. No habilitar en este instalador.
# Activación requiere decisión explícita y receptor Neon listo.
try:
    STERAK_6F12F_R52_DESKTOP = (LOCAL_CONFIG.is_file() and
        json.loads(LOCAL_CONFIG.read_text(encoding='utf-8')).get('cobros_online_r52', False) is True)
except (ValueError, OSError):
    STERAK_6F12F_R52_DESKTOP = False
'''

    if rel == 'pedidos/templates/pedidos/salon.html':
        source = once(source, '''    {% if sf12e_desktop %}data-sf12e-desktop="1"{% endif %}''',
                      '''    {% if sf12e_desktop %}data-sf12e-desktop="1"{% endif %}
    {# SF_6F12F_R52_ONLINE: el navegador muestra si el puente está preparado #}
    data-r52-cobros-online="{{ sf12f_r52_desktop_ready|yesno:'1,0' }}"''', rel)
        return source

    if rel == 'pedidos/templates/pedidos/base.html':
        return once(source, "?v=sterak-6f12f-history-r42", "?v=sterak-6f12f-online-r52", rel)

    if rel == 'pedidos/static/script/script.js':
        source = once(source, '    function cobrarParcial() {\n', '''    // SF_6F12F_R52_ONLINE: parcial aún fuera de alcance en Desktop.
    function cobrarParcial() {
        if (root.getAttribute('data-sf12e-desktop') === '1') {
            return Swal.fire({icon:'info',title:'Pago parcial todavía no habilitado',
                text:'R5.2 admite únicamente el cobro completo online de una mesa conciliada.',
                background:'var(--card-bg)',color:'var(--text-color)'});
        }
''', rel)
        source = once(source, "        if (!modoFiscal) opciones.cuenta_corriente = '\\uD83D\\uDCD2 Cuenta corriente (fiado)';",
                      "        if (!modoFiscal && root.getAttribute('data-sf12e-desktop') !== '1') opciones.cuenta_corriente = '\\uD83D\\uDCD2 Cuenta corriente (fiado)';", rel)
        # Aplicar ancla dentro de cobrarMesa, no dentro de cobrarParcial.
        a,b=source.split('    function cobrarMesa(modoFiscal) {',1)
        anchor = '''        if (!cuenta || !cuenta.items.length)
            return;
'''
        insert = anchor + '''        if (root.getAttribute('data-sf12e-desktop') === '1'
                && root.getAttribute('data-r52-cobros-online') !== '1') {
            return Swal.fire({icon:'info',title:'Cobros online en preparación',
                text:'R5.2 está instalado para pruebas, pero todavía no se activó el cobro de Neon. No se modificó la mesa.',
                background:'var(--card-bg)',color:'var(--text-color)'});
        }
'''
        b=once(b,anchor,insert,rel+' (cobrarMesa)')
        anchor2='''            registrarCobroSalon(items, resultado.value, modoFiscal, resultado.cuentaCorrienteId).then(function (datosCobro) {
'''
        insert2=anchor2+'''                if (root.getAttribute('data-sf12e-desktop') === '1') {
                    Swal.fire({icon:'success',title:'Mesa cobrada en Neon',
                        text:'Venta confirmada en la caja central. No se agrega una segunda venta en SQLite.',
                        timer:1600,showConfirmButton:false,
                        background:'var(--card-bg)',color:'var(--text-color)'});
                    liberarMesaActual();
                    return;
                }
'''
        b=once(b,anchor2,insert2,rel+' (ack Neon)')
        return a+'    function cobrarMesa(modoFiscal) {'+b

    raise RuntimeError('Ruta no prevista: '+rel)


def python_env(root):
    for path in (root/'.venv'/'Scripts'/'python.exe', root/'venv'/'Scripts'/'python.exe'):
        if path.is_file():
            return str(path)
    return sys.executable


def main():
    root=raiz_proyecto()
    print('=== STERAKFOOD 6F12F R5.2 — PUENTE ONLINE INSTALADO BLOQUEADO ===',flush=True)
    print('Proyecto:',root,flush=True)
    if not (root/'desktop6e'/'preflight_cobro_6f12f.py').is_file():
        raise RuntimeError('Falta R3; abortando.')
    if not (root/'desktop6e'/'historial_ticket_r42.py').is_file():
        raise RuntimeError('Falta R4.2; abortando.')
    changes={}
    for rel in EXISTENTES:
        p=root/rel
        if not p.is_file(): raise RuntimeError('Falta '+rel+'. No se modificó nada.')
        changes[rel]=cambiar(rel,p.read_text(encoding='utf-8'))
    for rel, filename in NUEVOS.items():
        if (root/rel).exists():
            raise RuntimeError('Ya existe '+rel+'. No se modificó nada.')
        changes[rel]=(HERE/filename).read_text(encoding='utf-8')
    # Comprobar sintaxis de las tres piezas nuevas antes de escribir en el proyecto.
    for rel in NUEVOS:
        compile(changes[rel],rel,'exec')
    backup=root/'respaldos_6f12f'/('r52_online_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir(parents=True,exist_ok=False)
    for rel in EXISTENTES:
        target=backup/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/rel,target)
    touched=[]
    try:
        for rel, txt in changes.items():
            target=root/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            temp=target.with_name(target.name+'.r52tmp')
            temp.write_text(txt,encoding='utf-8',newline='\n')
            os.replace(temp,target)
            touched.append(rel)
        settings='--settings=SisPedidos.settings_desktop'
        env=dict(os.environ,DJANGO_SETTINGS_MODULE='SisPedidos.settings_desktop',PYTHONDONTWRITEBYTECODE='1')
        for args in (
            ('check',settings),
            ('test','desktop6e.tests_6f12f_r2','desktop6e.tests_6f12f_r3',
             'desktop6e.tests_historial_6f12f','desktop6e.tests_historial_ticket_r42',
             'desktop6e.tests_cobros_online_r52',settings,'--noinput'),
            ('collectstatic','--noinput',settings),
        ):
            print('>>> python manage.py '+' '.join(args),flush=True)
            subprocess.run([python_env(root),str(root/'manage.py'),*args],
                           cwd=str(root),env=env,check=True)
    except Exception:
        for rel in reversed(touched):
            p=root/rel
            if rel in NUEVOS:
                p.unlink(missing_ok=True)
            else:
                shutil.copy2(backup/rel,p)
        try:
            subprocess.run([python_env(root),str(root/'manage.py'), 'collectstatic','--noinput',
                            '--settings=SisPedidos.settings_desktop'],cwd=str(root),check=False)
        except Exception:
            pass
        print('[REVERTIDO] Código restaurado. NO se tocó ni la BD ni las ventas.',file=sys.stderr,flush=True)
        raise
    print('\n[OK] R5.2 preparado. RESPALDO:',backup,flush=True)
    print('[OK] Flags apagados: no se habilitaron cobros reales.',flush=True)
    print('[OK] Sin migraciones, sin POST a Render ni cambios en la base operativa.',flush=True)
    print('6F12F_R52_INSTALADO_BLOQUEADO',flush=True)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('ERROR R5.2:',type(exc).__name__,str(exc),file=sys.stderr,flush=True)
        sys.exit(1)
