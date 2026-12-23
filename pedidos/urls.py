from django.views.decorators.clickjacking import xframe_options_sameorigin
# SISTEMA SM: rutas de la aplicación Pedidos
from django.urls import path
from marca import pwa
from . import views, impresoras_views, fiscal_views, para_llevar, configuracion_operativa, fiscal_integral_5j, salon_layout
from . import ayuda_pin, whatsapp_views
from .mostrador import caja_foodtruck, caja_mostrador, ticket_foodtruck
from . import foodtruck_web, impresion_foodtruck
from . import horarios_mostrador
from . import anulaciones_remotas, anulaciones_salon, cobros_remotos, publicaciones

app_name = 'pedidos'
from .fotos_r174 import foto_optimizada

urlpatterns = [
    path('carta/<slug:slug>/imagen/<slug:tipo>/', publicaciones.imagen_mostrador, name='imagen_mostrador'),
    path('dashboard/mostradores/<slug:slug>/imagenes/', publicaciones.configurar_imagenes, name='configurar_imagenes_mostrador'),
    path('desktop/api/v1/cobros-salon/solicitud/<str:operacion_id>/', cobros_remotos.api_equipo, name='solicitud_cobro_remoto'),
    path('salon/anular-cuenta/estado/<uuid:solicitud_id>/', anulaciones_remotas.estado_web, name='estado_anulacion_salon'),
    path('desktop/api/v1/anulaciones-salon/solicitud/<uuid:solicitud_id>/', anulaciones_remotas.api_equipo, name='solicitud_anulacion_central'),
    path('salon/anular-cuenta/', anulaciones_salon.anular, name='anular_cuenta_salon'),
    path('salon/api/anulaciones/', anulaciones_salon.detalle, name='anulaciones_salon'),
    path('desktop/api/v1/anulaciones-salon/', anulaciones_salon.anular_central, name='anular_salon_central'),
    path('dashboard/contingencia/', whatsapp_views.contingencia, name='contingencia'),
    path('dashboard/comprobantes/configurar/', whatsapp_views.configurar, name='whatsapp_configurar'),
    path('dashboard/comprobantes/destinatarios/', whatsapp_views.destinatarios, name='whatsapp_destinatarios'),
    path('dashboard/comprobantes/preparar/', whatsapp_views.comprobante, name='whatsapp_comprobante'),
    path('dashboard/foodtruck/', caja_foodtruck, name='caja_foodtruck'),
    path('dashboard/mostradores/<slug:slug>/', caja_mostrador, name='caja_mostrador'),
    path('dashboard/mostradores/<slug:slug>/horarios/', horarios_mostrador.configurar, name='horario_mostrador'),
    path('dashboard/foodtruck/pedidos/<int:pedido_id>/ticket/', ticket_foodtruck, name='ticket_foodtruck'),
    path('dashboard/foodtruck/pedidos/<int:pedido_id>/imprimir/', impresion_foodtruck.imprimir_foodtruck, name='imprimir_foodtruck'),
    path('dashboard/mostradores/<slug:slug>/pedidos/<int:pedido_id>/imprimir/', impresion_foodtruck.imprimir_foodtruck, name='imprimir_mostrador'),
    path('desktop/foodtruck/imprimir/', impresion_foodtruck.imprimir_foodtruck_web_local, name='imprimir_foodtruck_web_local'),
    path('desktop/api/v1/foodtruck/ticket/', impresion_foodtruck.contenido_ticket_foodtruck, name='contenido_ticket_foodtruck'),
    path('desktop/api/v1/foodtruck/ticket/<int:pedido_id>/confirmar/', impresion_foodtruck.confirmar_ticket_foodtruck, name='confirmar_ticket_foodtruck'),
    path('desktop/api/v1/foodtruck/pedidos/', foodtruck_web.lista_web, name='foodtruck_lista_web'),
    path('desktop/api/v1/foodtruck/pedidos/<int:pedido_id>/<str:accion>/', foodtruck_web.accion_web, name='foodtruck_accion_web'),
    path('dashboard/foodtruck/web/<int:pedido_id>/<str:accion>/', foodtruck_web.accion_local, name='foodtruck_accion_local'),
    path('desktop/api/v1/mostradores/<slug:slug>/pedidos/', foodtruck_web.lista_web, name='mostrador_lista_web'),
    path('desktop/api/v1/mostradores/<slug:slug>/pedidos/<int:pedido_id>/<str:accion>/', foodtruck_web.accion_web, name='mostrador_accion_web'),
    path('dashboard/mostradores/<slug:slug>/web/<int:pedido_id>/<str:accion>/', foodtruck_web.accion_local, name='mostrador_accion_local'),
    path('catalogo/foto/<int:size>/<path:path>', foto_optimizada, name='foto_optimizada_r174'),
    path('salon/fiscal/historial-5j/', fiscal_integral_5j.historial_5j, name='fiscal_historial_5j'),
    path('salon/fiscal/para-llevar/<int:pedido_id>/facturar-5j/', fiscal_integral_5j.facturar_para_llevar_5j, name='fiscal_facturar_para_llevar_5j'),
    path('salon/fiscal/emitir-manual/', fiscal_integral_5j.emitir_manual_5j, name='fiscal_emitir_manual'),
    path('salon/fiscal/consultar/<int:factura_id>/', fiscal_integral_5j.recuperar_5j, name='fiscal_consultar_incierta'),
    path('api/tickets-fiscales-pendientes/', fiscal_views.tickets_fiscales_pendientes, name='tickets_fiscales_pendientes'),
    path('api/tickets-fiscales-confirmar/<int:factura_id>/', fiscal_views.confirmar_impresion, name='tickets_fiscales_confirmar'),
    # Panel de impresoras: guarda destinos, no imprime desde Render.
    path('dashboard/impresoras/configuracion/', impresoras_views.impresoras_obtener, name='impresoras_obtener'),
    path('dashboard/impresoras/guardar/', impresoras_views.impresoras_guardar, name='impresoras_guardar'),
    path('dashboard/impresoras/vincular/', impresoras_views.impresoras_vincular, name='impresoras_vincular'),
    path('api/ticketera/configuracion/', impresoras_views.ticketera_configuracion_api, name='ticketera_configuracion_api'),
    path('salon/api/resumen-ventas/', views.salon_resumen_ventas_api, name='salon_resumen_ventas_api'),
    path('salon/api/reiniciar-historial-ventas/', views.reiniciar_historial_ventas, name='reiniciar_historial_ventas'),
    path('salon/api/respaldo-local/', views.respaldo_mesas_local_api, name='respaldo_mesas_local_api'),
    path('salon/estado-ticket/', views.estado_ticket_salon, name='estado_ticket_salon'),
    path('salon/fiscal/', views.fiscal_preparacion, name='fiscal_preparacion'),
    path('salon/fiscal/borrador/', views.fiscal_guardar_borrador, name='fiscal_guardar_borrador'),
    path('salon/fiscal/probar-conexion/', views.fiscal_probar_conexion_arca, name='fiscal_probar_conexion_arca'),
    path('dashboard/cuentas/<int:cuenta_id>/saldar/', views.saldar_cuenta_corriente, name='saldar_cuenta_corriente'),

    # ==========================================
    # 1. RUTAS PÚBLICAS (CLIENTES)
    # ==========================================
    path('', views.bienvenida, name='bienvenida'),
    path('menu/', views.inicio, name='inicio'),
    path('opinion/enviar/', views.enviar_opinion, name='enviar_opinion'),
    # urls de pago
    path('webhook-nave/', views.webhook_nave, name='webhook_nave'),
    path('exito-nave/<int:pedido_id>/', views.pago_exitoso_nave, name='pago_exitoso_nave'),
    path('webhook-mp/', views.webhook_mercadopago, name='webhook_mercadopago'),
    # ==========================================
    # 2. RUTAS DEL CARRITO DE COMPRAS
    # ==========================================
    path('carrito/agregar/<int:producto_id>/', views.agregar_al_carrito, name='agregar_al_carrito'),
    path('carrito/sumar/<str:llave>/', views.sumar_carrito, name='sumar_carrito'),
    path('carrito/limpiar/', views.limpiar_carrito, name='limpiar_carrito'),
    path('carrito/ver/', views.ver_carrito, name='ver_carrito'),
    path('carrito/eliminar/<str:llave>/', views.eliminar_del_carrito, name='eliminar_del_carrito'),
    path('carrito/restar/<str:llave>/', views.restar_del_carrito, name='restar_del_carrito'),
    # ==========================================
    # 3. PROCESAMIENTO DE PEDIDOS (AJAX)
    # ==========================================
    path('procesar/', views.procesar_pedido, name='procesar_pedido'),
    path('exito/<int:pedido_id>/', views.pago_exitoso, name='pago_exitoso'),
    path('api/pedido/<int:pedido_id>/estado/', views.estado_pedido_api, name='api_estado_pedido'),
    # 🔥 ACÁ ESTÁ LA RUTA QUE TE FALTABA PARA EVITAR EL 404 🔥
    path('seguimiento/<int:pedido_id>/', views.seguimiento_pedido, name='seguimiento_pedido'),
    path('seguimiento/<int:pedido_id>/confirmar-pago/', views.confirmar_pago_mercadopago, name='confirmar_pago_mercadopago'),
    # ==========================================
    # 4. RUTAS DEL DASHBOARD (PANEL DE CONTROL)
    # ==========================================
    # Paso 4A: ajustes por negocio sin repetir los modelos de mozos/impresoras.
    path('dashboard/configuracion-operativa/', xframe_options_sameorigin(configuracion_operativa.configuracion_operativa), name='configuracion_operativa'),
    path('dashboard/configuracion-operativa/mesas/', configuracion_operativa.guardar_mesas_visibles, name='guardar_mesas_visibles'),
    path('salon/api/distribucion-visual/', salon_layout.salon_layout_api, name='salon_layout_api'),
    path('salon/api/estado-enlace/', salon_layout.estado_enlace_salon, name='estado_enlace_salon'),
    path('salon/api/cobros-directos-pc/', salon_layout.cobros_directos_pc, name='cobros_directos_pc'),
    path('desktop/api/v1/distribucion-salon/', salon_layout.desktop_layout_api, name='desktop_layout_api'),
    path('dashboard/carta/', xframe_options_sameorigin(views.carta_pos), name='carta_pos'),
    path('dashboard/menu/', xframe_options_sameorigin(views.panel_menu_ventana), name='panel_menu_ventana'),
    path('dashboard/', xframe_options_sameorigin(views.panel_control), name='panel_control'),
    path('dashboard/configuracion/actualizar/', views.actualizar_configuracion, name='actualizar_configuracion'),
    path('dashboard/popup-bienvenida/subir/', views.subir_popup_bienvenida, name='subir_popup_bienvenida'),
    path('dashboard/popup-bienvenida/eliminar/', views.eliminar_popup_bienvenida, name='eliminar_popup_bienvenida'),
    path('dashboard/opinion/<int:opinion_id>/leida/', views.marcar_opinion_leida, name='marcar_opinion_leida'),
    path('dashboard/opinion/<int:opinion_id>/eliminar/', views.eliminar_opinion, name='eliminar_opinion'),
    path('dashboard/mozo/agregar/', views.agregar_mozo, name='agregar_mozo'),
    path('dashboard/mozo/<int:mozo_id>/eliminar/', views.eliminar_mozo, name='eliminar_mozo'),
    path('dashboard/agregar/', xframe_options_sameorigin(views.agregar_producto), name='agregar_producto'),
    path('dashboard/eliminar/<int:producto_id>/', views.eliminar_producto, name='eliminar_producto'),
    path('dashboard/editar-precio/<int:producto_id>/', views.editar_precio, name='editar_precio'),
    path('dashboard/producto/toggle/<int:producto_id>/', views.cambiar_disponibilidad, name='cambiar_disponibilidad'),
    path('dashboard/puesto/toggle/<int:puesto_id>/', views.cambiar_estado_puesto, name='cambiar_estado_puesto'),
    path('dashboard/pedido/eliminar/<int:pedido_id>/', views.eliminar_pedido, name='eliminar_pedido'),
    path('dashboard/item/eliminar/<int:item_id>/', views.eliminar_item_pedido, name='eliminar_item_pedido'),
    path('dashboard/eliminar-todo/', views.eliminar_todo_historial, name='eliminar_todo_historial'),
    path('dashboard/producto/<int:producto_id>/actualizar-puestos/', views.actualizar_producto_puestos, name='actualizar_producto_puestos'),
    path('dashboard/pedido/<int:pedido_id>/estado/<str:nuevo_estado>/', views.cambiar_estado_pedido, name='cambiar_estado_pedido'),
    path('dashboard/login/', views.login_dashboard, name='login_dashboard'),
    path('dashboard/login/ayuda-pin/', ayuda_pin.solicitar, name='ayuda_pin'),
    path('dashboard/producto/nuevo/', xframe_options_sameorigin(views.agregar_producto), name='agregar_producto'),
    path('dashboard/producto/editar/<int:producto_id>/', xframe_options_sameorigin(views.editar_producto), name='editar_producto'),
    path('cambiar-estado-global/', views.cambiar_estado_global, name='cambiar_estado_global'),
    path('api/resumen-ventas/', views.api_resumen_ventas, name='api_resumen_ventas'),
    path('salon/cuentas/', views.cuentas_ventana_salon, name='cuentas_ventana_salon'),
    path('salon/', views.salon, name='salon'),
    path('salon/para-llevar/', para_llevar.pedidos_para_llevar, name='pedidos_para_llevar'),
    path('salon/para-llevar/<int:pedido_id>/cobrar/', para_llevar.cobrar_para_llevar, name='cobrar_para_llevar'),
    path('salon/para-llevar/<int:pedido_id>/estado/', para_llevar.estado_para_llevar, name='estado_para_llevar'),
    path('salon/importar-codigos/', views.importar_codigos_salon, name='importar_codigos_salon'),
    path('salon/catalogo/', views.catalogo_salon_api, name='catalogo_salon_api'),
    path('salon/catalogo/<int:producto_id>/editar/', views.editar_producto_salon, name='editar_producto_salon'),
    path('salon/imprimir-ticket/', views.imprimir_ticket_salon, name='imprimir_ticket_salon'),
    path('salon/cobrar-mesa/', views.cobrar_mesa_salon, name='cobrar_mesa_salon'),
    path('salon/estado-cobro/', views.estado_cobro_salon, name='estado_cobro_salon'),
    # 🔥 NUEVA RUTA PARA DESCARGAR EL BACKUP 🔥
    path('dashboard/backup/', views.descargar_backup_secreto, name='descargar_backup'),
    # ==========================================
    # 5. API PARA TICKETERA LOCAL (NUEVO)
    # ==========================================
    path('api/pedidos-pendientes/', views.api_pedidos_pendientes, name='api_pedidos_pendientes'),
    path('api/comanda-online/<int:pedido_id>/', views.api_comanda_online, name='api_comanda_online'),
    path('api/marcar-impreso/<int:pedido_id>/', views.api_marcar_impreso, name='api_marcar_impreso'),
    path('ticket-mesa/<int:pedido_id>/', views.ticket_mesa, name='ticket_mesa'),
    # ==========================================
    # 6. VOLVIENDOLO UNA APP
    # ==========================================
    path('manifest.json', pwa.publico),
    path('sw.js', pwa.worker),

    # SAN MARTIN - CUENTAS CORRIENTES Y COMPROBANTES
    path('dashboard/cuentas/crear/', views.crear_cuenta_corriente, name='crear_cuenta_corriente'),
    path('dashboard/cuentas/<int:cuenta_id>/movimiento/', views.agregar_movimiento_cuenta, name='agregar_movimiento_cuenta'),
    path('dashboard/cuentas/<int:cuenta_id>/eliminar/', views.eliminar_cuenta_corriente, name='eliminar_cuenta_corriente'),
    path('dashboard/cuentas/movimiento/<int:movimiento_id>/eliminar/', views.eliminar_movimiento_cuenta, name='eliminar_movimiento_cuenta'),
    path('dashboard/cuentas/comprobante/<int:comprobante_id>/imprimir/', views.imprimir_comprobante_cuenta, name='imprimir_comprobante_cuenta'),
    path('dashboard/cuentas/<int:cuenta_id>/imprimir-estado/', views.imprimir_estado_cuenta, name='imprimir_estado_cuenta'),
    path('salon/api/pedidos-web/', views.salon_pedidos_web_api, name='salon_pedidos_web_api'),
    path('salon/api/pedidos-online/', foodtruck_web.salon_pedidos_online, name='salon_pedidos_online'),
    path('salon/api/pedidos-online/<int:pedido_id>/<str:accion>/', foodtruck_web.salon_accion_online, name='salon_accion_online'),
    path('api/tickets-cuenta-pendientes/', views.api_tickets_cuenta_pendientes, name='api_tickets_cuenta_pendientes'),
    path('api/marcar-ticket-cuenta-impreso/<int:trabajo_id>/', views.api_ticket_cuenta_impreso, name='api_ticket_cuenta_impreso'),
]


