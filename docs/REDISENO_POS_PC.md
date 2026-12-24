# Rediseño interno del POS y del panel

## Uso diario

- En la barra lateral se encuentran Inicio, Salón POS, Pedidos, Caja y cuentas, Productos y precios y Configuración. Más opciones abre Mostradores, Opiniones y contingencia. Mi negocio y Gestión del propietario mantienen sus permisos existentes.
- Caja y cuentas reúne el total vendido, el dinero recaudado, las ventas a cuenta, las anulaciones del salón y las cajas por mostrador. Los valores provienen de las funciones de resumen vigentes.
- Configuración agrupa los accesos por las seis tareas solicitadas. En Mi negocio aparecen las cuatro pestañas de identidad, una vista previa y Guardar cambios.
- En Salón se puede elegir una mesa con el mouse o por Mesa rápida. Se conserva el identificador operativo aunque exista un nombre o código visible. Cuadros reúne todas las mesas habilitadas y cualquier mesa ocupada que se mantiene operativa según el comportamiento anterior. Plano y Editar mesas siguen disponibles.
- La comanda se abre sobre el salón. Cantidad empieza en 1, Enter pasa al Código y Enter carga el producto. Los controles de cantidad modifican el renglón. F2 activa la selección para dividir o cobrar parcialmente. El atajo `..` solicita el ticket existente y `//` conserva las validaciones de anulación. El atajo fiscal mantiene el circuito manual habilitado por el sistema. Cerrar ventana y X conservan la cuenta.
- Claro y Oscuro están en la cabecera interna y también dentro de la comanda. La elección se aplica a la PC, sin enviar una petición de configuración ni alterar la cuenta. La vista previa pública, la carta real y los tickets mantienen sus configuraciones propias.

## Implementación

- `marca/context_processors.py`, `marca/static/sterak-ui/modo_interno.js` y las inclusiones de `marca/templates/sterak_ui/` resuelven el modo antes de pintar. La clave local `sterakfood.apariencia.interna.v1:` usa un identificador derivado del perfil Desktop o del sitio. Si no existe una elección, se usa el modo claro/oscuro de la apariencia administrativa que entrega Django. El WebView2 de Desktop ya utiliza un perfil persistente. El cambio de tema se propaga a ventanas del mismo origen mediante el evento de almacenamiento.
- `marca/sterak_ui.py` fusiona las preferencias de apariencia recibidas con el JSON existente. Los campos que no se enviaron se conservan. Los ajustes locales de modo no escriben ese JSON.
- `pedidos/templates/pedidos/navegacion_interna.html`, `panel.html` y `salon.html` contienen las nuevas estructuras. Los encabezados, IDs de mesas, rutas, autorizaciones, eventos de cobro, impresión y sincronización conservan su implementación.
- `pedidos/static/script/salon_grilla.js` mantiene la identidad y posición de las mesas. `sterakfood.js` tiene una única rutina de filtrado y densidad que reúne los cambios mediante requestAnimationFrame y recalcula al variar el ancho o el número de mesas. Se retiró el observador que eliminaba los encabezados de la tabla de comanda.
- `frontend/design-system/interno.css` centraliza los tokens y geometría nuevos. Se eliminaron las antiguas reglas de grillas separadas y el segundo algoritmo de ajuste. Se conservan las hojas vigentes de cartas y módulos operativos.

### Densidad de escritorio

El ajuste usa la cantidad de mesas visibles, el ancho disponible, el tamaño configurado y el alto útil. El mínimo automático es aproximadamente 78 px de ancho y 52 px de alto. Las casillas admiten nombres largos y los estados adicionales pueden necesitar más espacio. El contenido que excede la capacidad visible mantiene desplazamiento real.

| Perfil de ensayo | Resolución del viewport | Columnas observadas | Última fila |
| --- | --- | --- | --- |
| 108 mesas (100 numeradas y 8 con nombre) | 1920 × 1080 | 18 | y = 778 px |
| 108 mesas | 1366 × 768 | 14 | y = 732 px |
| 200 mesas habilitadas | 1920 × 1080 | 18 | y = 1036 px |
| 200 mesas habilitadas | 1366 × 768 | 15 | y = 1042 px; documento de 1059 px |

La comanda ocupa 94% del ancho y 93% del alto. En las dos resoluciones verificadas se midieron 20 filas, la cabecera y todos los botones operativos dentro de la ventana, con 0 px de desbordamiento vertical/horizontal de la tabla. Las filas miden 32 px en Full HD y aproximadamente 24 px en 1366 × 768. Se verificó que una cuenta de 22 productos conserva todos los datos y que el pie de acciones sigue accesible.

