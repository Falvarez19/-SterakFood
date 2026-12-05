# R17.4.2 — Protección de transición de protocolos
Sin migraciones ni cambios en cobros. No activa equipos automáticamente.
- Una PC no incorporada debe vaciar/conciliar sus comandas reales con su operador antes de la primera sincronización.
- Una réplica con cuentas pendientes continúa visible y bloquea incorporación.
- Una incorporación inicial no modifica las cuentas centrales, y exige la versión central vigente.
- Tras incorporación confirmada, se excluye la réplica antigua de consultas y se bloquean nuevas escrituras 6F.12A. Se conserva el registro para auditoría.
- Si una PC inicializada pierde la opción bidireccional, el cliente no vuelve a publicar al protocolo antiguo.
- El bloqueo se aplica a nuevas incorporaciones; las terminales ya activadas conservan su proceso de sincronización.
- No activar cobros de otras PC. No borrar mesas por antigüedad. Un equipo con cuentas pendientes necesita conciliación explícita.

Pruebas:
    python manage.py test desktop6e.tests_transicion_sincronizacion desktop6e.tests_limites_mesas --settings=SisPedidos.settings_desktop --noinput

Para la laptop con mesa ficticia: cancelar desde su POS local y comprobar SQLite. Enviar su espejo vacío con el protocolo antiguo antes de activar bidireccional. Confirmar la incorporación desde la propia laptop después del deploy y con las cuentas centrales/locales verificadas. No activar cobros online.
