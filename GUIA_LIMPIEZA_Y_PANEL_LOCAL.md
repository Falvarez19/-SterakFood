# San Martín POS — limpieza segura sobre tu ZIP del 20/10/2026

## Qué es cada archivo descargado

- **SanMartin_v139_PROYECTO_LIMPIO.zip**: copia de código ordenada, sin datos personales, entorno Python ni historial Git. No reemplaza la carpeta que ya está funcionando; sirve para revisar o conservar una copia de código.
- **SanMartin_v139_LIMPIEZA_EN_TU_CARPETA.zip**: incluye `.gitignore` actualizado y herramientas para apartar archivos obsoletos **en tu carpeta de trabajo actual** sin borrar datos.

## Aplicación recomendada a la carpeta actual

1. **Detené el servidor local solo cuando no estés atendiendo.** Conservá la carpeta original y también el ZIP que enviaste como respaldo.
2. Descomprimí **LIMPIEZA_EN_TU_CARPETA.zip**. Copiá los archivos al mismo nivel de `manage.py` (ejemplo: `C:\Users\FerchoNB\Desktop\SisteMaSM`). Reemplazá solo `.gitignore` si te lo solicita.
3. Ejecutá **`APARTAR_ARCHIVOS_OBSOLETOS.bat`**. Moviliza exclusivamente los archivos enumerados, a una nueva carpeta hermana `SisteMaSM_archivos_apartados_...`, FUERA del repositorio. Si alguno no está, lo salta sin error. No toca tus datos ni las impresoras.
4. Seguís iniciando con `INICIAR_POS_LOCAL.bat` y, si la usás, `INICIAR_TICKETERA_LOCAL.bat`. Conservá `PREPARAR_POS_LOCAL.bat` para reinstalación, `IMPORTAR_CATALOGO_LOCAL.bat` y `CREAR_CATALOGO_DESDE_BACKUP.bat` para futuras importaciones.
5. **No subas nada a Render todavía.** Abrí `git status --short` desde la carpeta del proyecto y revisá qué archivos aparecen como modificados, agregados o eliminados antes de hacer el próximo `git add`/`git push`.

## Lo que deliberadamente NO se toca en la PC

- `.git/`: historial necesario para hacer push.
- `.venv_local/`: Python y dependencias que hoy usa el POS.
- `datos_locales/`: catálogo, **base de datos local y clave secreta**.
- `db.sqlite3`: posible base histórica fuera del modo local.
- `staticfiles/`: archivos que sirve WhiteNoise; pueden regenerarse pero NO se eliminan del POS activo.
- `backup_buffet_completo.tar.gz`: copia de seguridad de la web.
- `pedidos/static/img/`: logos, fotos y GIF originales.

## Cambios realizados al código

- Se conservan `pedidos/`, `PedidosSM/`, las migraciones, la lógica de cobro, las rutas y los assets, incluido SweetAlert local.
- No se modifica `settings.py`, la URL de los QR, la base de datos ni la lógica de pedidos online.
- Se apartan copias obsoletas de módulos raíz, archivos de test y comandos diagnósticos de ARCA que no son parte de la operación diaria. Quedan en la carpeta de apartados para recuperarlos si hiciera falta.
- `.gitignore` evita que por accidente se preparen para GitHub bases locales, claves, backups, `staticfiles` y el entorno virtual. No deshace archivos previamente subidos/commiteados.

## Pendientes importantes antes de usarlo en pleno servicio

- **La sincronización de cobros, comandas, stock y precios entre Render y POS local no está implementada completamente.** No afirmamos que sea seguro cobrar desde varios sistemas a la vez.
- La edición simultánea de una misma mesa desde dos terminales todavía no está resuelta.
- La web pública y los QR siguen apuntando a Render; una desconexión local puede dejar pedidos online sin que la cocina los vea a tiempo.
- En `PedidosSM/settings.py` la configuración de producción sigue incluyendo un `SECRET_KEY` literal y `DEBUG=True` de la versión recibida. **Se dejó intacta para no romper producción**, pero antes de publicar cambios conviene pasar a variables de entorno y cambiar la clave mediante una migración controlada.

La limpieza NO realiza `git push`, NO emite facturas y NO modifica Render.
