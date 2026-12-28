"""Fingerprint an offline PostgreSQL database and document root for restore comparison."""

import hashlib
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql


def manifest(url: str, root: Path) -> dict:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a document directory")
    tables = {}
    files = {}
    with psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://", 1)
    ) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        for (name,) in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        ):
            digest = hashlib.sha256()
            query = sql.SQL(
                'SELECT row_to_json(t)::text FROM public.{} t ORDER BY row_to_json(t)::text COLLATE "C"'
            ).format(sql.Identifier(name))
            count = 0
            with conn.cursor(name="rows") as rows:
                rows.execute(query)
                for (row,) in rows:
                    count += 1
                    digest.update(row.encode() + b"\n")
            tables[name] = {"rows": count, "sha256": digest.hexdigest()}
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError("Unexpected symbolic link in document store")
            if path.is_file():
                with path.open("rb") as data:
                    files[path.relative_to(root).as_posix()] = hashlib.file_digest(
                        data, "sha256"
                    ).hexdigest()
        missing = sum(
            1
            for (path,) in conn.execute("SELECT file_path FROM public.document")
            if path not in files
        )
        if missing:
            raise ValueError(f"{missing} referenced documents missing from storage")
    return {"tables": tables, "files": files}


if __name__ == "__main__":
    sys.stdout.write(
        json.dumps(
            manifest(os.environ["DATABASE_URL"], Path(os.environ["STORAGE_BASE_DIR"])),
            sort_keys=True,
            indent=2,
        )
    )
