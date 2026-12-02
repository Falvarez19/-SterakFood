# R17.5C.1 — Dashboard adaptable + tema general
Incluye R17.5C (492152c). Tema general desde Mi negocio > Colores; el menú público lo usa por defecto y puede elegir uno independiente. La migración 0006 copia únicamente el tema público actual al general de la instalación, conservando su apariencia; la elección administrativa anterior queda en el respaldo anterior, no se restaura automáticamente al revertir. No altera fondos, logos, colores personalizados ni tipografías. Render es la fuente para las PC vinculadas; el API de catálogo envía el modo y la preferencia independiente, y el cliente los aplica. Servidores antiguos sin modo siguen usando su tema público como referencia para clientes unificados. No añade sincronización ascendente de marca. Verificar manualmente los cuatro temas y los fondos personalizados. No modifica ventas, cobros, impresoras ni credenciales.
Pruebas:
    python manage.py check --settings=SisPedidos.settings_desktop
    python manage.py makemigrations --check --dry-run --settings=SisPedidos.settings_desktop
    python manage.py test marca.tests_identidad_negocio marca.tests_temas desktop6c --settings=SisPedidos.settings_desktop --noinput
