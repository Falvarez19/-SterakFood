"""Aplica 6F.12E con respaldo y comprobaciones estrictas; sin tocar bases."""
from pathlib import Path
from datetime import datetime
import shutil, sys, ast, tempfile, os

ROOT = Path(__file__).resolve().parent
# El instalador puede extraerse junto a manage.py, nunca por encima del proyecto.
if not (ROOT / 'manage.py').exists():
    print('ERROR: extraé el ZIP EN LA CARPETA del proyecto junto a manage.py')
    sys.exit(2)

FILES = ROOT / 'files'

def replace_once(path, original, nuevo):
    count = path.count(original)
    if count != 1:
        raise RuntimeError(f'Ancla no encontrada o repetida ({count}): {original[:90]!r}')
    return path.replace(original, nuevo)


def parchear(nombre, original, nuevo, signature):
    path = ROOT / nombre
    src = path.read_text(encoding='utf-8-sig')
    if signature in src:
        return src
    return replace_once(src, original, nuevo)


def main():
    paths = {}
    def do(nombre, original, nuevo, sig):
        src = paths.get(nombre)
        if src is None:
            src = (ROOT / nombre).read_text(encoding='utf-8-sig')
        if sig in src:
            paths[nombre] = src
        else:
            paths[nombre] = replace_once(src, original, nuevo)

    # Modelos presentes en Neon y SQLite; nueva migración explícita.
    modelappend = '''

# SF_6F12E_PILOTO_MODELS
class Desktop6f12SyncCheckpoint(models.Model):
    """Copia de referencia para merge 3 vías, local en SQLite."""
    inicializado = models.BooleanField(default=False)
    remote_version = models.PositiveBigIntegerField(default=0)
    base_snapshot = models.JSONField(default=dict)
    local_version = models.PositiveBigIntegerField(default=0)
    conflict = models.BooleanField(default=False)
    last_error = models.CharField(max_length=250, blank=True, default='')
    last_success = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Punto de sincronización 6F.12E'


class Desktop6f12ManagedDevice(models.Model):
    """Terminal ya importada al estado compartido Neon."""
    device_id = models.UUIDField(primary_key=True)
    installation_id = models.UUIDField()
    token_label = models.CharField(max_length=80)
    activated = models.BooleanField(default=False)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Terminal bajo piloto 6F.12E'
'''
    m='desktop6e/models.py'
    body=(ROOT/m).read_text(encoding='utf-8')
    paths[m]=body if '# SF_6F12E_PILOTO_MODELS' in body else body + modelappend

    # Feature flag web: OFF a menos que se habilite expresamente.
    m='SisPedidos/settings.py';body=(ROOT/m).read_text(encoding='utf-8')
    paths[m]=body if '# SF_6F12E_PILOTO_WEB_FLAG' in body else body+'''

# SF_6F12E_PILOTO_WEB_FLAG
STERAK_6F12E_PILOTO = os.environ.get('STERAK_6F12E_PILOTO', '0').strip() == '1'
'''

    # Desktop: preferencia LOCAL y explícita, no depende de variables de Render.
    m='SisPedidos/settings_desktop.py';body=(ROOT/m).read_text(encoding='utf-8')
    paths[m]=body if '# SF_6F12E_PILOTO_DESKTOP_FLAG' in body else body+'''

# SF_6F12E_PILOTO_DESKTOP_FLAG
try:
    STERAK_6F12E_PILOTO = (LOCAL_CONFIG.is_file() and
        bool(json.loads(LOCAL_CONFIG.read_text(encoding='utf-8')).get('mesas_bidireccionales_piloto', False)))
except (ValueError, OSError):
    STERAK_6F12E_PILOTO = False
'''

    # API autenticada por token vinculado a un restaurante y UID de equipo.
    do('desktop6c/urls.py',
       "# SF_6F12B_ENLACE_SIMPLE",
       """# SF_6F12E_PILOTO_ROUTES
from desktop6e.bidirectional_6f12e import api as _sf12e_api
urlpatterns.append(path('api/v1/mesas-sync-6f12e/', _sf12e_api, name='mesas_sync_6f12e'))

# SF_6F12B_ENLACE_SIMPLE""", '# SF_6F12E_PILOTO_ROUTES')

    # La replica antigua sigue visible para cajas NO adheridas al piloto.
    do('desktop6e/mesas_6f12.py',
       "    for row in rows:\n        antiguedad = int(max(0, (now - row.updated_at).total_seconds()))",
       """    # SF_6F12E_PILOTO_SKIP_LEGACY: una mesa ya compartida NO aparece duplicada.
    activos = set()
    if getattr(settings, 'STERAK_6F12E_PILOTO', False):
        from desktop6e.models import Desktop6f12ManagedDevice
        activos = set(Desktop6f12ManagedDevice.objects.filter(
            activated=True).values_list('device_id', flat=True))
    for row in rows:
        if row.device_id in activos:
            continue
        antiguedad = int(max(0, (now - row.updated_at).total_seconds()))""",
       '# SF_6F12E_PILOTO_SKIP_LEGACY')

    # Evitar bloquear en 6D el snapshot que ya absorbió 6E.
    do('desktop6e/web_shared_salon_6f12d.py',
       "    for espejo in Desktop6f12MesaMirror.objects.filter(\n            installation_id=instalacion.instance_id).only('snapshot'):\n        if not isinstance(espejo.snapshot, dict):",
       """    # SF_6F12E_PILOTO_SKIP_MIRRORS
    activos = set()
    if getattr(settings, 'STERAK_6F12E_PILOTO', False):
        from .models import Desktop6f12ManagedDevice
        activos = set(Desktop6f12ManagedDevice.objects.filter(
            activated=True).values_list('device_id', flat=True))
    for espejo in Desktop6f12MesaMirror.objects.filter(
            installation_id=instalacion.instance_id).only('snapshot'):
        if espejo.device_id in activos:
            continue
        if not isinstance(espejo.snapshot, dict):""", '# SF_6F12E_PILOTO_SKIP_MIRRORS')
    # Web puede editar, pero NO cobrar mesas importadas hasta conciliación de cobros.
    do('desktop6e/web_shared_salon_6f12d.py',
       "    cuenta = estado.get(mesa)\n    if not isinstance(cuenta, dict):",
       """    cuenta = estado.get(mesa)
    # SF_6F12E_PILOTO_BLOCK_WEB_CHARGE: no hay confirmación fiscal multi-caja todavía.
    if (getattr(settings, 'STERAK_6F12E_PILOTO', False)
            and isinstance(cuenta, dict) and cuenta.get('_sf12e_device')):
        raise ConflictoWeb('Mesa de Desktop en piloto: edición permitida, cobro cruzado deshabilitado por seguridad.')
    if not isinstance(cuenta, dict):""", '# SF_6F12E_PILOTO_BLOCK_WEB_CHARGE')

    # Loop existente: conserva monitor viejo hasta que se opta por participar.
    do('desktop6e/management/commands/desktop_mesas_sync_loop.py',
       "from desktop6e.mesas_sender_6f12 import enviar_estado",
       """from desktop6e.mesas_sender_6f12 import enviar_estado
from desktop6e.bidirectional_client_6f12e import sincronizar_una_vez  # SF_6F12E_PILOTO_LOOP""", '# SF_6F12E_PILOTO_LOOP')
    do('desktop6e/management/commands/desktop_mesas_sync_loop.py',
       "                estado = enviar_estado()",
       """                estado = (sincronizar_una_vez() if getattr(settings, 'STERAK_6F12E_PILOTO', False)
                          else enviar_estado())""", 'sincronizar_una_vez() if getattr(settings')
    do('desktop6e/management/commands/desktop_mesas_sync_loop.py',
       "            except (ValueError, requests.RequestException) as exc:",
       """            except (ValueError, requests.RequestException, RuntimeError) as exc:
""".rstrip('\n'), 'except (ValueError, requests.RequestException, RuntimeError) as exc:')
    # do trick above if signature already in source: first two modifications applied first,
    # third is optional safe. The handler logs without tokens.

    # Desktop bloqueo cobros piloto: NO se admiten cobros cruzados / ventas duplicadas.
    do('pedidos/views.py',
       "def cobrar_mesa_salon(request):\n    if not request.session.get('dashboard_auth'):",
       """def cobrar_mesa_salon(request):
    # SF_6F12E_PILOTO_COBROS_BLOQUEADOS: solo pruebas de comandas.
    if (getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)):
        return JsonResponse({'status': 'error', 'mensaje':
            'Piloto 6F.12E: cobros locales deshabilitados hasta conciliación 6F.12F.'}, status=409)
    if not request.session.get('dashboard_auth'):""", '# SF_6F12E_PILOTO_COBROS_BLOQUEADOS')

    # Desktop GET: exponer solo estado del conflicto para el propio navegador.
    do('pedidos/views.py',
       "                return JsonResponse({'status': 'ok', 'version': registro.version if registro else 0,\n                                     'cuentas': registro.datos if registro else {}})",
       """                # SF_6F12E_PILOTO_LOCAL_STATUS
                problema = None
                if getattr(settings, 'STERAK_6F12E_PILOTO', False):
                    from desktop6e.models import Desktop6f12SyncCheckpoint
                    problema = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
                return JsonResponse({'status': 'ok', 'version': registro.version if registro else 0,
                                     'cuentas': registro.datos if registro else {},
                                     'sync_conflict': bool(problema and problema.conflict),
                                     'sync_error': problema.last_error if problema and problema.conflict else ''})""", '# SF_6F12E_PILOTO_LOCAL_STATUS')

    # Web pantalla: aviso piloto cuando el Desktop opta.
    do('pedidos/views.py',
       "        'sf12d_web_shared': _sf12d_activo(),\n    })",
       """        'sf12d_web_shared': _sf12d_activo(),
        'sf12e_desktop': bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)
                               and getattr(settings, 'STERAK_6F12E_PILOTO', False)),
    })""", "'sf12e_desktop': bool(")
    do('pedidos/templates/pedidos/salon.html',
       '    data-web-pedidos-url="{% url \'pedidos:salon_pedidos_web_api\' %}"',
       '''    data-web-pedidos-url="{% url 'pedidos:salon_pedidos_web_api' %}"
    {% if sf12e_desktop %}data-sf12e-desktop="1"{% endif %}''',
       'data-sf12e-desktop="1"')
    do('pedidos/templates/pedidos/salon.html',
       "            <p>Elegí una mesa y administrá la cuenta como en un POS clásico.</p>",
       """            <p>Elegí una mesa y administrá la cuenta como en un POS clásico.</p>
            {% if sf12e_desktop %}<p style="color:#ff9b43;font-weight:700">PILOTO 6F.12E · Comandas sincronizadas; cobros deshabilitados</p>{% endif %}""", 'PILOTO 6F.12E · Comandas sincronizadas')

    # Desktop: refresco desde SQLite mientras operador NO edita la comanda.
    do('pedidos/static/script/script.js',
       "        .then(function(d){\n            if (d.status !== 'ok' || !d.cuentas || typeof d.cuentas !== 'object')\n                throw new Error('La copia de mesas no es válida');\n            respaldoVersion = Number(d.version || 0);",
       """        .then(function(d){
            if (d.status !== 'ok' || !d.cuentas || typeof d.cuentas !== 'object')
                throw new Error('La copia de mesas no es válida');
            // SF_6F12E_PILOTO_INITIAL_CONFLICT
            if (root.getAttribute('data-sf12e-desktop') === '1' && d.sync_conflict) {
                bloquearRespaldo(d.sync_error || 'Conflicto de mesas, revisar'); return;
            }
            respaldoVersion = Number(d.version || 0);""", 'SF_6F12E_PILOTO_INITIAL_CONFLICT')
    do('pedidos/static/script/script.js',
       "    enfocarMesaRapida();\n})();\n\n// ==========================================================================\n// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO",
       """    // SF_6F12E_PILOTO_DESKTOP_POLL: los cambios Neon llegan por SQLite.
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
    enfocarMesaRapida();
})();

// ==========================================================================
// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO""", 'SF_6F12E_PILOTO_DESKTOP_POLL')
    # Modificación limitada: scripts posteriores siguen intactos.
    do('pedidos/templates/pedidos/base.html',
       "'script/script.js' %}?v=6f12d",
       "'script/script.js' %}?v=sterak-6f12e-piloto",
       'sterak-6f12e-piloto')

    # Añadir archivos nuevos y validar sin tocar originales si falla un ancla.
    for sub in ['desktop6e/bidirectional_6f12e.py',
                'desktop6e/bidirectional_client_6f12e.py',
                'desktop6e/migrations/0004_sync_pilot_6f12e.py']:
        data = (FILES / sub).read_text(encoding='utf-8')
        target = ROOT / sub
        if target.exists() and target.read_text(encoding='utf-8') != data:
            raise RuntimeError('Archivo nuevo ya existente con contenido diferente: ' + sub)
        paths[sub] = data

    # Sintaxis antes de escribir; abortar si algo es inválido.
    for name, content in paths.items():
        if name.endswith('.py'):
            ast.parse(content, filename=name)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_dir = Path.home() / 'Documents' / 'SterakFood' / 'Respaldos_6F12E' / stamp
    # Solo crear respaldo si habrá cambios; estado previo conservado fuera del repo.
    affected = [(name, data) for name, data in paths.items()
                if not (ROOT/name).exists() or (ROOT/name).read_text(encoding='utf-8-sig') != data]
    if not affected:
        print('SF6F12E_INSTALADO_OK: archivos ya instalados. No se modificó nada.')
        return
    backup_dir.mkdir(parents=True, exist_ok=False)
    for name, data in affected:
        dst = ROOT / name
        if dst.exists():
            target = backup_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst,target)
    for name, data in affected:
        dst = ROOT/name
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + '.6f12e_temp')
        tmp.write_text(data, encoding='utf-8', newline='\n')
        os.replace(tmp,dst)
    print('SF6F12E_INSTALADO_OK. Archivos modificados:',len(affected))
    print('Respaldos originales en:', backup_dir)
    print('NO se ejecutaron migraciones ni se alteraron bases de datos.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('INSTALACION DETENIDA SIN DESPLIEGUE:',type(exc).__name__,str(exc)[:300]);sys.exit(1)
