# Auditoría técnica de SisteMaSM

## Resumen ejecutivo

El punto de partida fue el commit `7c497f5` de SisteMaSM, con carta y panel funcionando, Sterak UI compartido y comprobantes digitales ya integrados. La candidata agrega una PWA de propietarios en `/gestion/` dentro del backend y la base compartidos. Incluye acceso individual, consultas móviles basadas en registros centrales, revocación de sesiones, contingencia y avisos configurables.

## Estado inicial y candidato

La versión inicial tenía un manifest con alcance raíz y un Service Worker que no interceptaba solicitudes. La candidata define dos identidades, usa el escudo de la instalación y ofrece un fallback de reconexión. El almacenamiento del Service Worker se limita a archivos estáticos públicos con huella. Las páginas privadas se consultan por red y se sirven con `no-store`.

SM Gestión comparte la autenticación de propietario con Mi negocio. Añade sesiones revocables y guarda preferencias push por dispositivo. El PIN de caja no concede acceso administrativo. Se conserva la separación entre SQLite offline y PostgreSQL central.

## Implementación y simplificación

- Se sustituyó el manifest estático duplicado por el generador que alimenta la ruta pública anterior y el nuevo acceso.
- Se eliminaron el CSS y JavaScript de la maqueta de menú sustituida y un volcado de estadísticas de Git. Se verificaron las referencias antes de retirar esos archivos.
- Se consolidó la consulta de ventas registradas de la jornada y se reutilizó la lectura de contingencia.
- Se reutilizaron el diálogo y los generadores de comprobantes comerciales. Los pedidos, tickets y movimientos existentes conservan su fuente.
- Se añadió un script de huellas para los estáticos y se reincorporaron las fuentes de los instaladores Windows del Buffet.
- Se añadió una dependencia de ejecución, `pywebpush==2.5.0`. Las herramientas de diagnóstico se ejecutaron fuera del entorno de producción. Las rutas, migraciones históricas e identificadores requeridos por instalaciones anteriores se preservaron.

## Seguridad y privacidad

La configuración push valida proveedores compatibles, HTTPS y claves de suscripción. El transporte evita redirecciones y no envía información de clientes, datos financieros ni datos fiscales. El aviso se encola a partir de un pedido válido registrado o un cierre central confirmado. El envío es opcional y requiere VAPID y un proceso de despacho.

El análisis de dependencias resolvió 33 paquetes Python sin avisos de pip-audit en esa ejecución. npm audit reportó cero vulnerabilidades en el árbol analizado. Gitleaks marcó claves de nombres para almacenamiento local y un valor de ejemplo de la bóveda, que se documenta como ejemplo. En Bandit no se detectaron alertas altas. El reporte inicial tuvo 12 medias y 61 bajas. Los hallazgos medios se concentraron en SQL dinámico del importador histórico y uso de XML en fixtures. Ese importador se mantiene con controles y revisión separada. El recuento describe detecciones estáticas, no explotabilidad.

La revisión redactada de 308 commits encontró 20 coincidencias históricas del detector de claves genéricas, entre ellas entradas en versiones anteriores de la integración de WhatsApp. Su vigencia no pudo comprobarse. En la aceptación del release, verificá esas credenciales con el proveedor y rotá las que sigan vigentes. El informe conserva solo el recuento y los tipos de coincidencia.

## Validación funcional y visual

Los comandos de Django y el empaquetado se ejecutaron sobre ejemplares aislados. La validación en Chromium usó perfiles emulados de iPhone y Android y cubrió acceso, navegación, mesa, comprobante, cuentas, pérdida de conexión, recuperación y cierre de sesión. WebKit emulado verificó manifest, acceso e inicio de mesas. Axe no reportó infracciones en la portada de Gestión revisada y se verificaron anchos de 390 y 412 píxeles sin desborde.

![Pantalla de Gestión, datos ficticios](capturas/gestion-inicio.png)

![Comprobante reutilizado dentro de la aplicación privada](capturas/gestion-comprobante.png)

## Medidas comparativas

La base y la candidata se midieron con los mismos datos de ensayo y pantallas de 390 píxeles. El navegador visitó antes la portada. Se informa transferencia de esa secuencia y no el costo de una primera visita fría. Los tiempos de LCP son observaciones locales individuales.

| Pantalla | Transferencia base | Transferencia candidata | LCP base y candidato |
| --- | --- | --- | --- |
| Carta Buffet | 1.279.584 bytes | 191.981 bytes | 212 y 208 ms |
| Dashboard | 1.396.329 bytes | 153.074 bytes | 216 y 176 ms |
| Salón | 1.396.612 bytes | 153.817 bytes | 152 y 112 ms |
| Mi negocio | 1.618.046 bytes | 345.853 bytes | 132 y 100 ms |

Se capturaron 40 vistas en cada recorrido visual automático. Lighthouse dio 66/100 de rendimiento y 100/100 de accesibilidad en la carta local de la candidata. La base ejecutó 469 pruebas Django, con 3 omisiones. La candidata ejecutó 476 casos en SQLite y 476 en PostgreSQL de laboratorio, con 473 aprobados y 3 omitidos en cada ejecución. Se corrigieron dos fixtures Desktop para mantener el aislamiento al ejecutar en PostgreSQL.

El cuerpo de `buffet.css` (579.509 bytes), `buffet.js` (467.031 bytes) y `buffet_publico.js` (312.633 bytes) se mantuvo. Los archivos fuente nuevos de Gestión se cargan en su propio acceso. El cambio principal de transferencia observado proviene de reutilizar activos versionados entre visitas.

## Paquete Windows

Se compiló localmente el instalador general de ensayo 1.1.1 desde `e3e0736`, con perfiles para Salón y Foodtruck. El ejecutable pesa 156.756.776 bytes y tiene SHA-256 `2fd606fca1a4be9164b9903e14bc6ba61b32dbd9cd30055fe5d6a90737d57b53`. El runtime inicializó perfiles aislados y sirvió las pantallas locales de caja. El ensayo se hizo sobre el payload. Sigue pendiente la prueba de instalación nueva y actualización en una computadora de aceptación.

## Límites de verificación

Quedan para la prueba de aceptación la instalación real en iOS y Android, la recepción de Web Push en los teléfonos, las impresoras físicas y ARCA con un entorno autorizado. Passkeys se evaluó como opción futura y la autenticación sigue siendo Django individual. Los fallos y estados de hardware solo deben notificarse cuando exista una señal fiable. La copia de mesas en el panel corresponde al último estado recibido y no equivale a un backup completo.

El alcance de refactorización se concentró en la PWA, navegación, consulta de datos compartida, recursos repetidos y el empaquetado de Desktop. Los nombres internos de protocolos e instalaciones históricas deben migrarse mediante una actualización compatible. Las mediciones de laboratorio varían según el navegador, el equipo y la caché, y no representan tiempos de producción.

## Publicación y continuidad

La rama `desarrollo/sm-gestion-entrega-final` queda lista para revisión. Para publicar, ejecute la lista de aceptación de los servicios y luego el procedimiento de Render y Neon. Los binarios de ensayo son locales. El rollback del código y la restauración de datos se verifican por separado.
