# San Martín POS — Facturador ARCA (primera versión integrable)

## Qué se creó

- Conexión SOAP a **WSAA** (firma con certificado P12) y **WSFEv1** de ARCA.
- Comando manual `*` en el campo **Cantidad**: guarda un borrador validado y, **solo si ARCA está habilitado**, solicita **Factura B** con CAE.
- Emisión desactivada por defecto. En producción necesita una segunda habilitación expresa.
- Guarda en PostgreSQL: solicitud, estado, CUIT, PV, número, CAE, fecha, total, IVA y URL del QR fiscal.
- Antes de emitir obtiene **FECompUltimoAutorizado** para continuar numeración; consulta **FECompConsultar** para recuperar CAE ante estados inciertos. No reintenta automáticamente si una respuesta queda en duda.
- Consulta fiscal separada para ticketera de Windows, en la **misma impresora de caja** mediante `Win32Raw`. La cola imprime únicamente facturas con CAE; después confirma el trabajo por token.
- Los cobros normales de Débito, Efectivo y Mercado Pago siguen sin generar facturas automáticas.

## Limitaciones de seguridad y alcance (LEER ANTES DE PRODUCCIÓN)

1. **Esto no está validado con ARCA real ni con la ticketera física.** Las pruebas incluidas usan respuestas SOAP simuladas. Revisar en homologación primero.
2. Factura **B**, **Consumidor Final**, bienes **totalmente gravados al 21%**, pesos argentinos. Se necesita ampliar para otras alícuotas, operaciones exentas, servicios, identificación obligatoria del comprador y Factura A antes de habilitar esas operaciones. Verificar con contador la condición y los datos fiscales.
3. La mesa del POS se guarda en el navegador; la emisión fiscal queda en Render, pero **no existe aún conciliación completa entre cada factura y el cobro**. Al usar `*`, la mesa queda abierta: cobrarla después normalmente con `//` (o el botón usual). No usar factura como sinónimo de pago.
4. Si DTMaxNet sigue facturando por punto de venta 0005, debe coordinarse la numeración. **NO permitir emisiones simultáneas en el mismo PV** hasta completar ensayo y política de contingencia. El código consulta el último número justo antes de solicitar el siguiente, pero DTMaxNet opera fuera de este bloqueo.
5. Si ARCA tarda o rechaza, queda estado **incierto** y nunca reemite solo. Usar la ruta de conciliación manual `POST /salon/fiscal/consultar/<factura_id>/` con sesión autenticada y CSRF; si no se encuentra, investigar en ARCA antes de crear otro documento.
6. La ticketera se conecta por un **agente pequeño en la PC del buffet**, ya existente en `ticketera.py`. Render NO imprime en USB directamente. Ese agente debe permanecer ejecutándose; **no requiere DTMaxNet**. Si imprime pero falla la confirmación, podría imprimirse dos veces: añadir reconciliación de reimpresión antes del uso intensivo.
7. El punto de venta 0005 solo podrá reutilizarse si está habilitado en WSFEv1 de producción con el certificado del contribuyente. Este proyecto no asigna permisos en ARCA.
8. No copiar certificados privados, contraseñas, tokens ni bases de clientes al repositorio. Antes de dar acceso a facturación real, cambiar el PIN de administración por credenciales fuertes y considerar MFA/auditoría.

## Instalación sin modificar la web en Render aún

