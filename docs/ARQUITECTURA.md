# Arquitectura de SisteMaSM

```mermaid
flowchart LR
    Carta["Carta pública"] --> Web["Django en Render"]
    Gestion["SM Gestión /gestion/"] --> Web
    Panel["Panel y Salón web"] --> Web
    Web --> Neon["PostgreSQL en Neon"]
    Desktop["Desktop y SQLite"] <-->|"Vinculación y sincronización"| Web
    Desktop --> Impresoras["Impresoras Windows USB o red"]
    Web --> Comprobantes["Texto, PDF y PNG para WhatsApp"]
```

## Datos y permisos

`Pedido` y sus detalles permiten consultar ventas registradas. `ventas_jornada.py` reúne la consulta que comparten el resumen de Salón y SM Gestión. Las copias de mesas y cuentas se consultan con el protocolo existente. Las copias no se contabilizan como ventas ni se mezclan como si fueran registros centrales.

El PIN POS abre operaciones de caja y no concede identidad administrativa. `marca.views.autorizado` comprueba una cuenta Django activa con permiso de propietario. SM Gestión reutiliza el login y los permisos, y registra sesiones visitadas para revocarlas. El cierre de sesión invalida la sesión Django y la suscripción push del dispositivo.

## Frontend

Editar tokens en `frontend/design-system/tokens.css`, componentes en `componentes.css`, cartas en `carta.css` y módulos en `modulos.css`. Compilar con `npm.cmd --prefix frontend run build`. Para modificar navegación móvil o un panel específico usar `pedidos/templates/gestion/` y los componentes `sui-*`. Los formatos de comprobante se reutilizan desde `pedidos/templates/pedidos/whatsapp_dialogo.html`.

Las cartas usan Original, Lista compacta, Cuadrícula, Bento Grid, Editorial y Carta tradicional según la configuración. Las cinco distribuciones elegibles están registradas en `marca/sterak_ui.py`. Los cuatro diseños anteriores y los temas guardados mantienen sus valores. Para agregar un tema, registrar la opción y su paleta en la misma capa y verificar menú y vista previa. Para un estilo móvil, extienda la plantilla base de Gestión con HTML semántico, iconos Lucide locales y estados vacíos.

El bundle general es `pedidos/static/script/buffet.js`. Tras cambiarlo, ejecutar `python generar_bundle_publico.py`. El bundle público omite el módulo POS. Actualizar huellas con `python frontend/versionar_estaticos.py`. El compilado de Sterak UI tiene fuentes legibles en Git.

## Compatibilidad

Las rutas, los nombres de aplicaciones Django, las migraciones aplicadas, las claves de sincronización y las carpetas Windows de instalaciones anteriores son contratos. En particular, el nombre histórico de la carpeta de datos Desktop permite abrir la SQLite ya vinculada. Una migración de ruta de Windows requiere un procedimiento probado para trasladar el perfil completo.

Para ampliar un estado de Gestión, añadir una consulta sobre datos existentes y pruebas con registros de ensayo. Para una notificación nueva, usar un evento real y persistido, agregar la preferencia y documentar qué significa el aviso. Conservar entregas genéricas, sin importes ni nombres de clientes.
