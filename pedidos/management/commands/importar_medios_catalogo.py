import hashlib
import json
from pathlib import Path

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import File
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from pedidos.models import Producto
from sf_neon_media.storage import NeonCatalogStorage, validar_nombre


class Command(BaseCommand):
    help = "Restore product images at their existing keys in the PostgreSQL media store."

    def add_arguments(self, parser):
        parser.add_argument("root", type=Path)
        parser.add_argument("--target-database", required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        root = options["root"].resolve()
        storage = Producto._meta.get_field("imagen").storage
        if (not root.is_dir() or connection.vendor != "postgresql"
                or not isinstance(storage, NeonCatalogStorage)
                or connection.settings_dict["NAME"] != options["target_database"]):
            raise CommandError("Confirm a migrated PostgreSQL destination and a private media directory.")

        from sf_neon_media.models import StoredMedia

        imported = verified = 0
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != options["target_database"]:
                raise CommandError("Unexpected database.")
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            for model in (Producto, StoredMedia):
                cursor.execute(f"LOCK TABLE {connection.ops.quote_name(model._meta.db_table)} IN SHARE ROW EXCLUSIVE MODE")
            names = Producto.objects.exclude(imagen="").exclude(imagen=None).order_by("imagen")
            for key in names.values_list("imagen", flat=True).distinct():
                try:
                    key = validar_nombre(key)
                    path = (root / key).resolve(strict=True)
                    if not path.is_relative_to(root):
                        raise CommandError("A product image points outside the backup.")
                    with path.open("rb") as source:
                        digest = hashlib.file_digest(source, "sha256").hexdigest()
                        if not storage.exists(key):
                            source.seek(0)
                            if storage.save(key, File(source)) != key:
                                raise CommandError("The storage changed a product image key.")
                            imported += 1
                    with storage.open(key, "rb") as stored:
                        if hashlib.file_digest(stored, "sha256").hexdigest() != digest:
                            raise CommandError("An image already exists with different content.")
                    verified += 1
                except (OSError, ValueError, SuspiciousFileOperation) as exc:
                    raise CommandError(f"Cannot verify product image {verified + 1}: {type(exc).__name__}.") from None
            if not options["apply"]:
                transaction.set_rollback(True)
        self.stdout.write(json.dumps({
            "committed": options["apply"], "imported": imported, "verified": verified,
        }))
