#!/usr/bin/env bash
set -e
pip install -r requirements.txt
# R25J: gate antes de tocar Neon. El proceso de tests no hereda
# DATABASE_URL, claves de producción, flags fiscales ni tokens.
env -i PATH="$PATH" HOME="${HOME:-/tmp}" SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(60))')" DEBUG=False python manage.py test pedidos.tests_accesos_compactos pedidos.tests_cuentas_modal entregas_r25.tests_ticket_efectivo entregas_r25.tests_pagos entregas_r25.tests_integraciones catalogo_r25.tests desktop6c.tests_owner_identity marca.tests_identidad_negocio pedidos.tests_publicaciones_mostrador pedidos.tests_checkout_online pedidos.tests_validacion_entrada desktop6c.tests_reconexion --noinput --settings=SisPedidos.settings
python manage.py collectstatic --noinput
python manage.py migrate --noinput
