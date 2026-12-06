# Sterak UI para Buffet Club San Martín

Rama local `feature/sterak-ui-redesign`. Punto de restauración `5a60c87`. La revisión utiliza perfiles SQLite aislados y datos de ensayo.

## Auditoría de referencia

- Django renderiza las vistas en servidor. Desktop levanta el mismo proyecto en Windows con SQLite, WebView2, recursos locales y la cola de impresión existente. Render usa el proceso Gunicorn y PostgreSQL para el estado central.
- El repositorio ya ofrecía Oscuro clásico, Oscuro azulado, Crema, Blanco, Verde bosque, Borgoña y Salvia claro. Los cuatro primeros son los originales. Se preservaron los siete valores del modelo y las preferencias registradas.
- El CSS histórico tenía aproximadamente 553 KiB y el JavaScript compartido, 441 KiB sin comprimir. El bundle público anterior excluía el bloque de Salón y conservaba otros módulos compartidos. `generar_bundle_publico.py` sigue siendo la fuente de compilación de ese bundle.
- Se detectaron un SweetAlert2 servido por CDN, una fuente remota y un sonido externo en Dashboard. Los tres recursos se resuelven localmente. El logo de la vista previa de Mi negocio podía desbordar y los inicializadores de instalación e impresoras asumían controles ausentes.
- El respaldo de mesas, la integración de catálogos, la cola de operaciones y el ciclo de pagos tienen contratos diferentes. Se auditó el código y se verificaron las pruebas en SQLite. La auditoría de esta rama no solicitó credenciales ni accesos de escritura al servicio central.

## Diseño y estructura

`frontend/design-system` contiene tokens, componentes, reglas de módulos y distribuciones de carta. `frontend/compilar.mjs` genera el CSS minificado, selecciona iconos del paquete Lucide, copia las fuentes y sus licencias y prepara el timbre local. Django consume los estáticos compilados desde `marca/static/sterak-ui`, incluso fuera de línea. Los controles históricos mantienen sus nombres, IDs y contratos durante la transición.

Se evaluaron Tailwind, Flowbite, Preline y daisyUI para componentes. CSS nativo y los controles de Django evitan migrar plantillas existentes a otra biblioteca. Se prefirieron diálogos nativos, desplazamiento del navegador, CSS Grid e IntersectionObserver para los componentes nuevos. Los medidores nativos del Dashboard muestran el agregado real por medio de pago con su importe. Esta vista no requiere Canvas ni redescargar un motor de gráficos. Los editores mantienen la lógica propia de precios, búsqueda y guardado.

- `MarcaNegocio.apariencia_ui` agrega preferencias por módulo. El catálogo v1 permite descargar el campo opcional en versiones actualizadas de Desktop. Los clientes anteriores siguen ignorando los campos que desconocen.
- Salón POS y Caja Foodtruck comparten el tema de caja. Administración, operación, carta del Buffet y carta del Foodtruck pueden elegir su propio tema y densidad.
- Las cinco distribuciones nuevas usan el mismo HTML y los endpoints de carrito actuales. Bento y Editorial aprovechan los productos ya marcados para destacar en promociones.
- Las fotos principales y el GIF se conservan como originales. `frontend/generar_derivadas.py` crea copias WebP y una versión liviana de la animación para seguimiento. El escudo que se muestra viene de Mi negocio.

### Agregar un tema

1. Registrar la opción en `TEMAS_NUEVOS` de `marca/sterak_ui.py`. Agregarlo a `CLAROS` si corresponde.
2. Definir los valores en `frontend/design-system/tokens.css` bajo `[data-sf-ui-tema="identificador"]`. Verificar la vista previa, el contraste, la compra y los controles de caja.
3. Compilar y ejecutar las pruebas de preferencias y de carta en varios anchos. Conservar los identificadores de temas existentes.

### Agregar un componente

Crear el marcado Django compartido en `marca/templates/sterak_ui` o junto al módulo que lo consume. Usar nombres, roles y etiquetas accesibles. Reutilizar los valores de superficie, densidad, texto, borde y foco. Añadir comportamiento JavaScript solo en rutas que tengan el componente y preservar el respaldo de navegación sin scripts cuando sea posible.

## Comprobantes y contingencia

Desde Ticket de una mesa, Cuentas corrientes o Modo contingencia se puede revisar una cuenta, copiarla, preparar el enlace de WhatsApp o guardar PDF y PNG. En dispositivos compatibles aparece Compartir. Click to Chat abre una conversación con texto preparado y el operador confirma el destinatario. Los archivos se descargan o comparten de forma explícita.

El usuario propietario configura los números en Mi negocio. Se reutiliza el teléfono guardado en la cuenta corriente. El sistema valida números internacionales, incluye el escudo configurado y marca las cuentas como comprobantes comerciales no fiscales. La vista previa está vinculada al contenido y a la sesión. Si se modifica el saldo, se exige volver a revisar.

