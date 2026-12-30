# SterakFood — Sistema POS gastronómico web

Base para restaurantes, cafeterías y buffets. La web usa Django con PostgreSQL. Desktop Windows opera con SQLite durante los cortes y sincroniza con la web cuando recupera la conexión. La identidad, los mostradores, las impresoras y las integraciones se configuran por negocio.

## Funciones (código actualizado desde San Martín)
- Salón POS: mesas, mozos, división, cobros manuales, cuentas corrientes, Ventas, edición rápida e impresión.
- Menú web, pedidos QR, preferencias del local, panel de administración.
- ARCA WSAA + WSFEv1 en módulo experimental: `*` manual, autorización de Factura B y cola de impresión fiscal.
- Marca y servicios configurables por instalación (`RESTAURANT_NAME`, `PANEL_PIN`, credenciales de WhatsApp y ARCA).

## Cambios recientes

- `#QR_POR_MESA` En **Editar mesas → QR por mesa** se imprimen códigos fijos de las mesas visibles. El módulo de Manage `qr-mesa` habilita el envío a la cuenta compartida de Salón. Requiere PostgreSQL, `STERAK_WEB_MESAS_COMPARTIDAS=1`, pedidos habilitados y una cuenta abierta. El cliente paga al cerrar la mesa. Los pedidos directos y Para llevar mantienen su flujo.
- `#MI_PLAN` El propietario consulta su plan y las opciones de compra en **Mi plan**. Los pagos requieren precios activos y la cuenta de Mercado Pago de Sterak configurada en Manage.
- `#CHAT_DE_SOPORTE` El botón **Soporte** conecta a cada negocio con **Chat y soporte** de Sterak Manage. Requiere credencial de proyecto con permiso `support:chat`.
- `#STERAK_STOCK` El panel y Salón POS muestran Stock cuando Manage lo habilita para ese negocio. Inventario, proveedores, compras y pagos se guardan en la base del negocio. [Guía](docs/stock-whatsapp-manage.md).

- `#MI_NEGOCIO_SIMPLE` En **Mi negocio** se agrupan los ajustes en **Datos y logos**, **Fotos y GIF**, **Apariencia** y **Pagos y accesos**. La foto de cabecera y el título se eligen por mostrador. Al guardar, se conserva la sección y el mostrador de la carta. En el celular, **Vista previa** alterna entre la carta y el editor. Los accesos a caja, pagos, equipos y facturación conservan sus permisos.
- `#redisenio-interno-pos` Panel lateral, configuración por tareas, grilla única adaptativa y comanda superpuesta de escritorio. Selector local Claro/Oscuro compartido entre pantallas internas. [Guía, mediciones, pruebas y capturas](docs/REDISENO_POS_PC.md).
- `#rendimiento-maqueta` La carta carga el logo y el fondo en WebP liviano, conserva las imágenes originales y usa una versión del logo según el tema. Con un mostrador abierto entra directamente a la carta; con varios permite elegir. El contador y el total del carrito se consultan juntos.
- `#pedidos-online-salon` El Salón recibe y administra los pedidos del celular con aviso visual y sonoro. La pantalla de seguimiento es adaptable y utiliza la animación propia de SterakFood.
- `#reconexion-automatica` Los sincronizadores de Desktop vuelven a consultar después de una interrupción y conservan la última información disponible.
- `#validacion-entrada` Se validan los parámetros de los mostradores, pedidos, cobros y operaciones del POS antes de guardar. Los errores de entrada tienen respuestas controladas.
- `#cobro-cruzado-salon` Las cuentas compartidas de Salón pueden cobrarse completas desde la web cuando la caja de origen está vinculada y tiene **Cobros online** activos.
- `#anulacion-directa-salon` El atajo `//` + Enter en Cantidad y el botón **Anular cuenta** anulan directamente las cuentas abiertas sin cobro ni trámite fiscal. El ticket común impreso permite seguir usando ambos accesos.
- `#anulado-salon-resumen` **Anulado Salón** muestra la cantidad y el importe de las anulaciones debajo de las ventas del día en el panel y en Salón POS.

## Instalación
Configurá las variables de `.env.example` fuera de Git. La [guía de ensayo web y Desktop](docs/ENSAYO_WEB_Y_DESKTOP.md) explica cómo migrar una copia, probar los flujos, compilar por perfil y preparar una entrega para SterakManage.

## Seguridad
Las credenciales de terceros que existían en copias anteriores ya no están incluidas. Es necesario **rotar las claves Green API antiguas**. No incluir ningún `.p12` de ARCA ni bases privadas en Git.

