# Instalación, publicación y respaldo

## Preparar Windows y desarrollo

1. Instalá Git, Python 3.13 x64, Node.js con npm y Edge o Chrome. Abrí PowerShell.
2. Cloná el repositorio SisteMaSM con acceso autorizado a la organización. Revisá `git status --short --branch` antes de cambiar de rama.
3. Creá el entorno virtual, instalá dependencias y ejecutá los pasos del README. La configuración de desarrollo usa SQLite al dejar `DATABASE_URL` sin definir.
4. Para configurar un PIN de ensayo, asigná `PANEL_PIN` en la terminal sin pegar el valor en el código. Creá dos cuentas con `python manage.py createsuperuser` si necesitás simular propietario y socio. Ambos deben entrar con cuentas distintas.
5. Revisá `python manage.py check`, la carta y `/gestion/`. El script `frontend/pruebas/servidor.py` carga datos ficticios en un directorio indicado. No reutilices esa base en una caja real.

## Configuración

| Variable | Uso |
| --- | --- |
| `SECRET_KEY` | Clave Django específica para cada entorno |
| `DATABASE_URL` | URI PostgreSQL de la base correcta. Si se omite, el desarrollo utiliza SQLite |
| `DEBUG`, `STERAK_PRODUCTION` | Desarrollo local y perfil de seguridad del servidor |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Dominio y orígenes aprobados del entorno |
| `PANEL_PIN` | PIN operativo de caja, independiente de los usuarios |
| `SM_GESTION_NOMBRE` | Nombre del acceso instalable. Predeterminado SM Gestión |
| `SM_VAPID_PUBLICA`, `SM_VAPID_PRIVADA`, `SM_VAPID_CONTACTO` | Configuración opcional de Web Push |

El proyecto lee variables del entorno del proceso. Si usás un archivo de configuración local, cargalo con tu gestor de entorno y mantenelo fuera de Git. Para PostgreSQL de ensayo, copiá la URI de la rama aislada con SSL. Confirmá el proyecto y la rama en Neon antes de asignarla a Render. La configuración de Desktop fuerza SQLite.

## Publicar después de aprobar

1. En GitHub revisá la rama, las migraciones y el commit candidato. Validá el build con una rama de Neon de ensayo y el perfil de seguridad del entorno.
2. En Render usá el servicio de la aplicación y configurá las variables desde **Environment**. El servicio existente instala `requirements.txt`, ejecuta `python manage.py migrate --noinput` y `python manage.py collectstatic --noinput`. El comando de inicio es `gunicorn PedidosSM.wsgi:application`.
3. En **Custom Domains**, completá los registros DNS que indique Render y verificá HTTPS. Mantené la misma URL estable para instalaciones PWA y equipos vinculados.
4. Con la aprobación, publicá el commit revisado. En **Events**, esperá el estado Live. Verificá la carta, el login de Gestión y los iconos. Hacé una prueba autenticada en ensayo antes de habilitar avisos.
5. Revisá el log de compilación y arranque si el servicio queda en error. Confirmá que el entorno y la base son los previstos antes de corregir migraciones o conexiones.

[Documentación de despliegues de Render](https://render.com/docs/deploys) · [Ramas de Neon](https://neon.com/docs/introduction/branching)

## Respaldar y retroceder

- Cerrá Desktop para copiar SQLite en forma consistente. Guardá el perfil completo, incluyendo configuración, datos, medios y vinculación. Protegé la copia con los mismos permisos del original.
- En Neon, verificá el punto de restauración según el plan y aislá primero una restauración de ensayo. Un respaldo de mesas de la PWA es una copia operativa, no un backup de toda la base.
- Un rollback de Render restaura código. Consultá compatibilidad de las migraciones antes de volver a ejecutarlo. Las tablas nuevas de Gestión pueden quedar sin uso al retroceder el código.
- Una restauración de PostgreSQL es una acción distinta. Validá la copia, el alcance y el momento de corte antes de redirigir la aplicación. Evitá pisar operaciones posteriores al respaldo.
