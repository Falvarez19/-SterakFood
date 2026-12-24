"""Servidor con datos de demostración reproducibles para capturas y pruebas."""
import json
import os
from pathlib import Path
from socketserver import ThreadingMixIn
import sys
from wsgiref.simple_server import WSGIServer, make_server


class ServidorEnsayo(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    request_queue_size = 64

profile = Path(sys.argv[1]).resolve()
profile.mkdir(parents=True, exist_ok=True)
desktop = len(sys.argv) > 2 and sys.argv[2] == "desktop"
os.environ.pop("DATABASE_URL", None)
os.environ.update(
    DJANGO_SETTINGS_MODULE="SisPedidos.settings_desktop" if desktop else "SisPedidos.settings",
    LOCALAPPDATA=str(profile),
    SECRET_KEY="sterak-ui-demo-local",
    RESTAURANT_WHATSAPP="+5491155550100",
    STERAK_PRODUCTION="0",
    DEBUG="True",
)
sys.path.insert(0, str(Path.cwd()))
if "STERAK_QA_PYTHON" in os.environ:
    sys.path.insert(1, os.environ["STERAK_QA_PYTHON"])

import django
from django.conf import settings

settings.DEBUG = True
settings.MEDIA_ROOT = profile / 'media'
comprimido = os.getenv('STERAK_QA_COMPRIMIR') == '1'
if comprimido:
    settings.STATIC_ROOT = profile / 'staticfiles'
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND':'whitenoise.storage.CompressedStaticFilesStorage',
    }}
settings.ALLOWED_HOSTS = ["127.0.0.1"]
settings.DATABASES["default"]["NAME"] = profile / "demo.sqlite3"
settings.DESKTOP_FOODTRUCK_OFFLINE = desktop
settings.STERAK_DESKTOP_MODE = desktop
django.setup()

from django.contrib.auth import SESSION_KEY, BACKEND_SESSION_KEY, HASH_SESSION_KEY, get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.urls import reverse
from marca.models import MarcaNegocio, WifiInvitados
from pedidos.models import Categoria, Configuracion, CuentaCorriente, MovimientoCuentaCorriente, Producto, PuntoVenta

call_command("migrate", verbosity=0, interactive=False)
crest = Path(os.getenv('STERAK_QA_ESCUDO', 'instalador/windows/buffet-club-san-martin.png'))
from django.core.files.base import ContentFile
from desktop6e.models import WebSharedSalon
from pedidos.models import Mozo, Pedido
Mozo.objects.get_or_create(nombre='Mozo de ensayo')
marca, _ = MarcaNegocio.objects.get_or_create(
    pk=1,
    defaults={"nombre": "Buffet Club San Martín", "nombre_corto": "Buffet San Martín",
        "tema_sistema": "azulado", "tema_publico": "azulado", "color_principal": "#167b48",
        "colores_personalizados": True, "logo_png": crest.read_bytes() if crest.is_file() else None},
)
Configuracion.objects.get_or_create(pk=1)
buffet, _ = PuntoVenta.objects.get_or_create(slug="menu", defaults={"nombre": "Buffet / Menú", "abierto": True})
truck, _ = PuntoVenta.objects.get_or_create(slug="foodtruck", defaults={"nombre": "Foodtruck", "abierto": True})
for group, rows in (
    ("01. Cafetería", [("Café con leche", "Café espresso y leche", "2400"), ("Tostado", "Jamón y queso", "5500")]),
    ("02. Cocina", [("Milanesa con papas", "Milanesa de ternera", "14800"), ("Hamburguesa", "Con queso y papas", "12500")]),
    ("03. Bebidas", [("Limonada", "Limón y menta", "3900"), ("Agua", "Sin gas", "2800")]),
):
    category, _ = Categoria.objects.get_or_create(nombre=group)
    for title, description, price in rows:
        product, _ = Producto.objects.get_or_create(nombre=title, defaults={
            "categoria": category, "descripcion": description, "precio": price, "disponible": True,
        })
        product.puntos_venta.add(buffet, truck)
        if product.nombre in ('Tostado', 'Milanesa con papas', 'Hamburguesa') and not product.imagen:
            muestra = {'Tostado':'r25b_sample1.jpg','Milanesa con papas':'r25b_sample2.jpg','Hamburguesa':'r25b_sample3.jpg'}
            foto = Path('pedidos/static/img') / muestra[product.nombre]
            if foto.exists():
                product.imagen.save(foto.name, ContentFile(foto.read_bytes()))

