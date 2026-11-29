"""Diagnóstico de solo lectura de una mesa; jamás procesa un pago."""
from django.core.management.base import BaseCommand, CommandError
from desktop6e.preflight_cobro_6f12f import PreflightNoListo, revisar_mesa

class Command(BaseCommand):
    help = '6F12F R3: comprobar una mesa contra Neon sin cobrar ni modificar ventas.'

    def add_arguments(self, parser):
        parser.add_argument('--mesa', required=True, help='Mesa de prueba, por ejemplo 7')

    def handle(self, *args, **options):
        self.stdout.write('=== 6F.12F R3: PREFLIGHT DE SOLO LECTURA ===')
        try:
            info = revisar_mesa(options['mesa'])
        except PreflightNoListo as exc:
            raise CommandError('No apto para cobrar: ' + str(exc)) from exc
        self.stdout.write('[OK] Mesa %s, %s renglones, $%s' % (
            info['mesa'], info['cantidad_renglones'], info['total']))
        self.stdout.write('[OK] Version Neon %s / SQLite %s' % (
            info['version_neon'], info['version_sqlite']))
        self.stdout.write('[OK] Equipo, catálogo y comanda conciliados')
        self.stdout.write('COBROS: BLOQUEADOS. No se generó venta, deuda ni CAE.')
        self.stdout.write('6F12F_R3_PREFLIGHT_OK_SIN_COBROS')
