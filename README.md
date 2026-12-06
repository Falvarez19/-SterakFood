# Buffet Club San Martín

![Escudo de Buffet Club San Martín](pedidos/static/img/logo.png)

Sistema de gastronomía de SM. Django sirve la carta pública, el panel de operaciones y **SM Gestión**, la aplicación instalable para propietarios. La caja de Salón y Foodtruck también puede operar desde Desktop con SQLite. Render y Neon guardan los datos centrales.

![SM Gestión, datos ficticios de la instancia de ensayo](docs/capturas/gestion-inicio.png)

## Funciones y estado

| Área | Alcance |
| --- | --- |
| Carta pública | Buffet, Foodtruck, categorías, precios, Wi-Fi y pedidos según mostrador |
| Operación | Salón POS, mozos, cuentas, historial, caja del Foodtruck, preparación e impresión |
| Apariencia | Logos, tipos de letra, fondos, temas, densidad y distribuciones |
| Gestión | Inicio móvil, consultas, comprobantes por WhatsApp, sesiones, contingencia y Web Push configurable |
| Desktop | SQLite, sincronización, cajas separadas por perfil e impresión local |
| Pendientes de verificación física | Instalación y push en teléfonos reales, impresoras físicas y operación fiscal externa |

## Pedidos de la carta

Los pedidos en efectivo pasan por WhatsApp y esperan la aceptación del personal. Para Mercado Pago, la preparación empieza después de verificar la acreditación. La [guía de pedidos online](docs/PEDIDOS_ONLINE.md) detalla la configuración, los estados y la coordinación con cocina y caja.

## Desarrollo en Windows

En PowerShell, desde el clon de SisteMaSM:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SECRET_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:DEBUG = 'True'
$env:STERAK_PRODUCTION = '0'
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Usá una carpeta de desarrollo independiente. Entrá a `http://127.0.0.1:8000/gestion/` con ese usuario. El comando `createsuperuser` crea una cuenta administrativa individual. El PIN operativo se configura por entorno y se usa para Salón POS.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe frontend/versionar_estaticos.py
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py test --noinput
```

## Estructura

| Ruta | Responsabilidad |
| --- | --- |
| `SisPedidos/`, `PedidosSM/` | Ajustes compartidos, ajustes Desktop y entrada WSGI de Render |
| `pedidos/` | Catálogo, pedidos, ventas, Salon POS, comprobantes y SM Gestión |
| `marca/` | Apariencia, acceso individual, identidad e infraestructura del manifest |
| `desktop6c/`, `desktop6d/`, `desktop6e/` | Instalación, impresión, operación local y protocolos de sincronización |
| `frontend/design-system/` | Fuentes y componentes editables de Sterak UI |
| `frontend/pruebas/`, `tests/`, pruebas Django | Verificación funcional, visual y de contratos |
| `docs/` | Guías de instalación, operación, pruebas y entrega |

## Documentación

- [Arquitectura y desarrollo](docs/ARQUITECTURA.md)
- [Instalación, Render, Neon, respaldos y rollback](docs/INSTALACION.md)
- [Desktop, impresoras, sincronización e instalador](docs/ESCRITORIO.md)
- [SM Gestión, PWA y Web Push](docs/PWA.md)
- [Manual de uso y contingencia](docs/MANUAL_DE_USUARIO.md)
- [Pruebas y auditoría](docs/PRUEBAS.md)
- [Manual integral PDF](docs/manuales/Manual_Integral_Buffet_Club_San_Martin.pdf)
- [Informe técnico PDF](docs/manuales/Informe_Tecnico_Auditoria_Sterak_UI.pdf)

La versión de esta entrega se prepara en `desarrollo/sm-gestion-entrega-final`. Las variables de referencia están en [`.env.example`](.env.example). Consultá [Seguridad](SECURITY.md) antes de configurar credenciales o habilitar notificaciones.
