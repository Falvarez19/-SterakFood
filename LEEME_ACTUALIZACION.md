# San Martín v156 — Enter y atajos en Cantidad (sobre v155)

## Cambios de teclado
- Al estar en la grilla del Salón POS, pulsar **Enter** enfoca **Mesa rápida**. Allí ingresar el número y Enter abre la mesa (y solicita mozo si corresponde).
- Con una mesa abierta, **Cantidad** acepta un número natural: al pulsar Enter pasa a **Código del producto**.
- Escribiendo en **Cantidad** y pulsando Enter: `..` imprime control; `/` o `//` abre cobro; `*` o `**` abre **borrador fiscal** (no emite factura ni CAE).
- Código del producto solo busca códigos/nombres. Después de agregar, vuelve a Cantidad = 1.
- El Enter global no se interpone en botones, formularios ni ventanas emergentes.
- Solo se editaron `pedidos/templates/pedidos/salon.html`, `pedidos/static/script/script.js` y estas instrucciones. **No se agrega ningún CSS**, no se toca ticketera, rutas ni modelos.

## Instalación segura
1. Respaldá el proyecto actual. Descomprimí este ZIP en una carpeta nueva y compará con tu copia si la cambiaste después de la v155.
2. Si ya tenés la v155 preparada, basta con copiar los dos archivos de Salón arriba. Si no, este ZIP es la **v155 completa + teclado v156**.
3. No sustituyas `.env`, `db.sqlite3`, `datos_locales`, `.venv*` ni la ticketera vieja funcional.
4. El ícono de Windows **abre Render**, así que no mostrará el nuevo teclado hasta publicar el JavaScript y la plantilla. No hacer push durante el servicio.
5. Si todavía no publicaste v155, sus cambios de historial **requieren migración**. Comprobar compatibilidad de migraciones en staging antes de publicar.
6. Tras publicar, recargá con `Ctrl+F5` para evitar JavaScript anterior en caché.

## Comprobación de uso (sin operaciones reales)
- En la grilla: Enter → foco a Mesa rápida. Número 3 + Enter → abre la mesa.
- En Cantidad: `2` + Enter → Código; ingresar producto → vuelve Cantidad a 1.
- En Cantidad: `..` + Enter → impresión, `//` + Enter → pantalla de cobro, `*` + Enter → borrador fiscal (no emite).
- No repetir tickets reales de prueba ni cobrar una mesa abierta del servicio.

---

# San Martín v155 — Reinicio SEGURO de historial de ventas

## Qué cambia
- En **Salón → Ventas** aparece **🧹 Reiniciar historial**.
- En **Panel → Pedidos web/mostradores** se sustituye el antiguo enlace que borraba pedidos por el mismo reinicio seguro.
- Solo con sesión de dashboard, petición POST/CSRF y escribiendo **REINICIAR**.
- Los pedidos ya finalizados/cancelados pasan a estar **ocultos de los reportes actuales** mediante la marca `Pedido.archivado_ventas`.
- Los totales del panel, resumen del salón y cierre por mostrador muestran el nuevo período (registros sin archivar).
- El pedido completo y sus detalles permanecen en la BD. Los cortes quedan registrados en `CorteHistorialVentas`; cada pedido archivado conserva la referencia a su corte (`Pedido.corte_ventas`) para auditoría desde Django admin.
- **NO toca** `CuentaCorriente`, `MovimientoCuentaCorriente`, `ComprobanteCuentaCorriente`, `ImpresionComprobanteCuenta`, `BorradorFiscal` ni configuraciones fiscales.
- No modifica estados de impresión ni mesas abiertas guardadas en el navegador.
- No borra facturas fiscales ni CAE; hoy este proyecto NO emite facturación fiscal real.
- Nuevos pedidos de ventas se acumulan luego del reinicio. Pedidos web pendientes o en preparación quedan visibles.

## Instalación (en una copia y fuera del servicio)
1. Guardar copia de la carpeta actual, de la BD/volumen y comprobar respaldo restaurable antes de publicar.
2. Este ZIP es el proyecto completo basado en tu **v154**, sin segundo CSS. Revisá diferencias si modificaste tu carpeta luego.
3. Aplicar archivos del proyecto, NO sustituir `.env`, `datos_locales`, `db.sqlite3`, `.venv*`, impresoras o ticketera original.
4. Nueva migración de base de datos: `python manage.py migrate` en un entorno de prueba primero; al publicar en Render, la migración debe ejecutarse en PostgreSQL **antes de abrir el nuevo código**.
5. Requiere push/deploy para que el nuevo botón funcione en el sistema online. **Este ZIP no hace push.**
6. No pulsar Reiniciar durante atención o mientras se procesan pedidos: cambios de estado concurrentes pueden dar cortes confusos.

## Precauciones
- Es un **corte de reporte**, no la eliminación legal/contable de ventas. Guardar comprobantes y registros completos es indispensable para auditoría.
- Los antiguos tickets ya imprimidos no se vuelven a imprimir, porque no se tocan los estados de impresión.
- Las deudas y movimientos de clientes no se alteran aunque se limpie el panel de ventas.
- Si hay otra rama de migraciones `0022` en Render, resolver la dependencia de migraciones antes del despliegue.

## Pruebas a realizar antes de usar
- Cobrar mesa, observar resumen. Reiniciar historial, ver cero reportes actuales.
- Consultar cuenta deudor y constatar mismo saldo, movimientos y comprobantes.
- Crear pedido web en preparación y corroborar que sigue en el panel.
- Comprobar que no hubo nuevas impresiones ni pedidos borrados.