## Estado fiscal
La emisión real está **deshabilitada** por defecto. Las pruebas incluidas son simuladas, no se verificó homologación/producción con ARCA ni la impresión física. DTMaxNet puede continuar como respaldo, evitando uso simultáneo del mismo punto de venta fiscal.


### #SM_ANULACION_ENTRE_CAJAS

Las cuentas abiertas sin cobro de una caja vinculada pueden solicitarse para anulación desde otra caja o la web. La caja titular verifica y registra la anulación en SQLite; Neon confirma el cierre con el mismo identificador, conservando el historial y los importes. Si no responde, la operación permanece pendiente o vence antes de ejecutarse. Requiere la versión compatible de Desktop.


### #SM_HISTORIAL_COBROS

Historial responsive de Salón con selector de fecha, resumen de cobros vigentes, importe de comprobantes ARCA autorizados en producción y cantidad e importe de cuentas anuladas. Los importes fiscales corresponden a la fecha del comprobante y las anuladas se consultan por fecha de anulación; ambos conservan su registro histórico. El detalle de anuladas permite revisar las cuentas del período. Web y Desktop consultan los mismos totales centrales.


### #SM_TAMANO_GRILLA

En Editar mesas se elige el tamaño de cuadros numerados y nombrados por separado. La configuración se guarda en el plano central y se recupera en Desktop, con la copia local disponible sin internet.


### #SM_COBRO_REMOTO_MESA

El POS web puede registrar un cobro completo de una mesa abierta en una caja vinculada con cobros locales. La caja de origen reserva la cuenta exacta en SQLite antes del cobro central y recupera el acuse por ID de operación tras una interrupción. El cobro se registra una sola vez, con su medio elegido; se conserva la anulación auditada de cuentas sin cobrar y la emisión fiscal manual.


### #SM_VALIDAR_MARCAS_ANULACION

Las referencias de cobro y borrador guardadas por el navegador se consultan en el registro real antes de decidir una anulación. Los intentos fallidos sin registro no bloquean una mesa abierta. Los cobros, solicitudes fiscales existentes y comprobantes autorizados conservan su protección. La anulación confirmada limpia las referencias locales de esa cuenta.


### #SM_ANULACION_PENDIENTE_CAJA

Desde la web se puede solicitar la anulación de una cuenta abierta sin cobro aunque la caja titular esté fuera de línea. La grilla muestra la solicitud pendiente, que se puede retirar antes de que la caja la tome y vence a las 24 horas. Al reconectar, la caja verifica el identificador y los consumos locales, así como los cobros y trámites fiscales existentes. Solo una confirmación registrada por la caja libera la mesa y agrega la anulación al historial.


### #SM_CIERRE_WEB_CONTINGENCIA

Desde una sesión POS web, una mesa de una caja desconectada puede cobrarse o anularse de forma inmediata cuando el operador confirma que el contenido coincide, que no se cobró ni se inició factura y que dejó de atenderse en la caja de origen. La operación conserva el ID, el historial y el acuse exacto para Desktop. Los cambios locales incompatibles quedan como conflicto de sincronización y los pagos o trámites fiscales existentes mantienen su protección. El botón Cobrar y facturar registra el cobro una sola vez y prepara un borrador ligado a esa venta para la emisión manual según la configuración fiscal. El gestor permite trabajar también con mesas abiertas en la web, que se sincronizan al Desktop y conservan su ID.


### #SM_GRILLA_ESTABLE

Los cuadros del Salón conservan ancho y altura uniformes dentro de cada grupo. Los tamaños configurados y el ancho disponible definen las columnas; abrir, cobrar, anular, filtrar o recibir cambios de una mesa no recalcula las dimensiones. Los nombres largos admiten hasta dos líneas; la descripción accesible conserva el nombre, código, consumos y estado completo. La vista de plano mantiene las dimensiones configuradas de cada mesa.


### #SM_GRILLA_CUENTAS

Los cuadros numerados y las mesas con nombre comparten el tamaño elegido en Editar mesas y las mismas columnas. El filtro Cuenta muestra únicamente las mesas con nombre. Los nombres conservan su acento visual, código e identificación operativa; el nombre completo y los detalles se consultan al abrir la cuenta o en su descripción accesible. Las configuraciones previas con dos tamaños usan el de las mesas numeradas.

### #SF_IDENTIDAD_ORIGINAL

Se recuperan los logos originales de SterakFood para los temas claro y oscuro, la portada predeterminada del mostrador principal y la identidad propia de la plantilla y de Desktop. Cada negocio conserva sus im?genes personalizadas.
