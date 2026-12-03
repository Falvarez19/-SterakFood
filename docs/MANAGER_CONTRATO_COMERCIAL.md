# SterakFood Manager — contrato de instalación comercial

## Alcance
Manager es un servicio privado separado del POS de cada restaurante. El operador de SterakFood administra negocios, licencias, terminales, aprovisionamiento y respaldos. Una instalación tiene su propia base de datos y sus propios secretos. Este documento define el contrato de la siguiente fase, no un servicio ya implementado.

## Alta de un negocio
1. Registrar nombre, identificador inmutable, URL HTTPS, versión estable y máximo de terminales.
2. Aprovisionar una instancia y base aisladas, con credenciales únicas y acceso mínimo.
3. Generar una clave Fernet aleatoria por instalación, entregarla únicamente al almacén de secretos del servidor, y custodiar su respaldo cifrado fuera de Neon. No imprimirla ni incluirla en Git, logs, instaladores o seriales.
4. Crear cuenta propietaria mediante credencial inicial de un solo uso; obligar cambio de contraseña. Registrar permisos de caja por separado.
5. Emitir licencia firmada y códigos de activación de un solo uso, con expiración, identidad de negocio y límite de dispositivos. Conservar hashes de códigos y auditoría; jamás reutilizar un token entre terminales.
6. Botón Generar instalador: crear un trabajo de construcción desde un commit estable aprobado, producir EXE firmado, checksum y manifiesto sin secretos. Registrar resultado y permitir descarga autorizada. No construir desde una rama de desarrollo.

## Activación Desktop
- Instalar binarios en ruta estable de Windows y datos separados del programa; usar UUID persistente de instalación/terminal en lugar de derivar el perfil únicamente de la ruta.
- La licencia debe poder verificarse offline mediante clave pública; la clave privada de firma vive únicamente en Manager.
- Primer canje por HTTPS, autenticación de instalación, caducidad, no reutilización y límite de equipos.
- El administrador genera usuario local y PIN de caja o autoriza su alta mediante flujo de un solo uso; guardar contraseñas/PIN con hash resistente, no distribuir texto plano dentro del instalador. Revisar transición del config.json actual sin bloquear instalaciones existentes.
- Revocación y período offline explícito; jamás perder ventas locales ni borrar bases como mecanismo de licencia. Renovación y reintentos idempotentes.
- La activación de licencia no concede permisos de cobro, emisión fiscal o acceso técnico automáticamente.

## Respaldos
- Botón por negocio: snapshot consistente de Neon y exportación cifrada externa, inventario y prueba de recuperación.
- SQLite: backup consistente con API de SQLite; catálogo y configuración operativa asociados; recuperar claves de descifrado mediante custodia separada y protegida, no registrar secretos.
- Backup previo a migraciones/actualización; conservar historial, retención configurable, checksum, registro de restauración ensayada. No restaurar automáticamente sobre producción.
- Manager solo muestra estado, fecha y referencia del respaldo, sin exponer información de ventas ni archivos fiscales.

## Auditoría y lanzamiento
- Manager con MFA, roles, auditoría, límites de intentos, rotación de secretos y sesiones seguras.
- POS con autenticación y autorización por objeto, CSRF, escape de HTML, validación server-side de precios y cantidades, idempotencia, límites de carga y solicitudes, pruebas de dependencias.
- La ruta técnica configurable no es una frontera de seguridad.
- ARCA mantiene producción bloqueada hasta homologación real y aprobación explícita. El cliente carga su P12 y contraseña únicamente en su portal HTTPS; Manager no necesita recibir el P12.
- Prueba de instalación limpia Windows, actualización conservando SQLite, recuperación offline, revocación y restauración antes de publicar 1.0.

## Estado de esta rama
Frontend compacto, ruta técnica configurable y corrección de estados visuales de mesas. Manager, firma de licencias, generación de instaladores y custodia/rotación de secretos aún requieren implementación y prueba. No reemplazar el flujo de vinculación actual hasta validar la migración.
