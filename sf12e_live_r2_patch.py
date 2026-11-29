#!/usr/bin/env python3
"""6F.12E R2: refresco visible Desktop sin escribir snapshot al hidratar la pantalla.

Parche estricto/idempotente. No modifica Django, bases SQLite, credenciales ni cobros.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import shutil
import sys

OLD_POLL = '''    // SF_6F12E_PILOTO_DESKTOP_POLL: los cambios Neon llegan por SQLite.
    if (root.getAttribute('data-sf12e-desktop') === '1') window.setInterval(function () {
        if (!respaldoPreparado || respaldoBloqueado || respaldoGuardando ||
            respaldoPendiente || enviando || modalEstaAbierto() || document.hidden) return;
        fetch(respaldoUrl,{credentials:'same-origin',cache:'no-store'})
        .then(function(r){ if (!r.ok) throw Error('Offline'); return r.json(); })
        .then(function(d){
            if (d.sync_conflict) { bloquearRespaldo(d.sync_error || 'Conflicto de mesas'); return; }
            if (d.status !== 'ok' || Number(d.version) === respaldoVersion) return;
            if (respaldoGuardando || respaldoPendiente || enviando || modalEstaAbierto()) return;
            cuentas = d.cuentas;
            respaldoVersion = Number(d.version);
            ultimaFirmaGuardada = JSON.stringify(cuentas);
            try { localStorage.setItem(storageKey, ultimaFirmaGuardada); }catch(e){}
            actualizarMesas();
            indicarRespaldo('Mesas actualizadas desde Neon · SQLite versión ' + respaldoVersion);
        }).catch(function() { /* Offline: nunca borrar datos locales. */ });
    }, 9000);
'''

NEW_POLL = '''    // SF_6F12E_R2_DESKTOP_LIVE_POLL: actualizar la vista sin publicar ni cobrar.
    // Neon -> proceso Desktop (15 s) -> SQLite -> vista (4,5 s). Sin WebSocket.
    if (root.getAttribute('data-sf12e-desktop') === '1') {
        var sf12eConsultaEnCurso = false;
        function sf12eRefrescarDesdeSQLite() {
            if (sf12eConsultaEnCurso || !respaldoPreparado || respaldoBloqueado ||
                respaldoGuardando || respaldoPendiente || respaldoReintentoTimer ||
                enviando || modoParcial || document.hidden ||
                (window.Swal && typeof Swal.isVisible === 'function' && Swal.isVisible())) return;
            sf12eConsultaEnCurso = true;
            fetch(respaldoUrl, {credentials:'same-origin', cache:'no-store'})
            .then(function (resp) {
                if (!resp.ok) throw new Error('SQLite no disponible');
                return resp.json();
            })
            .then(function (d) {
                if (d.sync_conflict) {
                    bloquearRespaldo(d.sync_error || 'Conflicto de mesas: no se sobreescribió SQLite');
                    return;
                }
                if (d.status !== 'ok' || !d.cuentas || typeof d.cuentas !== 'object' ||
                    Array.isArray(d.cuentas) || !Number.isSafeInteger(d.version) ||
                    d.version <= respaldoVersion) return;
                // Revalidar al llegar la respuesta: el operador podría haber editado
                // mientras la petición estaba en vuelo.
                if (respaldoBloqueado || respaldoGuardando || respaldoPendiente ||
                    respaldoReintentoTimer || enviando || modoParcial ||
                    (window.Swal && typeof Swal.isVisible === 'function' && Swal.isVisible())) return;

                // Renderizar NO es una operación: render() llama a guardar().
                // El flag impide POST provocados solamente por la hidratación de UI.
                sf12eAplicandoRefrescoRemoto = true;
                try {
                    cuentas = d.cuentas;
                    respaldoVersion = d.version;
                    if (modalEstaAbierto() && mesaActual) {
                        var remota = cuentas[String(mesaActual)];
                        if (remota) {
                            if (estadoMesa) estadoMesa.textContent = remota.mozo_nombre ?
                                'MESA ' + mesaActual + ' · ' + remota.mozo_nombre : 'MESA ' + mesaActual;
                            actualizarSelectorMozo(remota);
                        }
                        render(); // Refresca cantidades y totales sin cerrar la comanda.
                    } else {
                        actualizarMesas();
                    }
                    ultimaFirmaGuardada = JSON.stringify(cuentas);
                    try { localStorage.setItem(storageKey, ultimaFirmaGuardada); } catch (e) {}
                } finally {
                    sf12eAplicandoRefrescoRemoto = false;
                }
                indicarRespaldo('Mesas actualizadas automáticamente · SQLite versión ' + respaldoVersion);
            })
            .catch(function () { /* Offline: conservar la pantalla y las cuentas. */ })
            .finally(function () { sf12eConsultaEnCurso = false; });
        }
        window.setInterval(sf12eRefrescarDesdeSQLite, 4500);
        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) sf12eRefrescarDesdeSQLite();
        });
    }
'''

OLD_GUARD = '''    function guardar() {
        // El respaldo al servidor se agenda INDEPENDIENTEMENTE de localStorage.
        var firmaActual = JSON.stringify(cuentas);
        if (ultimaFirmaGuardada !== firmaActual) {
            ultimaFirmaGuardada = firmaActual;
            programarRespaldo();
        }
'''
NEW_GUARD = '''    function guardar() {
        // El respaldo al servidor se agenda INDEPENDIENTEMENTE de localStorage.
        var firmaActual = JSON.stringify(cuentas);
        if (sf12eAplicandoRefrescoRemoto) {
            // Refresco desde SQLite: vista solamente, no generar una nueva escritura.
            ultimaFirmaGuardada = firmaActual;
        } else if (ultimaFirmaGuardada !== firmaActual) {
            ultimaFirmaGuardada = firmaActual;
            programarRespaldo();
        }
'''
OLD_VARIABLE = '''    var respaldoTimer = null;
    var estadoGuardado = document.getElementById('sm-local-save-state');'''
NEW_VARIABLE = '''    var respaldoTimer = null;
    var sf12eAplicandoRefrescoRemoto = false;
    var estadoGuardado = document.getElementById('sm-local-save-state');'''
OLD_TEMPLATE = "{% static 'script/script.js' %}?v=sterak-6f12e-piloto"
NEW_TEMPLATE = "{% static 'script/script.js' %}?v=sterak-6f12e-live-r2"


def apply_replacement(data: str, old: str, new: str, label: str) -> tuple[str, bool]:
    if new in data:
        if old in data:
            raise RuntimeError(f'{label}: se encontraron las versiones antigua y nueva simultáneamente')
        return data, False
    if data.count(old) != 1:
        raise RuntimeError(f'{label}: el archivo no coincide con la versión esperada (coincidencias={data.count(old)}). NO se modificó')
    return data.replace(old, new, 1), True


def apply(base: Path) -> None:
    main_js = base / 'pedidos' / 'static' / 'script' / 'script.js'
    main_template = base / 'pedidos' / 'templates' / 'pedidos' / 'base.html'
    if not (base / 'manage.py').is_file():
        raise RuntimeError('Ejecutá el instalador en la carpeta raíz de SterakFood, junto a manage.py')
    if not main_js.is_file() or not main_template.is_file():
        raise RuntimeError('Falta script.js o base.html en la carpeta del proyecto')

    before_js = main_js.read_text(encoding='utf-8')
    before_tpl = main_template.read_text(encoding='utf-8')
    next_js = before_js
    changes = []
    for old, new, label in [
        (OLD_VARIABLE, NEW_VARIABLE, 'Flag de refresco'),
        (OLD_GUARD, NEW_GUARD, 'Protección de guardado'),
        (OLD_POLL, NEW_POLL, 'Refresco Desktop'),
    ]:
        next_js, changed = apply_replacement(next_js, old, new, label)
        if changed:
            changes.append(label)
    next_tpl, changed = apply_replacement(before_tpl, OLD_TEMPLATE, NEW_TEMPLATE, 'Versión de cache JS')
    if changed:
        changes.append('Versión de cache JS')

    if not changes:
        print('6F12E_R2_OK: parche ya aplicado. No se hicieron cambios. Volvé a ejecutar collectstatic.')
        return
    # No aceptar estados mixtos si alguien modificó manualmente los archivos.
    if len(changes) != 4:
        raise RuntimeError('Cambios parciales detectados. Para proteger el código, se canceló el parche.')

    backup_dir = base / '.sf_patch_backups' / ('6f12e_live_r2_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    (backup_dir / 'pedidos' / 'static' / 'script').mkdir(parents=True)
    (backup_dir / 'pedidos' / 'templates' / 'pedidos').mkdir(parents=True)
    shutil.copy2(main_js, backup_dir / 'pedidos' / 'static' / 'script' / 'script.js')
    shutil.copy2(main_template, backup_dir / 'pedidos' / 'templates' / 'pedidos' / 'base.html')

    # Ambas sustituciones se validaron antes de escribir nada.
    # Si falla la segunda escritura, restaurar ambas copias.
    try:
        main_js.write_text(next_js, encoding='utf-8')
        main_template.write_text(next_tpl, encoding='utf-8')
    except Exception:
        shutil.copy2(backup_dir / 'pedidos' / 'static' / 'script' / 'script.js', main_js)
        shutil.copy2(backup_dir / 'pedidos' / 'templates' / 'pedidos' / 'base.html', main_template)
        raise
    print('6F12E_R2_PARCHE_OK')
    print('Se actualizaron SOLO script.js y base.html')
    print('Copia anterior de los dos archivos en:', backup_dir)
    print('No se modificó SQLite, Render, Neon, contraseñas ni ventas.')


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.', help='Carpeta raíz con manage.py')
    args = parser.parse_args()
    try:
        apply(Path(args.root).resolve())
    except (OSError, RuntimeError, UnicodeError) as e:
        print('6F12E_R2_ERROR:', str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