# STERAKFOOD_6F9_R2_WEB_DESKTOP - mismas rutas en Web y Desktop
from . import impresoras_unificadas as _sf_unifica_impresoras
urlpatterns += [
    path('dashboard/impresoras/', xframe_options_sameorigin(_sf_unifica_impresoras.impresoras_unificadas), name='impresoras_unificadas'),
    path('dashboard/impresoras/probar/<str:sector>/', _sf_unifica_impresoras.prueba_local, name='impresoras_prueba_local'),
    path('dashboard/impresoras/adicionales/', _sf_unifica_impresoras.adicionales_local, name='impresoras_adicionales'),
    path('dashboard/impresoras/ruteo/', _sf_unifica_impresoras.ruteo_local, name='impresoras_ruteo'),
]


# SF_6F12D_WEB_SHARED
from desktop6e.web_shared_salon_6f12d import api as _sf12d_salon_api
urlpatterns.append(path('salon/api/mesas-compartidas-6f12d/', _sf12d_salon_api, name='sf12d_mesas_compartidas'))


# SF_6F12F_R4_HISTORY: listado central, sin operaciones comerciales.
from desktop6e.historial_ventas_6f12f import historial_salon as _sf12f_historial
urlpatterns.append(path('salon/api/historial-ventas-6f12f/', _sf12f_historial, name='historial_ventas_6f12f'))


