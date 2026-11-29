SterakFood 6F.12E — PILOTO DE COMANDAS DESKTOP <-> NEON
========================================================
OBJETIVO: agregar/editar comandas desde Desktop y Web mientras las cajas estan conectadas.

LIMITES IMPORTANTES:
- NO habilita cobros cruzados. En el piloto los cobros de mesas 6F.12E se bloquean
  expresamente para evitar ventas duplicadas. El modulo de cobros y offline
  con conciliacion comercial sigue pendiente (6F.12F).
- Sin Internet, Desktop puede preparar comandas en SQLite; al regresar,
  cualquier cambio incompatible sobre la misma mesa queda en CONFLICTO:
  NO se sobreescribe ni se fusiona automaticamente.
- NO copiar ni borrar archivos sqlite; NO limpiar localStorage del navegador.
- No habilitar en un restaurante en operacion real antes de probar con mesas vacias.

INSTALACION: extraer este ZIP junto a manage.py y ejecutar
  12_INSTALAR_6F12E_PILOTO.cmd
Luego correr:
  13_COMPROBAR_6F12E.cmd
  14_PUBLICAR_6F12E.cmd  (solo despues de los tests, hace git add/commit/push)

Render -> Environment, despues del despliegue y de aplicar migraciones:
  STERAK_6F12E_PILOTO=1
  STERAK_WEB_MESAS_COMPARTIDAS=1
Ambos valores; no alterar DATABASE_URL.

Desktop: esta DESACTIVADO hasta que ejecutes 15_ACTIVAR_DESKTOP_PILOTO.cmd.
Detene Desktop antes de activarlo. El script no toca la base SQLite,
solo guarda una preferencia en config.json (con copia).
Reinicia Desktop desde el lanzador habitual; sincroniza cada 15 segundos.

DESACTIVAR PILOTO: elimina STERAK_6F12E_PILOTO de Render, y en Desktop
cambia 'mesas_bidireccionales_piloto' a false dentro de config.json.
IMPORTANTE: DESACTIVAR NO RESTAURA ESTADOS PREVIOS de Neon.

ESTADO TECNICO: el diseño de snapshot exige conciliacion de cobros para uso
comercial con modo offline. Esta etapa NO asegura prevencion absoluta de
cobro doble offline frente a un cobro web concurrente; por eso se bloquean
cobros desde Desktop en el piloto y los de mesas importadas desde Desktop.
