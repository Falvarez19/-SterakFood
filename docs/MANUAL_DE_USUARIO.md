# Manual integral de Buffet Club San Martín

## 1. Instalación desde cero

Prepará Windows x64, Git, Python 3.13 y un navegador compatible. Para Desktop instalá WebView2 y el driver de las impresoras del local. Si solo vas a operar una caja, usá el instalador aprobado y seguí el capítulo 3. El entorno de desarrollo se configura por separado.

1. Cloná SisteMaSM desde GitHub. Entrá a la carpeta y elegí la rama de ensayo.
2. Creá el entorno virtual. Instalá Python desde `requirements.txt` y los recursos frontend con npm.
3. Configurá una `SECRET_KEY` de ensayo y dejá `DATABASE_URL` sin definir para SQLite. Para PostgreSQL usá la conexión SSL de una rama aislada de Neon.
4. Ejecutá las migraciones, compilá el frontend y recolectá los archivos estáticos.
5. Creá una cuenta por propietario. El PIN operativo es distinto y se configura en `PANEL_PIN`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:DEBUG = 'True'
$env:STERAK_PRODUCTION = '0'
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe frontend/versionar_estaticos.py
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Verificá que abre la carta en `http://127.0.0.1:8000/`. Para probar sin datos operativos, ejecutá el servidor reproducible de ensayo desde la raíz del repositorio.

```powershell
.\.venv\Scripts\python.exe frontend/pruebas/servidor.py C:\QA\BuffetSM
```

Abrí la dirección local que indica el archivo `conexion.json`. Ese archivo contiene una sesión de demostración y debe quedar en la carpeta de ensayo.

## 2. Publicación en Render y Neon

En GitHub revisá el commit candidato y las migraciones. En Neon, confirmá una rama aislada y obtené su conexión. En Render, configurá el servicio de ensayo con esa conexión, un secreto propio, los hosts admitidos y los orígenes HTTPS. El build instala requisitos, migra y recolecta estáticos. El inicio usa `gunicorn PedidosSM.wsgi:application`.

En el servicio destinado al dominio, completá los registros de DNS que indique Render y esperá la verificación HTTPS. La publicación de producción se realiza después de aprobar el candidato. En **Events**, confirmá el estado Live y verificá la carta, `/gestion/` y los iconos. Si el deploy falla, leé los logs antes de reintentar. El rollback del servicio se decide por separado de una restauración en Neon.

## 3. Programa de escritorio

1. Ejecutá el instalador general aprobado. Elegí **PC principal del Buffet** para mesas y Salón, o **Notebook del Foodtruck** para venta directa y la USB propia.
2. Al estrenar el perfil, guardá el PIN inicial que muestra el programa. En Desktop entrá con el PIN POS.
3. En la web, con tu cuenta de propietario, abrí **Mi negocio → Vincular computadora** y generá un código temporal. En Desktop usá **Vincular con código**, la URL del negocio y ese código.
4. Confirmá recepción de productos, enlace y estado de la caja. Una segunda computadora usa su propio código y configuración.
5. Con pérdida de Internet, continuá según el perfil SQLite local. Verificá pendientes antes de repetir una venta o un envío.

Para actualizar una caja, cerrá Desktop y respaldá su perfil completo. Instalá la versión aprobada en el mismo lugar. La primera apertura aplica migraciones locales y prepara estáticos. Mantené la ubicación original, la clave local, el archivo de configuración y la vinculación. El instalador y la PWA de propietarios tienen flujos independientes.

Para construir la versión, prepará un payload limpio con `app/` y un Python x64 empaquetado bajo `runtime/`. Desde Windows usá los scripts de `instalador/windows/` con Inno Setup. El procedimiento reproducible, los identificadores de cada perfil y los pasos de actualización están en `docs/ESCRITORIO.md`.

## 4. Impresoras

En Windows, comprobá que la USB o la impresora de red figure en **Impresoras y escáneres**. Las impresoras Wi-Fi necesitan conectividad con la notebook y un driver funcional. En **Herramientas → Impresoras**, asigná las colas a Caja, Cocina y Barra. Seleccioná la USB del Foodtruck desde su notebook.

