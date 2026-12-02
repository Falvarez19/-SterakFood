# R17.5C.2
Incluye C y C.1. Bosque, Borgoña y Salvia claro; Cambria, Verdana y Arial Narrow con fuentes locales y alternativas. Vista previa, sin descargas externas. Migraciones 0006 y 0007. Verificar temas, fuentes, sincronización y contraste en Web/Desktop. Sin cambios en ventas, cobros ni impresión física.

Se conserva Cursiva y se agrega Caligráfica (familias manuscritas locales con fallback cursivo), incluida en la vista previa. Sin migraciones adicionales. La fuente exacta depende del dispositivo.

Corrección de acceso propietario Desktop: elimina dependencia inexistente desktop_sm.permisos_local; reutiliza AuthenticationForm y superusuario activo, sin conceder permisos al PIN ni a personal. Las pruebas de logo usan static() para ambas rutas. No crea usuarios, no cambia contraseñas, ni modifica lógica de emisión fiscal. Las PC vinculadas conservan Render como fuente de apariencia.
