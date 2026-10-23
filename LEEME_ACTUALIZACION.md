# San Martín v159 — Un solo Salón, una sola pestaña

Base: proyecto consolidado v158. Corrección de navegación solicitada.

## Cambios
- Restaurado el desplegable **Herramientas** en el Salón POS con Mozos, Cambiar precios, Menú, Agregar producto, Importar códigos, Impresoras y Preparación fiscal.
- Mozos, Cambiar precios e Importar códigos abren los editores existentes como ventana *dentro del Salón*.
- Menú, Agregar producto, Cuentas e Impresoras se abren en **la misma pestaña** del navegador.
- Desde el panel de Cuentas existe el botón **Ir a Mesas**. El formulario de producto ahora vuelve a la pestaña Menú al salir.
- Se mantiene el inicio directamente en Mesas mediante el acceso de escritorio.
- Un único `pedidos/static/css/estilos.css`; sin cambios de base de datos, cobros, deudores ni ticketera.

## Para instalar
1. **No reemplaces tu carpeta de producción completa sin hacer copia.**
2. Guardá una copia de `SisteMaSM` y descomprimí este ZIP en otra carpeta.
3. Sustituí solamente estos archivos de tu proyecto por los del ZIP:
   - `pedidos/templates/pedidos/salon.html`
   - `pedidos/templates/pedidos/panel.html`
   - `pedidos/templates/pedidos/formulario_producto.html`
   - `pedidos/templates/pedidos/base.html`
4. La versión nueva aparecerá en el acceso del escritorio **solo después de publicar y desplegar esos archivos en Render**. Hasta entonces, podés comprobar la plantilla en una instancia de prueba, sin utilizar ventas reales.
5. No se requieren nuevas migraciones para esta corrección. Conservá la v158/v157 y los datos privados como respaldo.

## Advertencias
- Abrir Cuentas y el Menú en la misma pestaña evita ventanas nuevas, pero no es una ventana flotante. El botón Ir a Mesas devuelve al salón.
- No se tocaron rutinas de impresión, cobro, estados de mesas ni QR. Probá navegación y vuelta a Mesas fuera del servicio antes del despliegue.
