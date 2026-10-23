# San Martín v163 — Cuentas sin recargar

Basado en el proyecto completo v162. **No se ha publicado en Render.**

## Cambios

- En Cuentas, cada cliente con deuda tiene **Limpiar deuda**. Al confirmar un cobro real, el servidor calcula el saldo exacto y crea **un solo movimiento de pago** que deja la cuenta en cero.
- No borra historial, clientes, comprobantes de cuenta corriente ni movimientos anteriores.
- Crear cuenta, agregar movimientos, eliminar movimientos y eliminar cuenta se procesan mediante AJAX. Se actualiza solo la ficha y los totales, sin recargar el navegador ni cerrar los demás desplegables.
- La búsqueda y el filtro por estado se conservan durante estas operaciones. El formulario de nueva cuenta permanece abierto.
- La impresión de estado de cuenta conserva el método anterior (ya usaba AJAX).
- Se agregó **una sola plantilla parcial** (`pedidos/templates/pedidos/_cuenta_tarjeta.html`) para reutilizar la misma ficha en la página y en las respuestas AJAX. No hay CSS nuevos: las reglas están al final de `estilos.css`.

## Advertencia contable

**Limpiar deuda registra un pago, no condona ni elimina deuda.** Usalo solamente si recibiste el dinero. Este movimiento actualiza el saldo de la cuenta corriente, pero **NO crea un ingreso automático en la caja POS**; conciliá el cobro con la caja hasta que la integración contable esté implementada. Si querés perdonar una deuda sin pago, usá un ajuste explícito, no este botón.

## Qué archivos cambian

- `pedidos/views.py`
- `pedidos/urls.py`
- `pedidos/templates/pedidos/panel.html`
- `pedidos/templates/pedidos/_cuenta_tarjeta.html` (nuevo)
- `pedidos/static/script/script.js`
- `pedidos/static/css/estilos.css` (mismo CSS)

Los modelos, migraciones, sistema QR, ticketera y autenticación no se modificaron.

## Actualización

1. Hacé una copia de seguridad del proyecto y de PostgreSQL/SQLite fuera del horario de servicio.
2. Descomprimí el ZIP en una carpeta diferente y copiá los seis archivos indicados a la misma ubicación del proyecto actual.
3. **No sobrescribas** `datos_locales`, `.env`, bases de datos ni los archivos de configuración de impresoras.
4. Comprobá el código en un entorno de prueba con `python manage.py check` y validá las migraciones anteriores antes de desplegar a Render.
5. Para que Cuentas cambie en el ícono del escritorio (que apunta a Render), hay que publicar el código en GitHub/Render y actualizar la web con `Ctrl+F5`. Este ZIP no hace push ni modifica producción.
6. Probá con una **cuenta de prueba** con una deuda pequeña y un movimiento, sin registrar cobros reales. Verificá que al pulsar Limpiar deuda aparezca "Al día", siga visible el historial y ninguna operación recargue la página.

## Comprobaciones hechas fuera de Django

Compilación de Python, sintaxis JS con Node y consistencia de rutas y plantilla. **No fue posible ejecutar el proyecto Django ni probar PostgreSQL aquí porque Django no está instalado en este entorno.** No se verificó funcionamiento en Render.
