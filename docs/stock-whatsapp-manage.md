# SterakFood · Stock y WhatsApp automatizado

## Configuración en Manage

1. Revisá e integrá la rama de Sterak Manage `feature/modulos-planes-integraciones` (commit `5c67895`), que contiene el catálogo comercial, las autorizaciones Ed25519, las credenciales individuales y el adaptador oficial de Meta.
2. Registrá el negocio y su proyecto. En **Clientes → Administrar servicios** elegí plan, vigencia y permisos. Activá Sterak Stock y/o WhatsApp. Salón POS incluye siempre el escritorio Windows mediante su circuito de activación existente.
3. Generá una credencial específica para el proyecto con los alcances `modules:read`, `whatsapp:read`, `whatsapp:ack` y `whatsapp:send` según su contrato. Copiá el identificador del proyecto y su clave pública de firma. El secreto de Manage se guarda exclusivamente en el servidor web de ese negocio.
4. Configurá las variables de entorno del servidor y programá el trabajador `python manage.py sterak_modules_loop`. En cron de ensayo puede ejecutarse con `--once`; una instancia persistente consulta cada 15 segundos. El trabajador se mantiene fuera de las solicitudes de cobro.
5. Vinculá Desktop mediante el código habitual del negocio. Su proceso `desktop_sync_loop` descarga la autorización firmada y sincroniza Stock cada dos minutos, cuando vuelve internet. El vínculo, el token de equipo y la identidad de instalación existentes se reutilizan.

Para generar QR de WhatsApp y cobrar sus pedidos en el POS compartido se requiere el Salón central habilitado (`STERAK_WEB_MESAS_COMPARTIDAS`) y, en las cajas que usan cobro central, la configuración de sincronización y cobro 6F.12E/6F.12F existente del negocio. La validación en ensayo debe confirmar que el equipo registra su actividad y recibe la comanda de cocina con la configuración de impresión vigente.

### Variables

| Variable | Contenido |
| --- | --- |
| `STERAK_MODULE_PROJECT_ID` | UUID del proyecto registrado en Manage. |
| `STERAK_MODULE_PUBLIC_KEY` | Clave pública Ed25519 en Base64 URL-safe. |
| `STERAK_MODULE_MANAGE_URL` | Origen HTTPS de Manage, sin rutas. |
| `STERAK_MODULE_PROJECT_CREDENTIAL` | Credencial privada del proyecto. |
| `STERAK_WHATSAPP_NUMBER` | Número oficial conectado, código de país y dígitos, sin signos. |
| `STERAK_WHATSAPP_LANGUAGE` | Idioma de las plantillas aprobadas, por defecto `es_AR`. |
| `STERAK_WHATSAPP_TEMPLATE_CLARIFY` | Nombre de plantilla para bienvenida y aclaraciones. |
| `STERAK_WHATSAPP_TEMPLATE_SUMMARY` | Nombre de plantilla para resumen y código de confirmación. |
| `STERAK_WHATSAPP_TEMPLATE_PENDING` | Nombre de plantilla para avisar que el POS está desconectado. |
| `STERAK_WHATSAPP_TEMPLATE_RECEIPT` | Nombre de plantilla de recepción del pedido. |

Las cuatro plantillas requieren aprobación oficial de Meta y un parámetro de texto de cuerpo. Su contenido fijo y su uso se deben revisar con Meta. La cuenta comercial, WABA, número, token y recepción de webhooks se gestionan centralmente en Manage. Los datos de la aplicación Meta permanecen en ese servidor.

## Stock en el negocio

Entrá mediante el PIN operativo y seleccioná **Stock** en Salón o Panel. Las pestañas permiten ver inventario, movimientos, proveedores, compras, pagos y alertas. Las acciones de escritura requieren `stock.write`, y la consulta y administración de proveedores requiere además `stock.suppliers`. Los botones y las rutas verifican autorizaciones desde el backend.

