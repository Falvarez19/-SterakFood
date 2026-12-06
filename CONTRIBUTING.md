# Contribuir a SisteMaSM

1. Creá una rama desde la versión aprobada y comprobá que el clon está limpio.
2. Usá SQLite local para los cambios y una rama de PostgreSQL de ensayo para pruebas que lo requieran.
3. Nombrá los módulos según su responsabilidad. Conservá rutas, datos persistidos, contratos de sincronización y migraciones aplicadas.
4. Si modificás el diseño, actualizá su fuente editable y compila. Verificá los hashes de los activos usando `frontend/versionar_estaticos.py`.
5. Probá el flujo desde su entrada normal y cubrí el comportamiento nuevo o la regresión. Incluí el procedimiento de validación y las limitaciones relevantes en la revisión.

Para publicar, prepara la rama para revisión. La fusión, publicación, configuración de secretos y distribución de instaladores siguen el procedimiento de aprobación del negocio.
