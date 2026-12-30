# PLAN_COMERCIAL · autorización antes de ejecutar cada vista operativa.
from django.http import HttpResponseForbidden, JsonResponse

from .authorization import operational_access


SALON_ROUTES = {
    'configuracion_operativa', 'guardar_mesas_visibles', 'agregar_mozo', 'eliminar_mozo',
    'contingencia', 'ticket_mesa', 'impresoras_unificadas', 'impresoras_obtener',
    'impresoras_guardar', 'impresoras_vincular', 'impresoras_prueba_local',
    'impresoras_adicionales', 'impresoras_ruteo', 'sf12_recibir', 'sf12_estado_web',
    'imprimir_foodtruck', 'imprimir_mostrador', 'ticket_foodtruck', 'ticketera_configuracion_api', 'tickets_fiscales_pendientes', 'tickets_fiscales_confirmar',
}
TAKEAWAY_ROUTES = {'pedidos_para_llevar', 'estado_para_llevar', 'cobrar_para_llevar'}
PEDIDOS_ROUTES = TAKEAWAY_ROUTES | {'caja_mostrador', 'caja_foodtruck', 'mostrador_accion_local',
                                 'foodtruck_accion_local', 'cambiar_estado_puesto', 'cambiar_estado_global', 'cambiar_estado_pedido'}


PEDIDOS_ROUTES |= {
    'horario_mostrador', 'r25_pagos_configurar', 'r25_integraciones',
    'whatsapp_destinatarios', 'whatsapp_comprobante',
    'eliminar_pedido', 'eliminar_item_pedido', 'eliminar_todo_historial',
    'reiniciar_historial_ventas', 'api_resumen_ventas', 'api_pedidos_pendientes',
    'crear_cuenta_corriente', 'agregar_movimiento_cuenta', 'eliminar_cuenta_corriente',
    'eliminar_movimiento_cuenta', 'imprimir_comprobante_cuenta', 'imprimir_estado_cuenta',
}
GESTION_PEDIDOS = {'caja', 'historial', 'limpiar_historial', 'limpiar_todas', 'arqueo_diario',
                   'cuentas', 'cuenta', 'pedidos'}
CARTA_ROUTES = {'panel_menu_ventana', 'editar_precio', 'agregar_producto', 'editar_producto',
                'eliminar_producto', 'cambiar_disponibilidad'}


class PlanAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        name = match.url_name
        path = request.path_info
        if name in PEDIDOS_ROUTES or (match.namespace == 'gestion' and name in GESTION_PEDIDOS):
            permission = 'sterak_pedidos'
        elif name in CARTA_ROUTES:
            permission = 'sterak_carta'
        elif name == 'qr_mesas':
            permission = 'sterak_qr'
        elif (name in SALON_ROUTES or path.startswith(('/salon/', '/desktop/', '/dashboard/impresoras/'))
              or (match.namespace == 'gestion' and name in ('mesas', 'contingencia'))
              or (match.namespace == 'marca' and name and name.startswith('arca_'))):
            if name in ('authorization_api', 'stock_api'):
                return None
            permission = 'sterak_salon'
        else:
            return None
        if (not request.session.get('dashboard_auth') and not request.user.is_authenticated
                and not path.startswith(('/desktop/', '/api/'))):
            return None
        access = operational_access(request)
        if name == 'panel_menu_ventana' and request.GET.get('catalogo') == 'salon':
            permission = 'sterak_salon'
        if access[permission] or (permission == 'sterak_qr' and not access['sterak_plan_controlled']):
            return None
        message = 'Esta función no está habilitada en tu plan. Consultá Mi plan.'
        if request.method != 'GET' or '/api/' in path or name in TAKEAWAY_ROUTES:
            return JsonResponse({'status': 'error', 'mensaje': message}, status=403)
        return HttpResponseForbidden(message)
