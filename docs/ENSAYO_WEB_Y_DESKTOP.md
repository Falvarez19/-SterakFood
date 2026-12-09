# Ensayo de SterakFood en web y Desktop

## Base y migraciones

La integración parte de SterakFood R26, commit `313d643`. El código de SisteMaSM se adaptó a este destino conservando los módulos R26 de acceso, carga y bundle público. La migración de Pedidos continúa desde `0033_corte_sincronizado` hasta `0042_categoriamostrador_imagenmostrador`. Marca agrega `0012_apariencia_ui` y `0013_alter_marcanegocio_menu_diseno`. Desktop aplica este mismo recorrido sobre SQLite y reutiliza el esquema de impresión de `desktop6d` que ya trae R26.

Para una copia de web en PostgreSQL, cargá el `DATABASE_URL` directo de ensayo y una clave de sesión propia. Conservá `ARCA_FISCAL_ENABLED=0` y las credenciales de medios de pago de prueba. Revisá el plan con `python manage.py migrate --plan`, ejecutá `python manage.py migrate --noinput` y repetí con `migrate --check`. Durante una actualización en una PC, el instalador conserva la ruta y el identificador del perfil para abrir su SQLite anterior.

## Prueba web

1. En **Dashboard → Menú → Editar producto**, publicá una ficha en dos mostradores y en **Categorías por mostrador** elegí categorías distintas. La opción **Heredar categoría general** mantiene la categoría de la ficha en esa carta.
2. Ingresá como propietario a **Mi negocio → Cajas por mostrador → Imágenes de la carta**. Cargá la tarjeta, la cabecera y la portada para ese mostrador. En la carta pública, el icono de Wi-Fi abre los datos y permite copiar la clave.
3. Desde la carta de ensayo, generá un pedido en efectivo para una mesa y otro para retiro. En **Pedidos**, filtrá por mostrador y probá aceptar, rechazar, cancelar y activar el aviso sonoro. Para evaluar Mercado Pago, usá una cuenta de prueba y verificá tanto una aprobación demorada como una notificación repetida.
4. En **Salón**, elegí **Editar mesas** para rangos, mesas ocultas y orden. En una comanda, usá **Traspasar** para mover la cuenta o cantidades a otra mesa. En **Cantidad**, ingresá `..` o `//` y presioná Enter. El primero imprime el ticket, el segundo anula una cuenta sin cobros ni solicitud fiscal previa. En **Ventas → Anuladas** consultá los importes y el detalle. La acción `*` sigue el circuito fiscal manual.
5. Abrí `/gestion/` con el usuario web del propietario. Probá **Inicio**, **Caja**, **Historial**, **Contingencia** y **Dispositivos**. El PIN del POS no habilita este acceso. Para enviar avisos, configurá `SM_VAPID_PUBLICA`, `SM_VAPID_PRIVADA` y `SM_VAPID_CONTACTO` en el entorno correspondiente y ejecutá `python manage.py enviar_notificaciones_gestion` desde su trabajador. Para **Olvidé mi PIN**, configurá `STERAK_MANAGE_PIN_ORIGIN` y `STERAK_MANAGE_PIN_TOKEN`.

## Prueba Desktop Windows

Usá una PC o un perfil de prueba. Con el instalador general, elegí Salón o el mostrador que corresponde al equipo. En la web, el propietario usa **Mi negocio → Vincular computadora**. En Desktop ingresá la URL del negocio y el código temporal. En **Impresoras** seleccioná el destino de caja según la instalación y probá un ticket comercial con la impresora USB.

Con el catálogo sincronizado, cortá la conexión, registrá una venta y comprobá que permanece visible y que SQLite conserva el saldo. Volvé a conectar, verificá el acuse y comprobá que la web cuenta la venta una sola vez. Para una caja con pedidos online y venta directa, verificá el corte con un pedido activo y la numeración de otro mostrador.

Para compilar, prepará un payload `app/` y `runtime/` limpio desde la rama. Excluí los archivos de datos, certificados, credenciales y respaldos. Conservá el ID de cada perfil instalado. `Compilar-General.ps1` recibe un JSON de perfiles, por ejemplo:

```json
[
  {"id": "sterakfood-salon", "nombre": "Salón", "mesas_compartidas": true},
  {"id": "sterakfood-foodtruck", "nombre": "Foodtruck", "mostrador": "foodtruck"},
  {"id": "sterakfood-terraza", "nombre": "Terraza", "mostrador": "terraza"}
]
```

```powershell
.\instalador\windows\Compilar-General.ps1 -Payload C:\QA\payload -Compilador $iscc -Salida C:\QA\salida -Version $versionWindows -Perfiles C:\QA\perfiles.json
```

## Publicar y distribuir

- Generá el ZIP candidato con `sterak_update_package.py build` desde el commit base instalado hasta el cambio nuevo. En **Sterak Update Center → Nuevo candidato**, elegí la base y validá el ZIP. El ZIP corresponde al código fuente. El catálogo y los datos operativos viajan por la sincronización habitual.
- Para que Desktop reciba actualizaciones, compilá con `-DirectorioSterakManage`, `-OrigenSterakManage`, `-ProductoSterakManage`, `-RevisionBaseActualizaciones` y `-ClavePublicaActualizaciones`. Inscribí la PC piloto en **Actualizaciones → Instalaciones** con su versión y alcance. En Windows, seleccioná **Vincular actualizaciones de SterakManage** en el grupo de la caja e importá el archivo de equipo.
- Registrá el artefacto firmado para el perfil y la versión de origen. Distribuí al piloto, abrí Desktop y cerralo cuando haya descargado la actualización. Confirmá la versión en **Instalaciones** después de volver a abrirlo. Revisá el respaldo SQLite y las operaciones pendientes antes de autorizar el canal estable.

## Repetir las pruebas

En web, ejecutá `python manage.py check` y `python manage.py test pedidos marca desktop6c desktop6e catalogo_r25 entregas_r25 tests`. Para Desktop, fijá `DJANGO_SETTINGS_MODULE=SisPedidos.settings_desktop`, usá un directorio `LOCALAPPDATA` de ensayo y ejecutá `python manage.py test`. Para incluir los casos del actualizador, agregá al entorno de pruebas el checkout revisado de SterakManage que provee `sterak_agent.py`.

Para navegador, instalá las dependencias desde el lockfile de `frontend` y levantá `python frontend/pruebas/servidor.py <carpeta-vacía>`. Agregá el argumento `desktop` para probar con settings de escritorio. Pasá el `conexion.json` que genera ese servidor a los recorridos `e2e.mjs`, `salon_grilla.mjs`, `salon_traspaso.mjs`, `checkout_online.mjs` y `gestion.mjs`. El archivo de conexión contiene una sesión de prueba.

Para regenerar recursos, ejecutá `npm run build` en `frontend`, luego `python generar_bundle_publico.py` y `python frontend/versionar_estaticos.py` desde la raíz.
