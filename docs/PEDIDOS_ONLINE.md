
# Pedidos de la carta y confirmación de pagos

La carta, las modalidades de entrega y los temas siguen usando las vistas existentes. Cada revisión del carrito tiene una operación durable ligada a su sesión. Si se pierde la respuesta, volver a confirmar recupera el mismo pedido. El servidor vuelve a validar catálogo, mostrador, cantidades, opciones, descuentos y envío.

En la carta del Buffet, el cliente elige cómo recibir el pedido y completa sus datos en una pantalla. En la siguiente elige el pago y confirma. Los pedidos en mesa piden nombre y número de mesa. El retiro y el envío piden un teléfono de contacto. En Foodtruck se completa el retiro y el pago en una sola pantalla.

## Efectivo

1. El cliente confirma. Django guarda el pedido como **Pendiente de confirmación** y genera el enlace de WhatsApp con cantidades, productos, subtotales y total. Si el navegador bloquea la apertura, el enlace sigue en el seguimiento. Para un detalle excepcionalmente largo, el seguimiento permite copiar el texto completo.
2. El cliente puede volver al seguimiento del GIF desde el menú o la pestaña original. El personal ve la solicitud en **Pedidos** o **Caja Foodtruck**. Abrir WhatsApp solo prepara el mensaje. El cliente lo envía desde WhatsApp.
3. **Aceptar pedido** habilita la comanda y el seguimiento pasa a **Estamos preparando tu pedido**. **Rechazar pedido** muestra el rechazo y cierra la solicitud. La decisión se registra con fecha y usuario Django, sesión seudonimizada del panel con PIN o equipo autorizado de Foodtruck. Un PIN compartido identifica la sesión operativa.

El destino se toma de `RESTAURANT_WHATSAPP`, del teléfono del mostrador o del **Número principal** en **Configurar WhatsApp**, en ese orden. Se valida con el código de país configurado, que por defecto es Argentina. Si falta un número válido, la carta informa que el efectivo por WhatsApp no está disponible y conserva el carrito. No se usa la API de WhatsApp Business.

## Mercado Pago

