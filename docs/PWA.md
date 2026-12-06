# SM Gestión y notificaciones

## Dos accesos

La carta de clientes se abre en `/` y usa su propio manifest. Para el propietario, abrí `/gestion/`. El manifest privado tiene identidad y scope propios, iconos de 192 y 512 píxeles y modo independiente. El escudo se genera con la identidad del negocio. Algunas pantallas operativas abren el panel web para mantener sus permisos y flujos de impresión.

**iPhone y iPad.** En Safari, abrí la dirección HTTPS de Gestión. Tocá Compartir, elegí **Agregar a pantalla de inicio** y abrí el acceso instalado. Entrá con tu usuario. En iOS y iPadOS, el Web Push de una app en pantalla de inicio requiere una versión compatible a partir de 16.4 y una confirmación iniciada por la persona. [WebKit, Web Push en iOS y iPadOS](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/)

**Android.** En Chrome u otro navegador compatible, abrí la dirección HTTPS. Usá **Instalar aplicación** o **Agregar a pantalla de inicio**, según el menú. Abrí el icono e ingresá con tu cuenta. El socio repite el procedimiento con su propio usuario. [MDN, instalación de aplicaciones web](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable)

**Computadora.** En un navegador compatible, elegí la opción de instalar del navegador. Este acceso abre la aplicación web de Gestión. Para operar la caja offline, usá Desktop.

## Configurar Web Push

1. En una carpeta privada, ejecutá `vapid --gen` desde el entorno que instaló pywebpush. Ejecutá `vapid --applicationServerKey` para obtener la clave pública. `vapid --help` muestra la ruta configurable para la clave privada.
2. Configurá `SM_VAPID_PUBLICA` con la clave pública en base64url. Configurá `SM_VAPID_PRIVADA` con la ruta al archivo PEM secreto del servidor, o con la clave privada en base64url DER compatible con pywebpush. Configurá `SM_VAPID_CONTACTO` con un contacto `mailto:`. Guardá la clave privada en el gestor de secretos del entorno.
3. Programá `python manage.py enviar_notificaciones_gestion` en un proceso central autorizado con la misma configuración. Las peticiones de pedido y caja solamente registran avisos. El envío se realiza fuera del proceso web.
4. En la app instalada, entrá en **Más → Dispositivos y notificaciones**. Elegí los eventos y tocá **Activar o actualizar**. Confirmá el permiso del sistema.
5. En un entorno aislado, registrá un pedido ficticio o un cierre de ensayo, ejecutá el despacho y comprobá el aviso. Al tocarlo se abre la sección de Gestión, con autenticación si la sesión venció.

Los avisos actuales corresponden a pedidos online registrados y cierres centrales confirmados. Avisos de impresoras, respaldo y desconexión prolongada requieren señales fiables del equipo. El texto de bloqueo es genérico. Un proveedor puede aceptar un aviso sin que el sistema operativo lo muestre. El despacho reserva cada entrega una vez, para evitar duplicados ante respuestas ambiguas.

Para quitar el permiso, tocá **Desactivar** o revocá el dispositivo desde otra sesión de la misma cuenta. Cerrar sesión elimina el vínculo push del dispositivo. Cambiar la clave VAPID requiere volver a suscribir los dispositivos.

## Contingencia y actualizaciones

Con datos móviles, Gestión consulta los registros centrales aunque la caja esté apagada. Leé la hora de última recepción. En ausencia de Internet, el Service Worker muestra una pantalla de reconexión. Las páginas privadas, importes, sesiones y clientes quedan fuera de Cache Storage. Se guardan únicamente recursos estáticos públicos versionados.

Cuando aparezca **Actualizar y recargar**, cerrá antes el comprobante o terminá la edición. La aplicación espera el consentimiento para cargar el Service Worker nuevo mientras está abierta. También puede instalarlo cuando se cierran las pestañas anteriores.

Passkeys y biometría requieren una integración WebAuthn auditada y un procedimiento de recuperación de cuentas. Esta versión conserva el acceso Django individual con contraseña.
