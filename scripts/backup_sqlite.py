"""Create and verify a consistent SQLite backup outside the Git workspace."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def backup(source, destination):
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if not source.is_file() or destination.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Use a database file and a private destination outside the workspace.")
    with destination.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(destination)) as copy:
                original.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise ValueError("The backup failed SQLite integrity_check.")
                if copy.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise ValueError("The backup has unresolved foreign-key violations.")
        with destination.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return {
            "file": destination.name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "bytes": destination.stat().st_size,
            "sha256": digest,
            "integrity_check": "ok",
            "foreign_key_check": "ok",
        }
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(backup(args.source, args.destination), indent=2))


if __name__ == "__main__":
    main()
