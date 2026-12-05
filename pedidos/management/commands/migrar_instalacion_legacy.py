"""Copy verified legacy PostgreSQL tables into a migrated SterakFood database."""

import json
import os
from contextlib import closing

import psycopg2
from psycopg2.extras import RealDictCursor
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections, transaction
from django.db.migrations.executor import MigrationExecutor


TABLES = (
    "auth_user", "auth_group", "auth_user_groups",
    "auth_group_permissions", "auth_user_user_permissions",
    "pedidos_categoria", "pedidos_puntoventa", "pedidos_mozo",
    "pedidos_producto", "pedidos_producto_puntos_venta",
    "pedidos_configuracion", "pedidos_configuracionfiscal",
    "pedidos_configuracionimpresoraspos", "pedidos_cortehistorialventas",
    "pedidos_pedido", "pedidos_detallepedido", "pedidos_pedidoparallevar",
    "pedidos_cuentacorriente",
    "pedidos_movimientocuentacorriente", "pedidos_comprobantecuentacorriente",
    "pedidos_impresioncomprobantecuenta", "pedidos_borradorfiscal",
    "pedidos_facturafiscal", "pedidos_estadosyncqr", "pedidos_pedidoqrremoto",
    "pedidos_respaldomesaslocal", "pedidos_eventosyncpos", "pedidos_opinioncliente",
)
ARCHIVED = {
    "django_migrations", "django_session", "django_admin_log",
    "django_content_type", "auth_permission",
}
REQUIRES_CONVERSION = {"pedidos_perfilarcaweb", "pedidos_estadoimpresionsector"}
PERMISSION_TABLES = {"auth_group_permissions", "auth_user_user_permissions"}
TOTALS = {
    "pedidos_pedido": "total",
    "pedidos_movimientocuentacorriente": "monto",
    "pedidos_facturafiscal": "total",
    "pedidos_pedidoqrremoto": "total",
}