# Datos exclusivamente del perfil temporal de la prueba de densidad POS.
if os.getenv('STERAK_QA_POS_REDISENO') == '1':
    from pedidos.models import DistribucionSalon
    MarcaNegocio.objects.filter(pk=1).update(nombre='SterakFood', nombre_corto='SterakFood',
        logo_png=None, colores_personalizados=False, tema_sistema='clasico')
    category, _ = Categoria.objects.get_or_create(nombre='Salon')
    nombres = ['Freddy', 'Andrea', 'Comisión', 'Vasco', 'Cavassa', 'Pila', 'Boutique', 'Marcelo']
    ids = list(range(1, 109))
    posiciones = {'__config__': {'cantidad': len(ids), 'visibles': ids, 'modo': 'cuadros'}}
    for numero, nombre in enumerate(nombres, 101):
        posiciones[str(numero)] = {'etiqueta': nombre, 'numero_visible': numero, 'x': 5, 'y': 5, 'forma': 'redonda'}
    DistribucionSalon.objects.update_or_create(pk=1, defaults={'modo': 'cuadros', 'mesas': posiciones})
    for numero in range(1, 23):
        Producto.objects.get_or_create(codigo_rapido=str(800 + numero), defaults={
            'nombre': f'Producto de ensayo {numero:02d}', 'categoria': category, 'precio': 1000 + numero * 100, 'disponible': True,
        })

if not desktop:
    WifiInvitados.objects.get_or_create(pk=1, defaults={"habilitado": True, "ssid": "Red de ensayo", "clave": "ensayo1234"})
account, _ = CuentaCorriente.objects.get_or_create(nombre="Cliente de ensayo")
if not account.movimientos.exists():
    MovimientoCuentaCorriente.objects.create(cuenta=account, tipo="consumo", descripcion="Consumo de ensayo", monto="14500")
    MovimientoCuentaCorriente.objects.create(cuenta=account, tipo="pago", descripcion="Pago de ensayo", monto="-5000")
owner, _ = get_user_model().objects.get_or_create(username="dueño-ensayo", defaults={"is_superuser": True, "is_staff": True})
if not desktop:
    WebSharedSalon.objects.get_or_create(pk=1, defaults={'version':1,'datos':{
        '17':{'mozo_nombre':'Mozo de ensayo','items':[{'nombre':'Milanesa con papas','precio':14800,'cantidad':2}]},
    }})
Pedido.objects.get_or_create(nombre_cliente='Venta de ensayo', defaults={
    'estado':'entregado', 'total':'8400', 'tipo_pago':'efectivo','tipo_entrega':'mesa',
})
def crear_sesion_ensayo():
    session = SessionStore()
    session["dashboard_auth"] = True
    session[SESSION_KEY] = str(owner.pk)
    session[BACKEND_SESSION_KEY] = settings.AUTHENTICATION_BACKENDS[0]
    session[HASH_SESSION_KEY] = owner.get_session_auth_hash()
    session.save()
    return session.session_key


sesion = crear_sesion_ensayo()
sesiones_gestion = {perfil: crear_sesion_ensayo() for perfil in ("iphone", "android")}
routes = {
    "portada": ("pedidos:bienvenida", ""), "menu": ("pedidos:inicio", "?puesto=menu"),
    "foodtruck": ("pedidos:inicio", "?puesto=foodtruck"),
    "login": ("pedidos:login_dashboard", ""), "dashboard": ("pedidos:panel_control", ""),
    "herramientas": ("pedidos:panel_control", "?tab=config#sm-herramientas-central"),
    "salon": ("pedidos:salon", ""), "caja-foodtruck": ("pedidos:caja_foodtruck", ""),
    "mi-negocio": ("marca:configurar", ""), "impresoras": ("pedidos:impresoras_unificadas", ""),
    "fiscal": ("marca:arca_propietario", ""), "editores": ("pedidos:panel_menu_ventana", ""),
    "nuevo-producto": ("pedidos:agregar_producto", ""), "cuentas": ("pedidos:cuentas_ventana_salon", ""),
    'config-operativa': ('pedidos:configuracion_operativa', ''),
    'arca-historial': ('pedidos:fiscal_historial_5j', ''),
    'checkout': ('pedidos:panel_control', '?tab=pedidos'),
    'medios-pago': ('pedidos:r25_pagos_configurar', ''),
    'whatsapp': ('pedidos:whatsapp_configurar', ''),
    'contingencia': ('pedidos:contingencia', ''),
}
urls = {}
from django.urls import NoReverseMatch
for key, (name, query) in routes.items():
    try:
        urls[key] = reverse(name) + query
    except NoReverseMatch:
        continue
if comprimido:
    from whitenoise import WhiteNoise
    call_command('collectstatic', verbosity=0, interactive=False)
    app = WhiteNoise(get_wsgi_application(), root=str(settings.STATIC_ROOT), prefix='static/')
else:
    app = StaticFilesHandler(get_wsgi_application())
with make_server("127.0.0.1", 0, app, server_class=ServidorEnsayo) as server:
    (profile / "conexion.json").write_text(json.dumps({
        "base": f"http://127.0.0.1:{server.server_port}", "session": sesion, "routes": urls,
        "sesiones_gestion": sesiones_gestion,
        "account": account.pk,
    }), encoding="utf-8")
    server.serve_forever()
