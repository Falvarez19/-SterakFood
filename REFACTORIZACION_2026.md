# SterakFood — Refactor controlado 2026-11-30

## Cambios reales
- Estilos POS centralizados en `pedidos/static/css/sterakfood.css`; cada sección indica su CSS de origen.
- JavaScript del POS centralizado en `pedidos/static/script/sterakfood.js`; cada bloque conserva su IIFE y su función.
- `salon.html` usa apariencia oscura compacta e inspector derecho en pantallas >=1180px. Mantiene el mismo HTML de operaciones, botones, funciones y atajos (`..`, `//`, `*`, `**`, `F2`). En pantallas pequeñas sigue usando el modal.
- Desktop deja de presentar la mesa vieja desde `localStorage` antes de recibir el GET de SQLite.
- Tras acuse de cobro confirmado de Neon, Desktop deja de emitir un POST local de mesa vacía. Bloquea interacción mientras espera lectura SQLite sin esa mesa. Si no se confirma el cierre, queda bloqueado para evitar doble cobro.
- No se modifican modelos, migraciones, facturación ni tickets. No se tocan los archivos SQLite y Neon operativos.
- Se quitan carpetas de respaldos históricos, el directorio `.git` del paquete de distribución, bases SQLite y CMD de instaladores antiguos. No se elimina código Python del negocio.

## Limitaciones de seguridad
- **No se ha probado con Neon/Render ni con impresoras reales.** Se verificó sintaxis JS/Python y referencias estáticas; probar en entorno de test antes de poner en caja real.
- Los cobros **siguen restringidos por las banderas de piloto** existentes: PC principal y mesa 99. Esta actualización NO los habilita globalmente.
- El histórico central puede mostrar solo 60 ventas. No afirmar unicidad histórica a partir del listado.
- Las páginas Desktop autónomas (`desktop6c`, `desktop6d`) conservan sus CSS/JS separados porque no extienden `pedidos/base.html`. Están en uso y borrarlos rompería vinculación/impresoras.
- El almacenamiento web (`localStorage`) no se limpia de forma general: se rehidrata desde SQLite, para no afectar otras pantallas o negocios.

## Instalación
Aplicar solo los archivos cambiados con `APLICAR_EN_PROYECTO.cmd` incluido en el ZIP de actualización. Crear primero una copia del proyecto completo y de la base local; desplegar código a Render únicamente tras pasar test.
