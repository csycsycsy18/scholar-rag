"""Small driver boundary. All application SQL uses bound values; DDL is bundled."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..config import PROFILES, Settings, UserError, require

MIGRATIONS = Path(__file__).parent.parent / "migrations"
APP_ID = 0x53435247


class Database:
    def __init__(self, raw: Any, postgres: bool):
        self.raw = raw
        self.postgres = postgres

    def execute(self, sql: str, values=()):
        # Application statements use ? placeholders and no literal question marks.
        if self.postgres:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, values)

    def many(self, sql: str, rows):
        if self.postgres:
            with self.raw.cursor() as cursor:
                cursor.executemany(sql.replace("?", "%s"), rows)
        else:
            self.raw.executemany(sql, rows)

    def all(self, sql: str, values=()) -> list[dict]:
        return [dict(r) for r in self.execute(sql, values).fetchall()]

    def one(self, sql: str, values=()) -> dict | None:
        row = self.execute(sql, values).fetchone()
        return dict(row) if row is not None else None

    def must(self, sql: str, values=()) -> dict:
        r = self.one(sql, values)
        if r is None:
            raise UserError("No matching record in the selected profile")
        return r

    def scalar(self, sql: str, values=()):
        return next(iter(self.must(sql, values).values()))

    def schema(self, initialize: bool) -> None:
        if self.postgres:
            if initialize:
                self.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
                self.execute("CREATE SCHEMA IF NOT EXISTS scholar")
            self.execute("SET LOCAL search_path TO scholar,pg_catalog")
            require(
                self.scalar("SELECT current_schema()") == "scholar",
                "Run init on an empty ScholarRAG profile",
            )
            tables = {
                x["tablename"]
                for x in self.all(
                    "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname='scholar'"
                )
            }
        else:
            tables = {
                x["name"] for x in self.all("SELECT name FROM sqlite_master WHERE type='table'")
            }
            ident = self.scalar("PRAGMA application_id")
            require(
                (not tables and initialize and ident == 0) or ident == APP_ID,
                "Expected a ScholarRAG demo database",
            )
            if initialize and not tables:
                self.execute(f"PRAGMA application_id={APP_ID}")
        if "schema_revisions" not in tables:
            require(initialize and not tables, "Unrecognized or uninitialized schema")
            self.execute(
                "CREATE TABLE schema_revisions(version TEXT PRIMARY KEY, digest TEXT NOT NULL)"
            )
        versions = {
            r["version"]: r["digest"]
            for r in self.all("SELECT version,digest FROM schema_revisions")
        }
        paths = sorted(MIGRATIONS.glob("[0-9]*.sql"))
        require(
            paths and sorted(versions) == [p.stem for p in paths[: len(versions)]],
            "Migration order or version mismatch",
        )
        for file in paths:
            content = file.read_text(encoding="utf-8").replace("\r\n", "\n")
            digest = hashlib.sha256(content.encode()).hexdigest()
            if file.stem in versions:
                require(
                    versions[file.stem] == digest, "Applied migration changed. Use a new migration."
                )
                continue
            require(initialize, "Pending migrations. Run init explicitly.")
            template = content.replace("{{bytes}}", "bytea" if self.postgres else "BLOB").replace(
                "{{vector}}", "public.vector" if self.postgres else "TEXT"
            )
            # Each migration contains plain DDL only; no stored procedures or embedded semicolons.
            for statement in template.split(";"):
                if statement.strip():
                    self.execute(statement.strip())
            self.execute("INSERT INTO schema_revisions VALUES(?,?)", (file.stem, digest))


def _postgres(settings: Settings):
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise UserError("Install the postgres extra") from exc
    name, port = PROFILES[settings.profile]
    password = os.environ.get(f"SCHOLAR_{settings.profile.upper()}_PASSWORD")
    require(name and password, "The chosen local database requires an explicit profile password")
    require(
        not any(os.environ.get(k) for k in ("PGSERVICE", "PGHOSTADDR", "PGOPTIONS")),
        "Unset inherited PostgreSQL routing options for this process",
    )
    return psycopg.connect(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=port,
        dbname=name,
        user="scholar",
        password=password,
        connect_timeout=4,
        application_name="scholar-rag",
        autocommit=True,
        row_factory=dict_row,
    )


@contextmanager
def connect(settings: Settings, *, write=False, initialize=False, rollback=False):
    """One action, one transaction. A preview never creates any database."""
    pg = settings.profile != "demo"
    write = bool(write or initialize)
    raw: Any = None
    try:
        if pg:
            raw = _postgres(settings)
        else:
            path = settings.db_path
            require(not path.is_symlink(), "Refusing a symlinked store")
            if initialize:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            else:
                require(path.is_file(), "Run demo or init first")
            mode = "rwc" if initialize else "rw" if write else "ro"
            raw = sqlite3.connect(
                path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=5, isolation_level=None
            )
            raw.row_factory = sqlite3.Row
            raw.execute("PRAGMA foreign_keys=ON")
        db = Database(raw, pg)
        if pg:
            db.execute("BEGIN" if write else "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
            require(
                db.scalar("SELECT current_database()") == PROFILES[settings.profile][0],
                "Database identity mismatch",
            )
            db.execute("SET LOCAL lock_timeout='5s'")
            db.execute("SET LOCAL statement_timeout='30s'")
            if write:
                db.execute("SELECT pg_advisory_xact_lock(7140219)")
        else:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        db.schema(initialize)
        yield db
        db.execute("ROLLBACK" if rollback else "COMMIT")
    except Exception as exc:
        if isinstance(exc, sqlite3.Error) or type(exc).__module__.startswith("psycopg"):
            raise UserError(
                "Database action failed; verify the isolated profile and inspect state before retrying"
            ) from exc
        raise
    finally:
        if raw is not None:
            # Both drivers discard any uncommitted work on close.
            raw.close()
