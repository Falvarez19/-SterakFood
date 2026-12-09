from django.urls import path

from marca.pwa import worker
from marca.views import acceso

from . import views

app_name = 'gestion'
urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('acceso/', acceso, {'gestion': True}, name='acceso'),
    path('manifest.webmanifest', views.manifiesto, name='manifest'),
    path('sw.js', worker, name='worker'),
    path('mesas/', views.mesas, name='mesas'),
    path('caja/', views.caja, name='caja'),
    path('historial/', views.historial, name='historial'),
    path('historial/<slug:mostrador>/limpiar/', views.limpiar_historial, name='limpiar_historial'),
    path('historial/limpiar-todas/', views.limpiar_historial, {'mostrador': ''}, name='limpiar_todas'),
    path('caja/control-efectivo/', views.arqueo_diario, name='arqueo_diario'),
    path('cuentas/', views.cuentas, name='cuentas'),
    path('cuentas/<int:cuenta_id>/', views.cuenta, name='cuenta'),
    path('pedidos/', views.pedidos, name='pedidos'),
    path('mas/', views.mas, name='mas'),
    path('contingencia/', views.contingencia, name='contingencia'),
    path('dispositivos/', views.dispositivos, name='dispositivos'),
    path('dispositivos/<int:pk>/revocar/', views.revocar, name='revocar'),
    path('notificaciones/', views.configurar_push, name='notificaciones'),
    path('salir/', views.salir, name='salir'),
]