- Registrá un artículo con código único, categoría, unidad, stock mínimo y costo unitario. El saldo se obtiene de los movimientos. El estado desactivado conserva su historial.
- Para operar en modo automático, elegí un producto de catálogo y un artículo con una conversión positiva. Por ejemplo una caja de seis botellas puede consumir seis unidades de inventario. El vínculo puede deshabilitarse. Las operaciones manuales y recuentos siguen disponibles. Las existencias pueden quedar negativas si hay faltantes, para que el cobro confirmado se registre y la diferencia sea visible en alertas.
- Registrá entradas, salidas, ajustes con signo, recuentos físicos, pérdidas, roturas y vencimientos. Un recuento requiere el saldo que el operador tenía al contar. Si cambió en otra caja, se registra un conflicto para revisión.
- Los movimientos automáticos se registran al cobrar en Salón, confirmar una venta para llevar o recibir una aprobación de Mercado Pago. Los mostradores con efectivo registran stock cuando el pedido se marca listo o entregado según el circuito existente. Las mesas QR/WhatsApp en efectivo descuentan al cobrar la cuenta. Los pedidos pendientes, los tickets comunes y las impresiones por sí solas carecen de efecto sobre stock. Un cobro parcial afecta las cantidades cobradas. El identificador de venta y el de la operación de inventario evitan repetir descuentos.
- En **Anulaciones por conciliar**, elegí qué cantidad volvió físicamente al inventario o se perdió. Las anulaciones antes de cobrar no habían descontado stock: solo una pérdida confirmada genera salida. En ventas ya descontadas, la devolución incrementa las existencias y la merma registra una corrección sin volver a descontar. El historial permite registrar devoluciones parciales, con límite de lo vendido.
- Cargá un proveedor con sus datos y precios. Registrá una compra y sus renglones, adjuntá opcionalmente un PDF, PNG o JPG de hasta 512 KB. Al pulsar **Recibir mercadería** se genera una única entrada y se actualiza el costo estimado al último precio de recepción. Registrá pagos parciales o totales. Cada proveedor muestra su saldo total pendiente; los precios, compras y pagos forman un historial propio.
- Exportá el inventario en CSV UTF-8 con BOM y separador `;`, compatible con Excel. Para importar artículos nuevos usá `codigo;nombre;categoria;unidad;minimo;costo;cantidad`, importes con punto decimal y unidades `unidad`, `kilo`, `gramo`, `litro`, `caja` o `paquete`. La importación es transaccional y rechaza códigos repetidos para evitar modificar saldos accidentalmente.

## Autorización, datos y sincronización offline

El cliente compartido `sterak_entitlements_client.py` verifica firma, identidad y plazos. La caché vive en `ModuleAuthorization` en la base de cada instalación. Desktop obtiene el documento firmado y la clave pública mediante su equipo ya vinculado, a través de HTTPS, y mantiene fijada la identidad de proyecto y clave en esa instalación. Las credenciales privadas de proyecto permanecen en el servidor.

- El Salón POS existente continúa funcionando ante indisponibilidad de Manage. Stock necesita una autorización previa y vigente. Manage fija hasta 48 horas offline para Stock. Luego sus operaciones quedan deshabilitadas hasta renovar la autorización; los movimientos ya guardados y las operaciones pendientes se conservan. Las ventas de POS ocurridas fuera de la vigencia de Stock requieren conciliación al reactivar el módulo.
- `StockEvent` es el libro de operaciones con UUID, contenido, hash, operador, fecha, estado y secuencia. En PostgreSQL la fila `StockState` serializa la asignación de secuencias y la aplicación de eventos. Los movimientos son independientes de `Pedido` y no se modifican al archivar caja. Desktop registra eventos y saldos locales en la misma transacción SQLite. El servidor recibe los eventos con la identidad ya registrada de la caja, deduplica y devuelve acuse. Las proyecciones se reconstruyen cuando hay operaciones optimistas que deben reconciliarse. Un conflicto mantiene el evento original visible e identificado; el operador puede revisarlo y registrar una corrección con los datos actuales.
- Las compras, pagos, recepciones, recuentos y actualizaciones de fichas se validan de nuevo en PostgreSQL. Se admite el envío de movimientos concurrentes mediante el libro, y se rechazan cambios de versión obsoletos. El dispositivo de confianza de un mismo negocio conserva el libro completo para operar offline; la UI y los endpoints humanos aplican los permisos comerciales específicos para proveedores. Cada instalación tiene su propia base de datos y certificado de vinculación. Los movimientos de otros negocios no se sincronizan.

### API de sincronización de cajas

Las rutas requieren `Authorization: Bearer <token de equipo>`, `X-Sterak-Device` y `X-Sterak-Installation`. La identidad se valida contra `DesktopRegisteredDevice` y la instalación web. Nunca se envían credenciales de Meta o Manage al Desktop.

