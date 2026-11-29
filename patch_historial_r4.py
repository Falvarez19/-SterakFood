"""Instala R4 sin tocar bases de datos; admite ejecución desde cualquier carpeta."""
from __future__ import annotations
import datetime
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = 'SF_6F12F_R4_HISTORY'
FILES = {
    'pedidos/urls.py',
    'desktop6c/urls.py',
    'pedidos/templates/pedidos/salon.html',
    'pedidos/templates/pedidos/base.html',
    'pedidos/static/script/script.js',
}
NEW = {
    'desktop6e/historial_ventas_6f12f.py': 'historial_ventas_6f12f.py',
    'desktop6e/tests_historial_6f12f.py': 'tests_historial_6f12f.py',
    'pedidos/static/css/historial_ventas_6f12f.css': 'historial_ventas_6f12f.css',
}


def proyecto():
    for path in (HERE, *HERE.parents):
        if (path / 'manage.py').is_file() and (path / 'pedidos' / 'urls.py').is_file():
            return path
    raise RuntimeError('No encuentro manage.py. Poné esta carpeta dentro de -SterakFood.')


def sustituir(txt, ant, nuevo, archivo):
    n = txt.count(ant)
    if n != 1:
        raise RuntimeError(f'{archivo}: esperado 1 marcador, encontré {n}. No se modificó nada.')
    return txt.replace(ant, nuevo, 1)


def modificar(path, src):
    if MARK in src:
        return src  # instalado previamente
    if path == 'pedidos/urls.py':
        return src + '''\n\n# SF_6F12F_R4_HISTORY: listado central, sin operaciones comerciales.\nfrom desktop6e.historial_ventas_6f12f import historial_salon as _sf12f_historial\nurlpatterns.append(path('salon/api/historial-ventas-6f12f/', _sf12f_historial, name='historial_ventas_6f12f'))\n'''
    if path == 'desktop6c/urls.py':
        return src + '''\n\n# SF_6F12F_R4_HISTORY: consulta autenticada desde Desktop vinculado.\nfrom desktop6e.historial_ventas_6f12f import historial_desktop_api as _sf12f_historial_api\nurlpatterns.append(path('api/v1/historial-ventas-6f12f/', _sf12f_historial_api, name='historial_ventas_6f12f'))\n'''
    if path == 'pedidos/templates/pedidos/salon.html':
        src = sustituir(src, "<link rel=\"stylesheet\" href=\"{% static 'css/mesas_remotas_6f12.css' %}?v=6f12a\">",
            "<link rel=\"stylesheet\" href=\"{% static 'css/mesas_remotas_6f12.css' %}?v=6f12a\">\n{# SF_6F12F_R4_HISTORY #}\n<link rel=\"stylesheet\" href=\"{% static 'css/historial_ventas_6f12f.css' %}?v=r4\">",path)
        return sustituir(src,
            "    data-sales-url=\"{% url 'pedidos:salon_resumen_ventas_api' %}\"",
            "    data-sales-url=\"{% url 'pedidos:salon_resumen_ventas_api' %}\"\n    data-shared-history-url=\"{% url 'pedidos:historial_ventas_6f12f' %}\"",path)
    if path == 'pedidos/templates/pedidos/base.html':
        # R3 cambia la clave ?v= del script (live-r2 -> fast-r3).
        # Aceptar cualquier version de cache de ESTE script, nunca otros tags.
        patron = (r'(?m)^(?P<indent>[ \t]*)<script src="\{% static '
                  r"'script/script\.js' %\}\?v=sterak-6f12e-(?:live-r2|fast-r3)\""
                  r'\s*></script>[ \t]*$')
        coincidencias = list(re.finditer(patron, src))
        if len(coincidencias) != 1:
            raise RuntimeError(
                f'{path}: no encontro 1 etiqueta de script R2/R3 (encontro {len(coincidencias)}). '
                'No se modifico nada.')
        m = coincidencias[0]
        nuevo = (m.group('indent') + '<!-- SF_6F12F_R4_HISTORY -->\n' + m.group('indent') +
                 '<script src="{% static \'script/script.js\' %}?v=sterak-6f12f-history-r4"></script>')
        return src[:m.start()] + nuevo + src[m.end():]
    if path == 'pedidos/static/script/script.js':
        anchor = "            '<div class=\"salon-ventas-acciones\">' +"
        insertion = '''            // SF_6F12F_R4_HISTORY: vista central solo lectura, independiente de caja local.\n            '<section class="sf12f-history">' +\n            '<h4>Historial compartido de cobros · Neon</h4>' +\n            '<p id="sf12f-history-status" class="sf12f-history-note">Consultando Neon...</p>' +\n            '<div id="sf12f-history-data" class="sf12f-history-scroll"></div>' +\n            '</section>' +\n'''
        src = sustituir(src,anchor,insertion+anchor,path)
        anchor2 = "                function cargar(){\n                    var url = root.getAttribute('data-sales-url');"
        extra = '''                function cargarHistorial(){\n                    var status = document.getElementById('sf12f-history-status');\n                    var pane = document.getElementById('sf12f-history-data');\n                    var url = root.getAttribute('data-shared-history-url');\n                    if (!status || !pane || !url) return;\n                    status.classList.remove('sf12f-history-error');\n                    status.textContent = 'Consultando cobros confirmados en Neon...';\n                    fetch(url, {credentials:'same-origin',cache:'no-store'})\n                    .then(function(resp){\n                        return resp.json().catch(function(){return {};}).then(function(data){\n                            if (!resp.ok || data.status !== 'ok')\n                                throw new Error(data.mensaje || 'No disponible');\n                            return data;\n                        });\n                    }).then(function(data){\n                        if (!Array.isArray(data.ventas)) throw new Error('Historial inválido');\n                        status.textContent = 'Cobrado hoy en Neon: ' + dinero(data.total_cobrado_hoy) +\n                            ' · A cuenta: ' + dinero(data.total_a_cuenta_hoy) +\n                            ' (no se suma dos veces a caja local)';\n                        if (!data.ventas.length) {\n                            pane.textContent = 'Todavía no hay cobros POS confirmados en Neon.';\n                            return;\n                        }\n                        var medios = {efectivo:'Efectivo',debito:'Débito',mercadopago:'Mercado Pago',cuenta_corriente:'A cuenta'};\n                        pane.innerHTML = '<table class="sf12f-history-table"><thead><tr>' +\n                            '<th>Fecha</th><th>Mesa</th><th>Medio</th><th>Total</th></tr></thead><tbody>' +\n                            data.ventas.map(function(it){\n                                return '<tr><td>' + escapar(it.fecha) + '</td><td>' +\n                                    escapar(it.mesa) + '</td><td>' +\n                                    escapar(medios[it.medio] || it.medio) + '</td><td>' +\n                                    dinero(it.total) + '</td></tr>';\n                            }).join('') + '</tbody></table>';\n                    }).catch(function(err){\n                        status.textContent = 'Neon no disponible: ' + err.message +\n                            '. No se modificó ninguna venta local.';\n                        status.classList.add('sf12f-history-error');\n                        pane.textContent = '';\n                    });\n                }\n                function cargar(){\n                    cargarHistorial();\n                    var url = root.getAttribute('data-sales-url');'''
        return sustituir(src,anchor2,extra,path)
    raise RuntimeError('Ruta no prevista '+path)


