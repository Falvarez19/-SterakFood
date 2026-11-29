STERAKFOOD 6F.12F R1 - AUDITORIA / PREPARACION DE COBROS
=========================================================

OBJETIVO
Preparar cobros Web + Desktop sin habilitarlos antes de tener garantias
contra ventas duplicadas o mesas liberadas sin un cobro registrado.

ESTADO
Este paquete NO habilita cobros cruzados. El bloqueo de 6F.12E
permanece activo. No instala migraciones, no modifica codigo Django,
no modifica ventas ni mesas en Neon, ni cambia configuracion ni envia
ventas. Las consultas autenticadas pueden actualizar fechas tecnicas
de ultimo acceso en el servidor.

QUE SI HACE
- Detecta si Desktop esta usando SQLite y el piloto 6F.12E.
- Genera un respaldo CONSISTENTE de SQLite (usando sqlite3.backup)
  y verifica la integridad, no un archivo copiado en caliente.
- Verifica via GET autenticados si Neon responde a 6E y 6F.12E.
- Revisa conflictos pendientes, mesas, mapeo local/remoto de productos.
- Cuenta las ventas locales y eventos 6E; advierte que 6E solo crea
  registros espejo en Neon, no una venta contabilizada en Pedido.
- Comprueba que los bloqueos de cobro del piloto sigan presentes.
- Produce un informe en diagnosticos_6f12f/auditoria_*.json.

INSTALACION
1. Extraer Sterak_6F12F_R1 dentro de la carpeta del proyecto:
      F:\Python cositas\-SterakFood\Sterak_6F12F_R1
2. NO es necesario cerrar Desktop para consultar o respaldar SQLite;
   pero conviene hacerlo para obtener un diagnostico estable.
3. Abrir 20_AUDITAR_COBROS_6F12F.cmd.
   Alternativa PowerShell desde la carpeta del proyecto:
      python .\Sterak_6F12F_R1\auditar_cobros_6f12f.py
4. Esperar la linea 6F12F_R1_AUDITORIA_TERMINADO y revisar el informe.

IMPORTANTE
Los reportes son tecnicos; pueden incluir estados y cantidades del
negocio. Compartir el reporte solo con soporte de confianza.
Nunca compartir secret.key, config.json, bases SQLite ni tokens.

ALCANCE DE LA SIGUIENTE IMPLEMENTACION (R2)
1. Modelo de liquidacion en Neon con id unico por cobro y firma del payload.
2. El mismo commit SQL debe crear Pedido/DetallePedido, actualizar la
   comanda compartida, y grabar acuse/idempotencia.
3. API autenticada por equipo; no compartir credenciales de PostgreSQL.
4. Cobros Desktop online contra Neon con respuesta confirmada y version CAS.
5. Cobros Desktop offline guardados LOCALMENTE y marcados 'pendiente de
   conciliacion'; NO reabrir ni reimportar esa mesa desde la nube.
6. Al recuperar conexion, reconciliar con Neon usando el MISMO UUID.
   Una venta conflictiva se detiene y se examina, no se duplica.
7. Cuentas corrientes requieren mapeo de clientes y saldo central por
   operacion. Facturacion ARCA sigue siendo manual e independiente.
8. Probar reintento, doble clic, respuesta perdida, otra caja activa,
   reinicio, desconexion, conflicto de producto y version de mesa.

NEON COMO FUENTE CENTRAL
Para venta online, Neon sera la fuente de verdad. Desktop seguira usando
SQLite como soporte offline, no como una segunda verdad de cobros finales.

LIMITACION INEVITABLE EN MODO OFFLINE
Si dos terminales aisladas cobran fisicamente la misma mesa, no es posible
garantizar en el momento que no ocurrio un doble cobro: hace falta un
proceso de conciliacion. La nube debe rechazar duplicados, conservar el
registro local y exigir revision, nunca ignorar el conflicto.