| Método y ruta | Función |
| --- | --- |
| GET `/desktop/api/v1/stock/authorization/` | Documento firmado, clave pública, instalación y proyecto. |
| GET `/desktop/api/v1/stock/events/?after=0` | Eventos de la instalación, ordenados por secuencia, con indicador `more`. |
| POST `/desktop/api/v1/stock/events/` | Operación de la cola local con UUID, tipo, payload, hash, actor y fecha. Requiere permiso de escritura; proveedores también su permiso específico. |

La API de eventos en el servidor exige PostgreSQL persistente. Devuelve 401/403 ante credencial o permiso inválido, 409 ante conflicto o datos incompatibles y 503 si el receptor carece de PostgreSQL. El trabajador guarda estos estados localmente y reintenta las fallas temporales con los mismos UUID.

## Pedidos por WhatsApp

1. Desde el panel web o Salón web abrí **WhatsApp QR**. Generá un QR para una cuenta abierta que disponga de un UUID de sesión en el Salón compartido. Cada QR vincula un remitente, vence a las dos horas y queda inválido cuando cambia la cuenta de esa mesa. Emitir otro QR revoca el anterior.
2. El cliente escanea el código y envía el texto precargado `MESA <referencia>`. El servicio central de Manage recibe el mensaje oficial de Meta y lo entrega al inbox del proyecto correspondiente.
3. El cliente puede escribir «Hola, quiero dos Coca-Colas y tres hamburguesas sin cebolla». El intérprete local reconoce cantidades, nombres de catálogo y observaciones simples de exclusión. Cuando hay ambigüedad solicita el nombre exacto. Platos con selecciones obligatorias complejas se derivan a la carta o al mozo. La arquitectura actual de Manage tiene la integración de IA preparada, pendiente de un proveedor autorizado. Este intérprete permite probar el flujo sin un modelo externo y no inventa precios ni productos.
4. SterakFood consulta el catálogo del mostrador principal, muestra el resumen y genera un código `CONFIRMAR XXXXXXXX` válido durante 15 minutos. Al confirmarlo vuelve a verificar la sesión, disponibilidad, precio y conexión de la caja responsable. El pedido se registra como consumo pendiente de cobro y se incorpora al estado compartido de la mesa con una referencia específica de WhatsApp. Se sincroniza con Desktop por el circuito existente y queda disponible en la cola habitual de comandas. La recepción confirmada se encola para WhatsApp una vez que el pedido quedó persistido.
5. Si la caja titular está desconectada, el pedido de confirmación permanece en el inbox local con su UUID y se reintenta cuando recupera la conexión, acotado por la vigencia de la sesión y el resumen. El cliente recibe el estado pendiente si se dispone de la plantilla aprobada. Los reintentos de Meta/Manage y del trabajador reutilizan las claves de evento y mensaje; se consulta el estado de salida de Manage para mostrar si Meta aceptó el mensaje, lo entregó o lo rechazó. El cobro central desde Desktop consolida en una sola venta los renglones de la mesa y conserva los pedidos originales de cocina vinculados a esa venta. Desde la web se utiliza el cierre existente y se conserva la referencia original. Los renglones de WhatsApp quedan protegidos de ediciones directas en el snapshot para impedir que se pierdan, trasladen o dupliquen. Las mesas con pedidos externos requieren conexión al confirmar el cobro central.

El flujo utiliza los endpoints de Manage `/api/sterak/v1/whatsapp/events/`, `events/ack/`, `messages/` y `messages/<uuid>/`. La autorización firmada y los permisos de emisión se verifican antes de procesar. WhatsApp requiere conexión. El POS y Stock no dependen de una respuesta de WhatsApp.

## Migraciones y prueba de instalación

En una copia aislada con PostgreSQL y en Desktop SQLite:

```powershell
python manage.py migrate --noinput
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test sterak_modules --noinput
```

Las migraciones `sterak_modules.0001_initial`, `0002_cancellationreview`, `0003_stock_state` y `0004_whatsappdraft_paid_order` crean tablas nuevas, inicializan un cursor vacío y guardan la relación del pedido original con el cobro consolidado. Las migraciones no generan productos ni ventas, no emiten facturas y no necesitan modificar las tablas de inventario de otros negocios. Antes de cualquier publicación, probar también una instalación Desktop existente actualizada con copia de su base, configurar el trabajador de Manage y SterakFood en ensayo y validar el alta de una cuenta real de Meta autorizada. Las pruebas automatizadas de esta entrega usan datos ficticios y dobles de la API externa. La prueba de impresión con la impresora física de cada caja permanece pendiente.