Imprimí un comprobante no fiscal de prueba y verificá ancho, corte y destino. Para una comanda, revisá el destino asignado y el estado de la cola. La facturación ARCA usa sus propias autorizaciones y certificados. Si la impresora queda sin papel o sin conexión, revisá la cola antes de repetir el ticket. Podés generar el comprobante comercial por WhatsApp cuando el equipo tenga acceso a los datos.

![Configuración de impresoras del entorno de ensayo](capturas/impresoras.png)

## 5. Uso diario

- **Entrar y elegir tarea.** El PIN abre Salón y la operación del POS. La cuenta de propietario abre Mi negocio y Gestión. En el panel se accede a pedidos, mostradores, menú y cuentas.
- **Abrir mesa.** En Salón, elegí la mesa o presioná Enter para ir a **Mesa rápida**, escribí el número y presioná Enter de nuevo. Elegí el mozo cuando corresponda. Cargá productos, cantidades y modificadores.
- **Imprimir o cobrar.** En Cantidad, `..` abre Ticket, `//` abre Cobrar, `**` permite la opción fiscal manual y `F2` abre Dividir cuando el flujo lo admite. Revisá el importe, el medio de pago y la mesa antes de confirmar.
- **Cancelar o cerrar.** Usá la acción correspondiente dentro de la mesa. Revisá consumos y pagos parciales antes de confirmar. Si un cierre queda pendiente de sincronización, esperá el resultado antes de repetirlo.
- **Mostradores.** En Salón, **Para llevar** reúne los retiros del local. En Foodtruck, creá una venta directa o consultá los pedidos online. El Foodtruck usa pedidos numerados, retiro y su propia impresora.
- **Catálogo.** **Menú y precios** permite editar productos y valores. **Agregar producto** registra un artículo. Revisá categoría, disponibilidad, variantes y mostrador antes de guardar.
- **Cuentas.** Buscá al cliente para ver saldo y movimientos. En el POS registrá el pago en la cuenta correcta. En Gestión podés consultar y compartir el comprobante.
- **Ventas y herramientas.** **Historial** muestra cobros registrados. **Limpiar semana** pide **¿Seguro?** y archiva los cobros del Salón. Los cierres, cobros y emisiones fiscales se confirman solo después de conciliar los importes.

![Salón POS, grilla de mesas en ensayo](capturas/salon.png)

![Caja del Foodtruck en ensayo](capturas/foodtruck.png)

## 6. Personalización

Abrí **Mi negocio** como propietario. En **Logos**, subí el escudo principal y la alternativa para fondos claros si corresponde. En **Multimedia**, cambiá fondo de carta o GIF de portada. En **Apariencia**, elegí Carta Buffet, Carta Foodtruck, Salón POS, Operación o Administración. Modificá tema y densidad y compará la vista previa antes de guardar.

En las cartas podés elegir Lista compacta, Cuadrícula, Bento Grid, Editorial y Carta tradicional. El estilo base mantiene los diseños Cuadrícula moderna, Creativo, Vidrio y luz y Carta elegante. En la misma pestaña están la tipografía, la forma de las tarjetas y los botones. Los temas incluyen Oscuro clásico, Oscuro azulado, Crema, Blanco, Verde bosque, Borgoña, Salvia claro, Premium Glow, Minimalist Premium, Modern Delivery, Dark Luxury y Editorial Gastronómico.

**Restaurar opciones de apariencia** vuelve a las preferencias predeterminadas. Los cambios se publican al pulsar **Guardar cambios**. Si Desktop está vinculado, guarda desde la web y espera la sincronización.

![La configuración de Mi negocio con la vista previa](capturas/mi-negocio.png)

## 7. WhatsApp y comprobantes