# SF_6F12F_R42_TICKET: ticket histórico web/Desktop, GET autenticado.
from desktop6e.historial_ticket_r42 import historial_ticket_salon as _sf12f_ticket_salon
urlpatterns.append(path('salon/api/historial-ticket-6f12f/<int:pedido_id>/', _sf12f_ticket_salon, name='historial_ticket_r42'))

# STERAK_R16_3: archivo semanal central, solo propietario
from .historial_semanal_r16 import corte_semanal as _r16_corte
urlpatterns.append(path('salon/historial-semanal/', _r16_corte, name='corte_semanal_r16'))
# R25G3_ENTREGAS
from entregas_r25 import views as entregas_r25
urlpatterns += [path('entregas/cliente/', entregas_r25.contacto, name='r25_contacto'), path('entregas/direcciones/', entregas_r25.direcciones, name='r25_direcciones')]
# R25G4_PAGOS
from entregas_r25 import pagos_views as _pagos_r25g4
urlpatterns += [path('dashboard/medios-de-pago/', _pagos_r25g4.configurar, name='r25_pagos_configurar')]
# R25G5_INTEGRACIONES
from entregas_r25 import integraciones_views as _r25g5_integraciones
urlpatterns += [path('dashboard/medios-de-pago/integraciones/', _r25g5_integraciones.configurar, name='r25_integraciones'), path('dashboard/medios-de-pago/integraciones/mp/callback/', _r25g5_integraciones.callback, name='r25_mp_callback')]