class Command(BaseCommand):
    help = "Reconcile a legacy PostgreSQL snapshot against a dedicated migrated destination."

    def add_arguments(self, parser):
        parser.add_argument("--source-database", required=True)
        parser.add_argument("--target-database", required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        target = connections["default"]
        source_url = os.environ.get("STERAK_LEGACY_DATABASE_URL")
        source_name = options["source_database"]
        target_name = options["target_database"]
        if not source_url or target.vendor != "postgresql" or source_name == target_name:
            raise CommandError("Configure two distinct PostgreSQL databases and confirm their names.")
        if target.settings_dict["NAME"] != target_name:
            raise CommandError("DATABASE_URL does not match the confirmed target name.")

        models = {
            model._meta.db_table: model
            for model in apps.get_models(include_auto_created=True)
        }
        try:
            with closing(psycopg2.connect(source_url)) as source:
                source.set_session(isolation_level="REPEATABLE READ", readonly=True)
                with source.cursor(cursor_factory=RealDictCursor) as legacy:
                    legacy.execute("SELECT current_database() AS name")
                    if legacy.fetchone()["name"] != source_name:
                        raise CommandError("The legacy connection does not match the confirmed name.")
                    migrations = MigrationExecutor(target)
                    if migrations.migration_plan(migrations.loader.graph.leaf_nodes()):
                        raise CommandError("Apply SterakFood migrations to the dedicated target first.")
                    report = self.reconcile(legacy, target, models, options["apply"])
        except (psycopg2.Error, DatabaseError, ValueError, TypeError) as exc:
            code = getattr(getattr(exc, "__cause__", None) or exc, "pgcode", None)
            raise CommandError(f"Transfer aborted ({type(exc).__name__}, SQLSTATE {code or 'n/a'}).") from None
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, default=str))

    def reconcile(self, legacy, target, models, apply):
        legacy.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """)
        present = {row["table_name"] for row in legacy}
        required = set(TABLES) | ARCHIVED | REQUIRES_CONVERSION
        if present != required:
            raise CommandError(f"Unreviewed schema: missing={sorted(required-present)}, extra={sorted(present-required)}.")
        archived = {}
        for table in sorted(ARCHIVED | REQUIRES_CONVERSION):
            legacy.execute(f"SELECT count(*) AS count FROM public.{table}")
            archived[table] = legacy.fetchone()["count"]
        pending = {table: archived[table] for table in sorted(REQUIRES_CONVERSION) if archived[table]}
        if pending:
            raise CommandError(f"Legacy records require an explicit conversion: {pending}.")

        quote = target.ops.quote_name
        report = {"committed": apply, "archived_in_source": archived, "tables": {}}
        with transaction.atomic(using=target.alias), target.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != target.settings_dict["NAME"]:
                raise CommandError("The live target connection does not match its configured name.")
            locks = ", ".join(f"public.{quote(table)}" for table in sorted(TABLES))
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute(f"LOCK TABLE {locks} IN SHARE ROW EXCLUSIVE MODE")
            permissions = self.permissions(legacy, cursor)
            for table in TABLES:
                report["tables"][table] = self.copy_table(
                    legacy, cursor, target, table, models[table], permissions
                )
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            if apply:
                for table in TABLES:
                    self.advance_sequence(cursor, quote, table)
            else:
                transaction.set_rollback(True, using=target.alias)
        return report

    def permissions(self, legacy, cursor):
        legacy.execute("""
            SELECT p.id, c.app_label, c.model, p.codename
            FROM public.auth_permission p JOIN public.django_content_type c
            ON c.id = p.content_type_id
        """)
        old = {row["id"]: (row["app_label"], row["model"], row["codename"]) for row in legacy}
        cursor.execute("""
            SELECT p.id, c.app_label, c.model, p.codename
            FROM public.auth_permission p JOIN public.django_content_type c
            ON c.id = p.content_type_id
        """)
        current = {(app, model, code): pk for pk, app, model, code in cursor}
        return {pk: current[key] for pk, key in old.items() if key in current}

    def copy_table(self, legacy, cursor, target, table, model, permissions):
        quote = target.ops.quote_name
        relation = f"public.{quote(table)}"
        legacy.execute(f"SELECT * FROM {relation} ORDER BY id")
        columns = {column.name for column in legacy.description}
        fields = {field.column: field for field in model._meta.local_concrete_fields}
        unknown = columns - fields.keys()
        if unknown or "id" not in columns:
            raise CommandError(f"Incompatible columns in {table}: {sorted(unknown)}.")
        required = {
            name for name, field in fields.items()
            if name not in columns and not field.null and not field.has_default()
        }
        if required:
            raise CommandError(f"Missing required columns in {table}: {sorted(required)}.")

        names = tuple(fields)
        identifiers = ", ".join(map(quote, names))
        compared = tuple(name for name in names if name in columns)
        compared_identifiers = ", ".join(map(quote, compared))
        # Cast the comparison values without length or precision modifiers,
        # so comparing an existing row cannot truncate or round source data.
        comparison_types = {
            name: fields[name].db_type(target).split("(", 1)[0] for name in compared
        }
        comparisons = " AND ".join(
            f"dest.{quote(name)} IS NOT DISTINCT FROM src.{quote(name)}" for name in compared
        )
        insert_row = "(" + ", ".join(["%s"] * len(names)) + ")"
        compare_row = "(" + ", ".join(f"%s::{comparison_types[name]}" for name in compared) + ")"
        added = 0
        count = 0
        while rows := legacy.fetchmany(64):
            batch = []
            for row in rows:
                if table in PERMISSION_TABLES:
                    if row["permission_id"] not in permissions:
                        raise CommandError(f"Incompatible permission assignment in {table}.")
                    row["permission_id"] = permissions[row["permission_id"]]
                batch.append({
                    name: field.get_db_prep_save(
                        row[name] if name in columns else field.get_default(), target
                    )
                    for name, field in fields.items()
                })
            count += len(batch)
            insert_values = ", ".join([insert_row] * len(batch))
            cursor.execute(
                f"INSERT INTO {relation} ({identifiers}) VALUES {insert_values} ON CONFLICT (id) DO NOTHING",
                [row[name] for row in batch for name in names],
            )
            added += cursor.rowcount
            compare_values = ", ".join([compare_row] * len(batch))
            cursor.execute(
                f"SELECT count(*) FROM {relation} AS dest "
                f"JOIN (VALUES {compare_values}) AS src ({compared_identifiers}) "
                f"ON dest.id = src.id WHERE {comparisons}",
                [row[name] for row in batch for name in compared],
            )
            if cursor.fetchone()[0] != len(batch):
                raise CommandError(f"Destination values differ from source in {table}.")

        amount = TOTALS.get(table)
        aggregate = f", COALESCE(SUM({quote(amount)}), 0)" if amount else ""
        cursor.execute(f"SELECT count(*){aggregate} FROM {relation}")
        target_count, *target_total = cursor.fetchone()
        if target_count != count:
            raise CommandError(f"Destination contains additional rows in {table}.")
        result = {"source": count, "target": target_count, "inserted": added}
        if amount:
            legacy.execute(f"SELECT COALESCE(SUM({quote(amount)}), 0) AS total FROM {relation}")
            source_total = legacy.fetchone()["total"]
            if source_total != target_total[0]:
                raise CommandError(f"Monetary totals differ in {table}.")
            result.update(source_total=source_total, target_total=target_total[0])
        return result

    def advance_sequence(self, cursor, quote, table):
        cursor.execute("""
            SELECT n.nspname, c.relname, s.seqstart
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_sequence s ON s.seqrelid = c.oid
            WHERE c.oid = pg_get_serial_sequence(%s, 'id')::regclass
        """, [f"public.{table}"])
        sequence = cursor.fetchone()
        if sequence:
            schema, name, start = sequence
            cursor.execute(f"SELECT MAX(id) FROM public.{quote(table)}")
            max_id = cursor.fetchone()[0]
            qualified = f"{quote(schema)}.{quote(name)}"
            cursor.execute(f"SELECT last_value, is_called FROM {qualified}")
            current, used = cursor.fetchone()
            minimum = max(start, current + int(used), (max_id or 0) + 1)
            cursor.execute(f"ALTER SEQUENCE {qualified} RESTART WITH {int(minimum)}")
