# Validación reproducible

Usá un PostgreSQL de ensayo o SQLite temporal y elegí valores de prueba para los secretos. Las capturas y reportes de esta entrega se hicieron fuera de producción. La emulación de Playwright no prueba la instalación nativa ni los permisos del sistema operativo.

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --noinput
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python frontend/versionar_estaticos.py
python manage.py collectstatic --noinput
```

Iniciá el servidor de prueba en otra consola y usá la conexión que genere:

```powershell
python frontend/pruebas/servidor.py C:\QA\SM
node frontend/pruebas/gestion.mjs C:\QA\SM\conexion.json C:\QA\Gestion
node frontend/pruebas/visual.mjs C:\QA\SM\conexion.json C:\QA\Visual chromium
```

Gestión verifica los dos perfiles móviles emulados, pantalla de acceso, manifest, componentes, cuentas, comprobante, desconexión, reconexión, Cache Storage y cierre de sesión. La suite Django cubre el permiso de propietario, el rechazo del PIN, la revocación, el CSRF y la validación de suscripciones con datos sintéticos. Los comprobantes se generan en ensayo sin enviar mensajes externos.

La suite de la candidata ejecutó 476 casos en SQLite y 476 en PostgreSQL de laboratorio. En cada motor se aprobaron 473 y se omitieron 3. El despacho Web Push se probó con transporte simulado, incluidas preferencias y prevención de duplicados. El runtime de ambos perfiles Windows se verificó sobre SQLite aislada.

Para revisar cambios, ejecutá Ruff en los módulos modificados, ESLint con reglas recomendadas y globals de navegador, y Stylelint con reglas de propiedades y bloques. Reservá la reformulación del código histórico para cambios que tengan verificación específica. La auditoría infiere alertas y no sustituye la revisión del flujo operativo.

## Regenerar el manual y el informe

Ejecutá `python docs/generar_manuales.py --base 7c497f5` desde el repositorio. Para comparar versiones, pasá a `--antes` y `--despues` las carpetas generadas con el recorrido visual. Para la galería de temas pasá el directorio de capturas de `frontend/pruebas/temas.mjs` con `--temas`. El generador usa ReportLab, ya instalado para comprobantes.

La lista de verificación antes de una publicación incluye instalación y push con al menos un iPhone y un Android reales, actualización de una caja de pruebas y confirmación física de impresoras. Validá ARCA únicamente en un entorno autorizado de homologación. La prueba de usuarios separados debe incluir que revocar una sesión no afecte otra cuenta.
