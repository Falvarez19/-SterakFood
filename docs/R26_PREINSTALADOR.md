# R26: puerta de calidad previa al instalador

- Código público generado desde la fuente compartida: `python generar_bundle_publico.py` después de cambiar sterakfood.js. Las pruebas verifican que no haya divergencia.
- Render: build.sh ejecuta pruebas aisladas antes de collectstatic y migrate. Verificar que el despliegue de este commit esté live.
- Medir el menú con `python medir_rendimiento.py`. Distinguir primer acceso, servidor activo, transferencia y renderizado en DevTools. No confundir objetivos con mediciones.
- Windows: comprobar arranque, PIN, propietario, carta flotante, búsqueda, precios, carrito web, impresión, mesas y sincronización online/offline en entorno de prueba. No efectuar cobros reales para validar.
- **Instalador:** el perfil actual se calcula a partir de la ruta del código. No mover el programa ni reemplazar SQLite sin un plan de migración y respaldo. Las instalaciones nuevas deben usar ruta estable y actualización en el mismo lugar.
- Conservar SQLite, secret.key, config.json, medios, cola, vinculación y perfil WebView2 existentes; no incluir credenciales ni datos de clientes en el paquete.
- El instalador final requiere compilación y prueba en Windows limpio y actualización de una instalación de prueba existente. La revisión de código no sustituye esas pruebas.
