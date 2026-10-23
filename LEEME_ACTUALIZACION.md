# San Martín v161 — Guardar sin salir de la pantalla

**Partimos del proyecto consolidado v160.** Esta versión conserva todos los archivos originales de Django, Salón POS, ticketera, menú QR y cuentas corrientes. No incorpora migraciones ni nuevos CSS.

## Cambios

- **Mozos:** Agregar y eliminar usa AJAX; actualiza la lista y el selector de mozos del Salón sin `location.reload()` ni cerrar Herramientas. Confirma éxito o error con mensaje pequeño.
- **Menú web:** Editar un producto mantiene abierta la ventana. Tras guardar, se actualiza solo la lista de productos desde el servidor, conservando la pestaña, búsqueda, filtros y posición de desplazamiento.
- **Agregar producto desde Panel > Menú:** Reutiliza la ventana del editor, permite guardar varios productos seguidos, sin salir de Menú.
- **Agregar producto desde Salón > Herramientas:** Abre el formulario sobre las mesas (ventana interna). Después de guardar permanece ahí para cargar otro producto; se actualiza la lista de productos para nuevos consumos. Cancelar cierra la ventana y vuelve a la mesa.
- **Precios del Salón:** El editor rápido de precios ya guardaba sin recargar; se conserva.
- **Un único CSS:** `pedidos/static/css/estilos.css`.

## Archivos actualizados (comparado con v160)

- `pedidos/views.py`
- `pedidos/static/script/script.js`
- `pedidos/static/css/estilos.css`
- `pedidos/templates/pedidos/panel.html`
- `pedidos/templates/pedidos/salon.html`
- `pedidos/templates/pedidos/formulario_producto.html`
- `pedidos/templates/pedidos/base.html` (versión de caché de CSS/JS)

## Aplicación segura

1. **NO hagas push durante el servicio**. Guardá una copia del proyecto actual y respaldo de PostgreSQL antes del despliegue.
2. Descomprimí en una carpeta separada y, si ya tenés v160, copiá los siete archivos listados encima a las mismas rutas.
3. No reemplaces `datos_locales`, `.env`, SQLite, imágenes, configuración de impresoras ni `ticketera.py` funcional.
4. En Render, estos cambios no se verán hasta que publiques el código actualizado. **No se necesita migración**.
5. Una vez publicado, abrí `Menú` y probá alta/edición de **un producto de prueba**, alta/baja de **un mozo de prueba** y comprobá que continúen abiertos los cuadros. Actualizá con Ctrl+F5 si aparece JavaScript viejo.
6. Comprobá la ticketera y el menú QR por separado antes de atender pedidos reales.

## Verificaciones y límites

- Código Python compilado y JS validado con `node --check`.
- No se ejecutaron Django, una base de datos real ni el navegador del buffet en este entorno. Falta prueba funcional en staging/Render y prueba de impresión física.
- La UI conserva mensajes de error y el formulario si falla la conexión. Tras un POST aceptado pero un error de refresco visual, informa que el producto **sí quedó guardado**, para no duplicarlo.
- No se tocan los registros de ventas, cuentas de deudores, impresoras o lógica del cobro.
