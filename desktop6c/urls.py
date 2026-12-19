from django.urls import path
from . import views, api
from .operativa import operativa

app_name = 'desktop6c'
urlpatterns = [
    path('', views.home, name='home'),
    path('panel-web/', views.panel_web, name='panel_web'),
    path('web/claves/', views.web_keys, name='web_keys'),
    path('vincular/', views.pair, name='pair'),
    path('sincronizar/', views.sync_now, name='sync_now'),
    path('api/v1/catalogo/', api.catalog, name='catalog'),
    path('api/v1/configuracion-operativa/', operativa, name='configuracion_operativa'),
    path('api/v1/archivo/<str:kind>/<int:remote_id>/', api.asset, name='image'),
    path('api/v1/archivo/<str:kind>/', api.asset, name='asset'),
]

# STERAKFOOD_DESKTOP_6D_ROUTES
from django.conf import settings
from django.urls import include
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns += [path('operaciones/', include('desktop6d.urls'))]

# STERAKFOOD_6E_ROUTES
from desktop6e import api as _sf6e_api, views as _sf6e_views
from desktop6e.cuentas_sync import descargar as descargar_cuentas
urlpatterns += [
    path('api/v1/operaciones/', _sf6e_api.operaciones, name='api6e_operaciones'),
    path('api/v1/cuentas-corrientes/', descargar_cuentas, name='cuentas_corrientes_sync'),
    path('sync-6e/', _sf6e_views.estado, name='sync6e_status'),
    path('estado-ventas/', _sf6e_views.estado_ventas, name='estado_ventas'),
    path('sync-6e/accion/', _sf6e_views.accion, name='sync6e_action'),
    path('web/operaciones-6e/', _sf6e_views.recibidos, name='sync6e_inbox'),
]

# SF_6F12E_PILOTO_ROUTES
from desktop6e.bidirectional_6f12e import api as _sf12e_api
urlpatterns.append(path('api/v1/mesas-sync-6f12e/', _sf12e_api, name='mesas_sync_6f12e'))

# SF_6F12B_ENLACE_SIMPLE
from . import pairing_6f12 as _sf12b_pair
urlpatterns += [
    path('web/equipos/', _sf12b_pair.equipos, name='equipos'),
    path('api/v1/vincular-codigo/', _sf12b_pair.canjear, name='canjear_codigo'),
    path('api/v1/manage/vinculos/', _sf12b_pair.emitir_desde_manage, name='emitir_desde_manage'),
    path('vincular-codigo/', _sf12b_pair.vincular, name='vincular_codigo'),
]



# SF_6F12F_R2_COBROS_ENDPOINT
from desktop6e.cobros_6f12f import api as _sf12f_cobros_api
urlpatterns.append(path('api/v1/cobros-6f12f/', _sf12f_cobros_api, name='cobros_6f12f'))


# SF_6F12F_R4_HISTORY: consulta autenticada desde Desktop vinculado.
from desktop6e.historial_ventas_6f12f import historial_desktop_api as _sf12f_historial_api
urlpatterns.append(path('api/v1/historial-ventas-6f12f/', _sf12f_historial_api, name='historial_ventas_6f12f'))


# SF_6F12F_R42_TICKET: ticket central GET, solo equipos vinculados.
from desktop6e.historial_ticket_r42 import historial_ticket_desktop_api as _sf12f_ticket_api
urlpatterns.append(path('api/v1/historial-ticket-6f12f/<int:pedido_id>/', _sf12f_ticket_api, name='historial_ticket_r42'))

# SF_6F12F_R52_ONLINE: consultar acuse de pago sin repetir POST.
from desktop6e.estado_cobro_servidor_r52 import estado_cobro_desktop_api_r52 as _r52_estado
urlpatterns.append(path('api/v1/cobros-6f12f/estado/<uuid:operacion_id>/',
                        _r52_estado, name='cobros_estado_r52'))

# R19.2: cierre central solo para cajas gestionadas y autorizadas.
from pedidos.cierre_sincronizado_r192 import cierre_desktop_api
urlpatterns.append(path('api/v1/cierre-ventas-r192/', cierre_desktop_api, name='cierre_ventas_r192'))

# STERAK_R25F4_CATALOGO
from catalogo_r25 import api as _catalogo_r25
urlpatterns += [path('api/v1/catalogo-r25/', _catalogo_r25.catalog, name='catalogo_r25'), path('api/v1/catalogo-r25/asset/<str:kind>/<int:pk>/', _catalogo_r25.asset, name='catalogo_r25_asset')]

# STERAK_R25G8_AGENDA
from entregas_r25.contact_api import contacts as _contacts_r25
urlpatterns.append(path("api/v1/contactos-r25/", _contacts_r25, name="contactos_r25"))


# R25L: validación de propietario mediante equipo vinculado y HTTPS.
from .owner_identity import verify_owner
urlpatterns.append(path('api/v1/propietario/verificar/', verify_owner, name='verify_owner'))
