# Seguridad

El PIN POS y la autenticación de propietarios tienen permisos diferentes. Creá una cuenta individual por propietario y revocá sesiones desde SM Gestión al retirar un dispositivo. Usá contraseñas distintas y sesiones sobre HTTPS. Habilitá los avisos solo con un par VAPID de ese entorno.

Guardá secretos de Django, PostgreSQL, ARCA, servicios de pago, credenciales de vinculación y VAPID fuera de Git. Usá permisos restringidos para copiar el perfil de Desktop. Evitá copiar datos de clientes a entornos de ensayo o a capturas.

Las páginas privadas llevan política `no-store`. El Service Worker guarda únicamente recursos públicos versionados. Los avisos push son genéricos y el acceso al tocarlos pasa por la sesión de propietario.

Para reportar una incidencia, contactá de forma privada al responsable de SisteMaSM. Incluí entorno, versión y pasos necesarios, con datos de prueba. Si hay una credencial expuesta, revocala o rotala en su proveedor y revisá los despliegues que todavía la usen.
