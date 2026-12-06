# Desktop, impresoras e instalación de cajas

## Instalar y vincular

1. En la PC principal, usá el instalador general aprobado y elegí **PC principal del Buffet**. En la notebook del Foodtruck, elegí **Notebook del Foodtruck**. Cada perfil conserva sus datos y selección de impresora.
2. En la web entrá a **Mi negocio → Vincular computadora**. Generá un código temporal para ese equipo. En Desktop abrí **Vincular con código** e ingresá la URL del restaurante y el código.
3. Confirmá la identidad del Club, el catálogo y el indicador de enlace. Probá con datos ficticios el envío y recepción antes de usar el equipo para cobrar.
4. La PC opera con SQLite si pierde Internet. Los estados centrales pueden quedar desactualizados hasta que se restablezca el enlace. No repitas un cobro cuyo resultado esté pendiente de confirmación.

## Impresión

Conectá la USB a la caja que debe imprimir. Comprobá en Windows que la cola aparezca en **Impresoras y escáneres**. Para impresoras de red o Wi-Fi, instalá el controlador correspondiente o configurá un destino con IP privada cuando el driver y la red lo permitan.

En Desktop, abrí **Salón → Herramientas → Impresoras**. Asigná los destinos Caja, Cocina y Barra según la instalación. En Foodtruck, seleccioná su propia impresora y verificá que el ticket directo salga en la notebook. Probá primero un ticket no fiscal. Una prueba de impresión no acredita autorización de ARCA.

- Cola fuera de línea. Revisá alimentación, USB, red o IP y la cola elegida.
- Ticket cortado. Comprobá ancho de papel, driver y perfil térmico.
- Sin papel. Reponé el rollo y verificá la cola antes de reintentar.
- Si la impresión falla y hay conectividad, abrí Contingencia para compartir el comprobante comercial por WhatsApp.

## Preparar una versión de Windows

El instalador utiliza Inno Setup 6 y un payload limpio con `app/` y `runtime/`. El programa se actualiza en el mismo directorio. Conservá el identificador de cada perfil del instalador anterior.

1. En una carpeta de staging, copiá el código del commit aprobado y los estáticos de `collectstatic`. Excluí `.git`, `.env`, entornos virtuales, caches, SQLite, respaldos, certificados y claves. Usá el runtime x64 aprobado con los requisitos Desktop y WebView2.
2. Compilá cada perfil con el script de `instalador/windows`. Copiá los dos instaladores al directorio hijo con los nombres requeridos por `buffet-instalador-general.iss`. El AppId y los marcadores del perfil distinguen Salón de Foodtruck.
3. Probá instalación nueva y actualización sobre un perfil de ensayo. Conservá configuración, `secret.key`, SQLite y recursos locales. Verificá catálogo, enlace, impresión de prueba y arranque offline.
4. Si la caja ya tiene una versión instalada, cerrala por completo, respaldá el perfil y aplicá el instalador aprobado en la misma carpeta. Compará identidad, pendientes y configuración tras reiniciar.

Para volver a la versión anterior, usá la copia del programa compatible con el esquema local y el respaldo probado. Evitá sustituir una SQLite que contenga operaciones posteriores al backup.

Ejemplo para componer ambos perfiles y calcular el SHA-256 local:

```powershell
$iscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
$caja = 'https://buffetclubsm.com.ar/dashboard/foodtruck/'
.\instalador\windows\Compilar-General.ps1 -Payload C:\QA\Payload -Compilador $iscc -Salida C:\QA\Salida -Version 1.1.1 -CajaFoodtruckUrl $caja
```

El proceso prepara ambos perfiles en el directorio temporal de Windows para mantener rutas cortas. El ejecutable final queda en `Salida` hasta aprobar la entrega.