El pedido pendiente se vincula a una preferencia de Checkout Pro. El retorno del navegador muestra el seguimiento y solicita una verificación. La API coteja la referencia del pedido, el ID del pago, el importe de la orden, la moneda, el modo de producción y la cuenta recaudadora. Recién un pago aprobado y sin devolución registrada habilita preparación. Los avisos repetidos mantienen la misma orden. Una firma válida autentica el webhook y su contenido también se confirma contra la API. [Referencia de Checkout Pro](https://www.mercadopago.com.ar/developers/es/reference/online-payments/checkout-pro-preferences/overview)

Con webhook firmado, el flujo funciona aunque el comprador cierre la pestaña. En instalaciones que verifican con el token y el receptor, el seguimiento consulta automáticamente y el personal puede verificar desde caja. Para acreditar también con todas las pantallas cerradas, programá `python manage.py reconciliar_pagos_online --limite 25` en el servidor central. El comando procesa pedidos recientes con preferencia válida y comparte el límite de consultas por pedido con el seguimiento. Una caída de Mercado Pago permite retomar la misma orden y recuperar su preferencia mediante la referencia.

| Estado | Operación |
| --- | --- |
| Pendiente de confirmación | Efectivo a la espera de la decisión del personal |
| Pendiente | Checkout Pro a la espera de un pago verificado |
| Pago no aprobado | Consulta o aviso validado de rechazo o cancelación del pago |
| En preparación | Aceptación operativa o pago aprobado con comanda habilitada |
| Listo o entregado | Continuación del flujo habitual |
| Rechazado o cancelado | Solicitud cerrada |

Se limita la cantidad de pedidos nuevos por sesión. En las modalidades que piden teléfono también se limita por huella de teléfono válido. Una red Wi-Fi compartida no agrupa los clientes en el mismo límite. La bitácora registra la decisión y los excesos con identificadores y huellas, sin volcar teléfonos ni credenciales.

## Cocina, caja y contingencias

Los ajustes de impresoras existentes siguen determinando los destinos. El perfil Foodtruck actualizado incorpora los pedidos web aceptados o acreditados a su cola USB persistente cuando la impresión local está habilitada. El equipo que reservó el ticket conserva su trabajo y envía el acuse a la web.

Para cocina y barra de Buffet, actualizá `ticketera.py` en la PC donde corre el agente. Conservá su `TICKETERA_PRINT_TOKEN` y su configuración de impresoras. El protocolo 2 reserva cada destino en la base antes de emitir papel y confirma cocina y barra por separado. Los agentes anteriores conservan el flujo histórico. Una conexión a la impresora que falla antes de enviar papel queda disponible para reintento. Si se cortó durante el envío o se perdió el agente, revisá la impresora y detené la instancia anterior antes de recuperar el destino:

```powershell
python manage.py recuperar_comanda_online 123 cocina --resultado impreso --papel-revisado
python manage.py recuperar_comanda_online 123 cocina --resultado pendiente --papel-revisado
```

Usá el ID interno del pedido y elegí el resultado que corresponda al papel que encontraste. Este control cubre la incertidumbre de las impresoras térmicas cuando la PC o la red se interrumpen. El agente de Desktop conserva su mecanismo de revisión de trabajos inciertos.

## Ensayo

En una base de prueba, aplicá `python manage.py migrate --noinput`. La migración `pedidos.0038_checkout_online` agrega metadatos de checkout y amplía el estado de `Pedido`. Los registros anteriores conservan sus valores. En un entorno con usuario de aplicación restringido, la migración requiere ejecutar como propietario del esquema. Las credenciales siguen por variables de entorno o configuración existente.

```powershell
python manage.py test pedidos.tests_checkout_online pedidos.tests_confirmacion_mp_api pedidos.tests_appsec_r23 --noinput
python manage.py test --noinput
```

El recorrido de navegador usa el servidor local de `frontend/pruebas/servidor.py` con `RESTAURANT_WHATSAPP` de ensayo y `frontend/pruebas/checkout_online.mjs` con el `conexion.json` que genera. Intercepta WhatsApp y simula la pérdida de la primera respuesta. Los casos de pago utilizan credenciales y respuestas simuladas. La aceptación, el cambio del seguimiento, la impresión de prueba y el enlace de una notebook real son pasos verificables en un entorno autorizado antes de publicar.


## Archivos de esta entrega

| Área | Archivos |
| --- | --- |
| Checkout y estados | `pedidos/checkout_online.py`, `pedidos/models.py`, `pedidos/migrations/0038_checkout_online.py`, `pedidos/views.py`, `pedidos/urls.py`, `pedidos/context_processors.py` |
| Mercado Pago | `pedidos/pagos_seguros_r23.py`, `pedidos/management/commands/reconciliar_pagos_online.py` |
| Cocina, Desktop y Foodtruck | `pedidos/comandas_online.py`, `pedidos/management/commands/recuperar_comanda_online.py`, `ticketera.py`, `desktop6d/printing.py`, `pedidos/foodtruck_web.py`, `pedidos/impresion_foodtruck.py`, `pedidos/mostrador.py` |
| Consultas y cierres | `pedidos/gestion/datos.py`, `pedidos/gestion/views.py`, `pedidos/ventas_jornada.py`, `pedidos/cierre_sincronizado_r192.py` |
| Carta, seguimiento y caja | `pedidos/static/script/buffet.js` y su derivado `buffet_publico.js`, `pedidos/templates/pedidos/seguimiento.html`, `pedidos_panel.html`, `caja_foodtruck_pedidos.html`, `base.html` y `cuentas_ventana.html` |
| Pruebas y documentación | `pedidos/tests_checkout_online.py`, `pedidos/tests_cierre_sincronizado_r192.py`, `pedidos/tests_confirmacion_mp_api.py`, `frontend/pruebas/checkout_online.mjs`, `README.md`, `docs/PEDIDOS_ONLINE.md` |