1. En **Configuración de WhatsApp**, agregá los números del negocio y los destinatarios frecuentes. En Cuentas, guarda el teléfono del cliente cuando corresponda.
2. Desde una mesa, una cuenta corriente o un pago registrado, tocá **Ver o compartir comprobante**. Elegí detalle, saldo o período según el origen.
3. Revisá la vista previa y el destinatario. Elegí texto, PDF o PNG. En el teléfono, **Compartir archivo** abre el selector si el dispositivo lo admite. De otra forma, guarda el archivo y adjuntalo desde WhatsApp.
4. El enlace de WhatsApp abre el borrador. Confirmá el envío allí. Los comprobantes comerciales ayudan a comunicar la cuenta. La factura fiscal se genera mediante el flujo autorizado con ARCA.

![Comprobante de mesa generado en ensayo](capturas/gestion-comprobante.png)

## 8. Instalar Gestión en iPhone y iPad

1. En Safari abrí la URL HTTPS de la aplicación, terminada en `/gestion/`. Abrí **Compartir → Agregar a pantalla de inicio**.
2. Tocá el icono con el escudo del Club. Ingresá con tu cuenta individual. El PIN de Salón no abre la app privada.
3. En **Inicio** revisá estado de negocio. Usá **Mesas**, **Caja** o **Cuentas** en la barra inferior. En **Más** abrí Contingencia o Dispositivos.
4. Para recibir avisos, en un iPhone o iPad compatible desde iOS/iPadOS 16.4, usá la app instalada y tocá **Activar o actualizar** en Notificaciones. El servidor debe tener Web Push configurado.
5. Cerrá sesión desde **Más**. Si aparece una actualización, terminá la consulta o el comprobante y tocá **Actualizar y recargar**.

![Acceso de propietario en viewport móvil emulado](capturas/gestion-acceso.png)

## 9. Instalar Gestión en Android

1. Abrí la misma URL HTTPS en Chrome o un navegador compatible. Tocá **Instalar aplicación** o **Agregar a pantalla de inicio** en su menú.
2. Entrá desde el icono. Cada propietario, incluido el socio, usa su propia cuenta.
3. Para habilitar avisos elegí eventos en **Más → Dispositivos y notificaciones** y aceptá el permiso. Para revocar otro acceso abrí las sesiones de tu cuenta y tocá **Revocar**. Para retirar el icono usá el menú de aplicaciones del sistema.

![Inicio de SM Gestión con datos ficticios](capturas/gestion-inicio.png)

## 10. Contingencia

| Situación | Acción |
| --- | --- |
| Corte de luz, PC rota o Internet local caído | Abrí Gestión con datos móviles. Consultá mesas, cuentas y última recepción. |
| Impresora rota o sin papel | Prepará la cuenta digital en Gestión o Desktop y compartila por WhatsApp. |
| Render o Neon no responde | Consultá el estado del servicio con el responsable. Desktop puede usar el perfil local. |
| Sin enlace o copias atrasadas | Revisá la fecha de la copia y conciliá pendientes antes de repetir operaciones. |
| Falla de respaldo | Verificá el respaldo disponible y probá la restauración en una estación separada. |

Gestión solo consulta lo recibido por el servidor. Los movimientos que quedaron en una caja desconectada pueden faltar. Una vez restablecido el enlace, revisá el indicador y concilia las operaciones registradas en cada entorno.

## 11. Actualizar y restaurar

1. Verificá el commit y la versión instalada. Hacé una copia consistente del perfil de cada caja y verificá el punto de restauración central.
2. Ejecutá `git fetch` en el clon de preparación. Revisá el commit candidato y aplicá el cambio en una rama de trabajo.
3. Instalá dependencias, compilá el frontend, actualizá huellas, verificá migraciones y ejecutá las pruebas en una base aislada.
4. Después de aprobar, publica el commit en Render y verifica Live. Generá el instalador y probá el actualizador en un perfil de ensayo antes de pasar a las cajas.
5. Probá enlace, cola de impresión, PWA, sesiones y comprobantes. Revisá los estados antes de operar con clientes.
6. Si aparece una regresión, separá el rollback del código de la restauración de datos. No reemplaces una base con ventas posteriores a la copia sin un plan de conciliación.
