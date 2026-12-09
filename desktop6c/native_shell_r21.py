"""R21: native Windows shell. No JS bridge, no browser launch, no DB changes."""
import ctypes
import hashlib
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765
BASE = f'http://127.0.0.1:{PORT}'
URL = BASE + '/desktop/'
SERVICES = (
    ('servidor', ['-m', 'waitress', '--listen=127.0.0.1:8765', '--threads=4', 'SisPedidos.wsgi:application']),
    ('catalogo', ['manage.py', 'desktop_sync_loop']),
    ('impresoras', ['manage.py', 'desktop_print_loop']),
    ('outbox', ['manage.py', 'desktop_outbox_loop']),
    ('mesas', ['manage.py', 'desktop_mesas_sync_loop']),
)


def profile_dir(root=ROOT):
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    ident = hashlib.sha256(str(root.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
    return base / 'SterakFood' / 'Desktop' / ident


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ready():
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(URL, timeout=1) as response:
            return response.status == 200
    except HTTPError as exc:
        try:
            return exc.code in (301, 302, 303, 307, 308) and exc.headers.get('Location', '').startswith('/')
        finally:
            exc.close()
    except (URLError, OSError):
        return False


DESKTOP_TITLE = 'SterakFood Desktop'


def native_message(text, error=True, *, title=DESKTOP_TITLE):
    ctypes.windll.user32.MessageBoxW(None, text, title,
                                   (0x10 if error else 0x30) | 0x10000)


def commands(executable):
    foodtruck = (ROOT / 'DESKTOP_FOODTRUCK_OFFLINE').is_file()
    for name, args in SERVICES:
        if name != 'mesas' or not foodtruck:
            yield name, [str(executable), *args]
    yield 'pedidos de mostradores', [str(executable), 'manage.py', 'desktop_foodtruck_web_loop']


def stop_children(children):
    for _, proc in reversed(children):
        if proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
    for _, proc in reversed(children):
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=4)


def main(title=DESKTOP_TITLE, *, on_ready=None):
    if sys.platform != 'win32':
        raise RuntimeError('Este lanzador requiere Windows.')
    import win32api
    import win32event
    import win32job
    import webview
    from webview.menu import Menu, MenuAction
    from desktop6c.runner import port_open

    data = profile_dir()
    logs = data / 'Logs'
    logs.mkdir(parents=True, exist_ok=True)
    logpath = logs / ('desktop-' + time.strftime('%Y%m%d-%H%M%S') + '.log')
    logging.basicConfig(filename=str(logpath), encoding='utf-8', level=logging.INFO)
    children = []
    mutex = job = None
    stopping = threading.Event()
    watcher = None
    try:
        # The fixed local port also requires one instance across project folders.
        mutex = win32event.CreateMutex(None, False, r'Local\SterakFoodDesktop8765')
        if win32api.GetLastError() == 183 or port_open(PORT):
            native_message('Desktop ya está abierto o el puerto local está ocupado. Cerrá la instancia anterior.')
            return 1
        app_id = ROOT / 'DESKTOP_APP_ID'
        if app_id.is_file():
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id.read_text(encoding='ascii').strip())
        # Kill child processes on abnormal parent termination as well as normal exit.
        job = win32job.CreateJobObject(None, '')
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
        exe = Path(sys.executable).with_name('python.exe')
        if not exe.is_file():
            raise RuntimeError('No se encontró Python para iniciar Desktop.')
        env = os.environ.copy()
        env['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
        env['PYTHONUNBUFFERED'] = '1'
        # Existing profile and DB are untouched. No migrate or sync repair here.
        with logpath.open('ab', buffering=0) as output:
            for name, argv in commands(exe):
                proc = subprocess.Popen(argv, cwd=str(ROOT), env=env,
                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                children.append((name, proc))
                win32job.AssignProcessToJobObject(job, int(proc._handle))
                if name == 'servidor':
                    deadline = time.monotonic() + 40
                    while time.monotonic() < deadline:
                        if proc.poll() is not None:
                            raise RuntimeError('El servidor local no pudo iniciar.')
                        if ready():
                            break
                        time.sleep(.25)
                    else:
                        raise RuntimeError('El servidor local no respondió.')
            # User data folder unique to the existing installation. Preserve
            # localStorage across restarts; never expose Python functions to JS.
            webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
            # WebView2's native save dialog is used for operator-requested receipts.
            webview.settings['ALLOW_DOWNLOADS'] = True
            menu = []
            if (ROOT / 'DESKTOP_NAME').is_file():
                vistas = [
                    MenuAction('Volver a la caja local', lambda: window.load_url(URL)),
                    MenuAction('Abrir panel web', lambda: window.load_url(BASE + '/desktop/panel-web/')),
                ]
                if (ROOT / 'DESKTOP_FOODTRUCK_OFFLINE').is_file():
                    vistas.append(MenuAction('Abrir Foodtruck web', lambda:
                                             window.load_url(BASE + '/desktop/panel-web/?vista=foodtruck')))
                menu.append(Menu('Vista', vistas))
            window = webview.create_window(title, URL, width=1280, height=800, menu=menu,
                min_size=(900, 600), maximized=True, resizable=True, confirm_close=True,
                background_color='#15191e', text_select=True)
            if on_ready is not None:
                window.events.loaded += on_ready
            def monitor():
                while not stopping.wait(2):
                    failed = [name for name, proc in children if proc.poll() is not None]
                    if failed:
                        logging.error('Servicios detenidos: %s', ', '.join(failed))
                        native_message('Servicio detenido: ' + ', '.join(failed) +
                            '. Revisá el estado de la operación antes de seguir. Cerrá y reiniciá Desktop cuando sea seguro.\nDiagnóstico: ' + str(logpath), False)
                        return
            watcher = threading.Thread(target=monitor, daemon=True)
            watcher.start()
            icono = ROOT / 'DESKTOP_ICON.ico'
            opciones = {'icon': str(icono)} if icono.is_file() else {}
            webview.start(gui='edgechromium', debug=False, private_mode=False,
                          storage_path=str(data / 'WebView2'), **opciones)
        return 0
    except Exception:
        logging.exception('No se pudo iniciar Desktop')
        native_message('No se pudo iniciar Desktop. Comprobá WebView2 y las dependencias.\nDiagnóstico: ' + str(logpath))
        return 2
    finally:
        stopping.set()
        try:
            stop_children(children)
        finally:
            if job is not None:
                job.Close()
            if mutex is not None:
                mutex.Close()