1. Hacer copia del proyecto actual. Descomprimir el ZIP de parche sobre el proyecto **donde está `manage.py`**, reemplazando solo los archivos incluidos. **No extraer la vieja carpeta `.git`, `.env` o bases locales** del ZIP histórico.
2. Se incluye también el arreglo anterior de `/dashboard/` (referencia a plantilla local QR inexistente) y el archivo de diagnóstico de conectividad ARCA que faltaba en el ZIP original. Si tu `panel.html` tiene cambios posteriores, comparalos antes de reemplazarlo.
3. `pip install -r requirements.txt`
4. `python manage.py migrate` (crea la tabla `pedidos_facturafiscal`). Revisar las migraciones en una base de pruebas antes de usar producción.
5. Configurar variables privadas de entorno en Render. **Inicialmente dejar `ARCA_FISCAL_ENABLED=0`** para preservar la operación normal.
6. En homologación, usar certificado de **homologación** autorizado para `wsfe`, no producción. Cambiar `ARCA_FISCAL_ENABLED=1` solo después de configurar entorno y credenciales. `*` mostrará una confirmación antes de solicitar el CAE.
7. Realizar prueba de `*` en entorno de homologación con una mesa compuesta exclusivamente por productos gravados al 21%, verificar CAE de prueba y ticket marcado HOMOLOGACIÓN. No usarla para una venta real.
8. Para imprimir, usar el `ticketera.py` del parche en la PC del buffet, con el mismo `TICKETERA_PRINT_TOKEN` configurado tanto en Render como en el programa Windows. Mantener `IMPRESORA_CAJA` igual al nombre Windows de la ticketera de caja. El agente consultará los trabajos cada ~5 segundos.
9. **No activar producción hasta verificar autorización, numeración del PV, IVA, condiciones del receptor, manejo de reintentos e impresión real.**

## Variables de entorno (no subir valores privados al chat ni Git)

```dotenv
ARCA_ENV=homologacion
ARCA_FISCAL_ENABLED=0
ARCA_PRODUCCION_CONFIRMADA=NO
ARCA_CUIT=CUIT_DEL_EMISOR_11_DIGITOS
ARCA_PUNTO_VENTA=5
ARCA_P12_BASE64=CONTENIDO_P12_CODIFICADO_EN_BASE64
ARCA_P12_PASSWORD=CLAVE_DEL_P12
ARCA_RAZON_SOCIAL=CONFITERIA SAN MARTIN
ARCA_DOMICILIO=DOMICILIO_FISCAL_COMPLETO
ARCA_CONDICION_IVA=RESPONSABLE INSCRIPTO
ARCA_INGRESOS_BRUTOS=INSCRIPCION_IIBB
ARCA_INICIO_ACTIVIDADES=MM/AAAA
TICKETERA_PRINT_TOKEN=TOKEN_LARGO_Y_PRIVADO_IGUAL_EN_PC_Y_RENDER
```

- `ARCA_ENV=homologacion` lleva las solicitudes al entorno de pruebas.
- Para producción: `ARCA_ENV=produccion`, `ARCA_FISCAL_ENABLED=1` y `ARCA_PRODUCCION_CONFIRMADA=SI`, **solo tras completar pruebas fiscales y confirmar permisos**.
- Generar BASE64 de un P12 desde PowerShell **en la PC** (no compartir su contenido):
  ` [Convert]::ToBase64String([System.IO.File]::ReadAllBytes('C:\ruta\certificado.p12')) `
- No añadir estas variables al código fuente.

## Rutas nuevas

- `POST /salon/fiscal/emitir-manual/` con sesión de panel y CSRF. JSON: `borrador_id`, `confirmacion='FACTURAR_CON_ASTERISCO'`, `iva_21_confirmado=true`.
- `POST /salon/fiscal/consultar/<factura_id>/` con sesión+CSRF: intenta recuperar una autorización ya existente. **No crea ni reenvía facturas.**
- `GET /api/tickets-fiscales-pendientes/`, cabecera `X-Ticketera-Token`.
- `POST /api/tickets-fiscales-confirmar/<factura_id>/`, cabecera `X-Ticketera-Token`.

## Pruebas sin ARCA

`python extras_test_wsfe_offline.py` desde el directorio del proyecto. Son 6 pruebas de XML/IVA/QR/guardia de producción; todas simuladas y no emiten comprobantes.

## Referencias oficiales

- https://www.arca.gob.ar/ws/documentacion/wsaa.asp
- https://www.arca.gob.ar/ws/documentacion/ws-factura-electronica.asp
- https://www.afip.gob.ar/fe/qr/

**Estado de entrega:** fuente y migración preparadas, pruebas unitarias SOAP simuladas superadas; falta validar homologación con certificado autorizado, el cableado fiscal de los importes y la impresión de la ticketera real. No desplegado en Render.
