from django.urls import path
from . import views, stock_sync, qr_mesas

app_name = 'sterak_modules'
urlpatterns = [
    path('mesa/<uuid:codigo>/', qr_mesas.abrir, name='qr_mesa'),
    path('dashboard/mesas/qr/', qr_mesas.imprimir, name='qr_mesas'),
    path('dashboard/plan/estado/', views.plan_revision, name='plan_revision'),
    path('dashboard/mi-plan/', views.my_plan, name='my_plan'),
    path('dashboard/soporte/', views.support_chat, name='support'),
    path('dashboard/stock/', views.stock, name='stock'),
    path('dashboard/stock/action/', views.stock_action, name='stock_action'),
    path('dashboard/stock/export/', views.export_csv, name='stock_export'),
    path('dashboard/stock/attachment/<uuid:purchase_id>/', views.purchase_attachment, name='purchase_attachment'),
    path('dashboard/whatsapp-automatizado/', views.whatsapp_panel, name='whatsapp'),
    path('desktop/api/v1/stock/authorization/', stock_sync.authorization_api, name='authorization_api'),
    path('desktop/api/v1/stock/events/', stock_sync.stock_api, name='stock_api'),
]
