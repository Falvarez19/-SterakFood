# San Martín v158 — Herramientas centralizadas y acceso directo a Mesas

## Cambios de esta versión

- Salón POS: deja únicamente **Mesas**, **Ventas**, **Cuentas** y un botón **⚙ Herramientas** (en otra pestaña, sin perder la mesa actual).
- Panel: una única pestaña **⚙ Herramientas** reúne edición de precios del Salón, mozos, importación de códigos, impresoras, menú web, preparación fiscal, configuración y operaciones administrativas.
- Las ventanas originales de mozos, precios e importar fueron trasladadas al panel **sin duplicar su código ni inventar un segundo editor**. Se reutilizan las rutas y funciones AJAX ya existentes.
- Para conservar vínculos previos, el identificador interno `tab-config` se mantiene, pero ahora se llama Herramientas.
- Ícono Windows: abre `https://buffetclubsm.com.ar/salon/#grilla-mesas`, mostrando directamente las mesas. Se mantiene la ticketera original del usuario.
- Continúa habiendo un solo CSS principal: `pedidos/static/css/estilos.css`.

## Instalación segura

1. Conservá una copia de la carpeta actual y de las bases de datos. Abrí este ZIP **en una carpeta diferente**.
2. Compará e integrá los archivos del ZIP. **No reemplaces** `.env`, `datos_locales`, archivos SQLite, claves de impresora ni los datos de la ticketera funcional. Este ZIP no los incluye.
3. **No uses el proyecto de prueba sobre la caja de producción durante atención**. Los cambios visuales se verán en `buffetclubsm.com.ar` solamente luego de publicar el código en Render.
4. Para actualizar el acceso directo de la PC, desde la carpeta principal con `iniciar_ticketera.bat` y `ticketera.py` originales, ejecutá `INSTALAR_ACCESO_AUTOMATICO.bat` una sola vez. El ícono ya abría `/salon/` en v157; ahora apunta además a `#grilla-mesas`.
5. Antes de subir a Render, comprobá que todas las migraciones de la v157 (incluidas 0022 y 0023) coincidan con tu despliegue actual. No creamos migraciones nuevas en esta versión.

## Pruebas pendientes antes de publicar

- Panel → Herramientas → Mozos, Importar y Precios (guardar y validar con datos de prueba).
- Configurar impresoras (comprobar qué versión de ticketera Windows está corriendo antes de activar sincronización).
- Ingreso por PIN → Mesas; Salón → Herramientas abre otra pestaña; volver a Mesas sin perder trabajo.
- Cobros y ticketera sobre entorno de pruebas; no imprimir comandas reales ni reiniciar historia durante el servicio.

No se modificaron las reglas de venta, deudores, modelos, migraciones, APIs, la lógica de impresión ni el menú QR. El sistema **todavía no ofrece modo offline automático** y la emisión ARCA sigue en preparación.