Los valores corresponden al área útil de la ventana, al 100% de zoom. Las barras del navegador reducen el viewport real. Las cuentas con descripciones extensas, los estados adicionales y una resolución menor pueden requerir desplazamiento interno.

## Capturas del ensayo

| Vista | Claro | Oscuro |
| --- | --- | --- |
| Salón Full HD | [108 mesas](capturas-pos/web-salon-1920-light.png) | [108 mesas](capturas-pos/web-salon-1920-dark.png) |
| Comanda Full HD | [20 productos](capturas-pos/web-comanda-1920-light.png) | [20 productos](capturas-pos/web-comanda-1920-dark.png) |
| Salón 1366 × 768 | [108 mesas](capturas-pos/web-salon-1366-light.png) | [108 mesas](capturas-pos/web-salon-1366-dark.png) |
| Comanda 1366 × 768 | [20 productos](capturas-pos/web-comanda-1366-light.png) | [20 productos](capturas-pos/web-comanda-1366-dark.png) |
| Cobro | [Selector de medio](capturas-pos/web-cobro-claro.png) | [Selector de medio](capturas-pos/web-cobro-oscuro.png) |
| Mesa con ticket | [Estado azul](capturas-pos/web-salon-ticket-claro.png) | [Estado azul](capturas-pos/web-salon-ticket-oscuro.png) |

También se pueden revisar [Inicio](capturas-pos/panel-inicio.png), [Caja y cuentas](capturas-pos/caja-cuentas.png), [Configuración](capturas-pos/configuracion.png) y [Mi negocio](capturas-pos/mi-negocio.png).

Las capturas contienen exclusivamente productos y mesas del entorno temporal. El aviso de sincronización web del ensayo corresponde a que la base aislada es SQLite y no se conectó a Neon.

## Verificación

- Django completó 65 pruebas de temas, apariencia, distribución de mesas, configuración, cierres, anulaciones, fusión parcial de preferencias y permisos del propietario Desktop.
- Con Playwright y Edge Chromium se ejecutó `frontend/pruebas/pos_redisenio.mjs` en la web local y con `SisPedidos.settings_desktop`, usando perfiles separados. Valida dimensiones, 108 IDs únicos, filtros, selección, cantidades, F2, ticket mediante respuesta simulada, cobro abierto y cancelado, persistencia en recarga y reapertura del perfil, conservación de 22 renglones, navegación y permisos de impresoras. Se bloquearon las salidas externas y cualquier intento de confirmar cobro, anulación o emisión fiscal. Cero errores JavaScript en esas pruebas.
- `frontend/pruebas/salon_grilla.mjs`: edición, arrastre, reordenamiento, restauración de mesas ocultas, acceso por ID y nombre, plano y 200 mesas.
- `frontend/pruebas/e2e.mjs`: 6 casos web y 4 Desktop, incluyendo ambas cartas, WhatsApp PDF, cuentas, contingencia, historial, navegación móvil y Foodtruck local.
- Comprobación responsive adicional a 390 px de ancho: Inicio, Configuración, Mi negocio, Gestión, Salón e Impresoras sin desbordamiento horizontal de página. Se verificó el selector de modo en Gestión.

No se realizó una transacción de pago, emisión de ARCA, impresión en hardware ni despliegue real. Las pruebas Desktop corrieron el servidor local del producto en el navegador con su configuración de aplicación, sin construir o ejecutar un instalador Windows. La sincronización con una base Neon real se conserva en el código existente y queda para una prueba posterior de integración.

## Reproducir

Usá el entorno virtual del proyecto y perfiles temporales nuevos para cada ejecución. El fixture `frontend/pruebas/servidor.py` crea una SQLite de ensayo. La variable `STERAK_QA_POS_REDISENO=1` habilita el conjunto visual reproducible. Pasá su `conexion.json` y una carpeta de salida a `node frontend/pruebas/pos_redisenio.mjs`. Para Desktop, iniciá el fixture con el argumento adicional `desktop`.

Para recompilar tras modificar el diseño, ejecutá desde `frontend` el compilador Lightning CSS con `--bundle --minify --targets ">= 0.25%" --output-file ../marca/static/sterak-ui/sterak-ui.min.css design-system/index.css`. Para JavaScript ejecutá `python generar_bundle_publico.py` desde la raíz. Las referencias de recursos se versionaron en las plantillas.