def main():
    root=proyecto()
    print('=== 6F12F R4 · HISTORIAL CENTRAL SOLO LECTURA ===')
    print('Proyecto:',root)
    changes={}
    for path in sorted(FILES):
        file=root / path
        if not file.is_file():
            raise RuntimeError('Falta archivo original: '+path)
        original=file.read_text(encoding='utf-8')
        change=modificar(path,original)
        if change!=original:
            changes[path]=change
    for path, name in NEW.items():
        source=HERE / name
        dest=root / path
        if not source.is_file():
            raise RuntimeError('Falta archivo del paquete: '+name)
        if dest.exists() and dest.read_bytes()!=source.read_bytes():
            raise RuntimeError('Archivo nuevo existe con otro contenido: '+path)
        if not dest.exists():
            changes[path]=source.read_text(encoding='utf-8')
    if not changes:
        print('R4 ya está instalado. Ejecutá las pruebas y collectstatic.')
        print('6F12F_R4_HISTORIAL_INSTALADO')
        return
    when=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup=root/'respaldos_6f12f'/('r4_historial_'+when)
    if backup.exists():
        raise RuntimeError('Carpeta de respaldo ya existe. Reintentá.')
    backup.mkdir(parents=True)
    for rel in changes:
        file=root/rel
        if file.exists():
            dest=backup/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(file,dest)
    made=[]
    try:
        for rel, txt in changes.items():
            dest=root/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            tmp=dest.with_name(dest.name+'.r4tmp')
            tmp.write_text(txt,encoding='utf-8',newline='\n')
            os.replace(tmp,dest)
            made.append(rel)
        env=dict(os.environ)
        env['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
        cmds=[['check','--settings=SisPedidos.settings_desktop'],
              ['test','desktop6e.tests_historial_6f12f','--settings=SisPedidos.settings_desktop','--noinput'],
              ['collectstatic','--noinput','--settings=SisPedidos.settings_desktop']]
        for args in cmds:
            print('>>> manage.py', ' '.join(args), flush=True)
            subprocess.run([sys.executable,str(root/'manage.py'),*args],
                           cwd=root,env=env,check=True)
    except Exception:
        for rel in made:
            src=backup/rel
            dest=root/rel
            if src.is_file():
                shutil.copy2(src,dest)
            elif dest.exists():
                dest.unlink()
        print('ERROR: R4 revertido en archivos fuente; sin cambios de BD.',file=sys.stderr)
        raise
    print('Respaldo código:',backup)
    print('R4 no registra cobros ni cambia mesas o ventas. Requiere publicar en Render.')
    print('6F12F_R4_HISTORIAL_INSTALADO')

if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print('ERROR R4:',exc,file=sys.stderr)
        sys.exit(1)
