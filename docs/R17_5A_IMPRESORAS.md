# R17.5A — Impresoras Pro: inventario local
- Nueva tabla desktop6d_impresoraadicional. Migración aditiva 0002.
- Alta, edición, prueba no fiscal y retirada de registros de esta PC.
- Windows (cola instalada USB o red), TCP IPv4 privada puerto 9100, ancho de prueba 58/80 mm.
- No instala drivers ni explora la red. No cambia las rutas existentes caja/cocina/barra ni el formato de sus tickets.
- Solo propietario Desktop. Render no administra ni imprime estos registros; no se sincronizan con Neon.
- La prueba usa el registro guardado y no modifica ventas, ARCA ni cola. Confirmación física necesaria.
- R17.5B pendiente: ruteo por categoría con trabajos idempotentes, ancho real de comandas y controles de rutas pendientes.

Validación:
    python manage.py check --settings=SisPedidos.settings_desktop
    python manage.py makemigrations --check --dry-run --settings=SisPedidos.settings_desktop
    python manage.py test desktop6d.tests_operacion_offline desktop6d.tests_inventario_impresoras --settings=SisPedidos.settings_desktop --noinput