La auditoría de comprobantes guarda el tipo de acción y una huella del número cuando se prepara un enlace. No guarda el mensaje ni el número completo. El estado del enlace o del selector de archivos no confirma la entrega de un mensaje. ReportLab genera el PDF y Pillow el PNG. [Click to Chat](https://faq.whatsapp.com/5913398998672934/) · [Web Share API](https://web.dev/articles/web-share)

### Fuentes del modo contingencia

| Información | Fuente | Alcance |
| --- | --- | --- |
| Mesas del Salón web | Snapshot central versionado | Último estado registrado en el servicio |
| Mesas de Desktop | Copia local o espejo publicado por terminal | Muestra la fecha de la copia y requiere revisión |
| Cuentas web | Cuenta corriente y movimientos persistidos | Saldo según los movimientos de esa cuenta |
| Cuentas de Desktop | Eventos confirmados de la cola de operaciones | Copia por terminal. Puede faltar actividad pendiente, ajustes o eliminaciones posteriores |
| Sincronización y respaldo | Confirmaciones, checkpoint y snapshot de mesas | Indicadores con fecha. Un respaldo de mesas no equivale a un respaldo completo de la base |

La pantalla de contingencia consulta estados existentes. El programa mantiene sus reglas de cobro, impresión y emisión fiscal. La cola sigue desactivada hasta habilitarla mediante el mecanismo existente. Si está activa, revisa envíos cada 20 segundos y mantiene la reconciliación y la espera tras errores en 120 segundos. El receptor conserva los mismos identificadores, acuses y validaciones. La recuperación de operaciones aún no recibidas requiere que la terminal vuelva a conectarse.

## Compilación y validación

Desde el checkout de la rama, en un entorno de prueba con SQLite y sin `DATABASE_URL` de producción:

```powershell
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python generar_bundle_publico.py
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py collectstatic --noinput
npm --prefix frontend exec -- playwright install firefox webkit
```

La regeneración de las fotos es independiente. Ejecutar `python frontend/generar_derivadas.py` solo cuando se actualicen las fuentes de repositorio. Versionar los archivos generados con el código.

Para pruebas de navegador, iniciar el servidor de demostración en una carpeta de prueba vacía. El script sirve solo 127.0.0.1 y escribe la URL y una sesión temporal dentro de la carpeta del perfil. Usar el escudo local existente con `STERAK_QA_ESCUDO`.

```powershell
python frontend/pruebas/servidor.py RUTA_DE_PERFIL_AISLADO web
node frontend/pruebas/visual.mjs RUTA_DE_PERFIL_AISLADO/conexion.json CARPETA_CAPTURAS chromium
node frontend/pruebas/e2e.mjs RUTA_DE_PERFIL_AISLADO/conexion.json CARPETA_PRUEBAS chromium web
```

Cambiar el modo del servidor a `desktop` para los flujos locales. Los parámetros de motor aceptan `chromium`, `firefox` y `webkit`. Para ver los cambios respecto de la referencia, ejecutar `git diff --name-status 5a60c87..HEAD`.

`frontend/pruebas/temas.mjs` comprueba las 60 combinaciones por medio del formulario y la carta. Para repetir Lighthouse con la compresión que usa el alojamiento, iniciar los dos perfiles con `STERAK_QA_COMPRIMIR=1`. Usar el mismo motor, datos y perfil móvil simulado para comparar.

| Lighthouse local, carta móvil | Referencia | Renovado |
| --- | ---: | ---: |
| Rendimiento | 64 | 92 |
| Accesibilidad | 95 | 100 |
| Transferencia estimada | 2,89 MB | 0,50 MB |
| LCP simulado | 15,20 s | 3,12 s |
| CLS | 0,000 | 0,00008 |

Las mediciones pertenecen a perfiles de laboratorio con compresión de estáticos. El LCP simulado quedó por encima del objetivo orientativo de 2,5 segundos. No se midió INP de usuarios reales. Los navegadores de ensayo bloquearon conexiones externas durante las operaciones offline y evitaron enviar mensajes de WhatsApp.

## Render y Neon

Con aprobación, probar primero el commit y las dos migraciones aditivas sobre un entorno aislado con PostgreSQL. Verificar los flujos de sincronización con una terminal descartable, incluida reconexión y rechazo de estados antiguos. El script de compilación instala las dependencias, ejecuta los gates Django en entorno limpio y reúne los estáticos precompilados antes de las migraciones. Render utiliza el proceso existente. Node es una dependencia de desarrollo.

Antes de incorporar el commit a `main`, registrar el despliegue que sirve como punto de restauración y confirmar el respaldo con la política del servicio. Al autorizar la publicación, verificar estado Live del commit exacto, la carta en ambos mostradores, los permisos y la conexión de una terminal de prueba. Los cambios de configuración se validan en el entorno aislado.

Para restaurar, volver al artefacto estable `5a60c87` en Render o revertir los commits de la rama aprobada. Mantener las columnas y tablas aditivas para preservar preferencias nuevas y auditoría. En Desktop, conservar los directorios de datos y reinstalar el programa estable tras confirmar la compatibilidad con el respaldo local. Evitar una reversión de base asociada a un cambio visual.

## Instalador y actualizador de Windows

Preparar una copia nueva del payload que incluya `app` desde el commit aprobado y el runtime de Windows compatible. Instalar `requirements-desktop-windows.txt` en ese runtime y verificar que sus módulos puedan importarse. No incorporar bases de datos, perfiles de WebView2, archivos de entorno ni credenciales.

Usar los scripts de Inno Setup de `instalador/windows` del checkout de trabajo principal. El paquete Principal conserva `buffet-club-san-martin`; el del Foodtruck conserva `buffet-club-san-martin-foodtruck`. Compilar el Principal con `-MesasCompartidas` y el Foodtruck con `-FoodtruckOffline`, usando nombre comercial, escudo existente y el mismo número de versión. Empaquetar ambos con `buffet-instalador-general.iss`. Verificar producto, versión e icono de los tres ejecutables.

La actualización usa los mismos identificadores de instalación y comprueba la base local antes del primer arranque. Probar una instalación inicial y una actualización de cada perfil sobre una copia separada de la anterior. Validar WebView2, arranque offline, PDF, PNG, teclado, guardado del catálogo y escala de Windows en las máquinas de ensayo antes de entregar el archivo.
