"""The files in migrations/ build our tables. Each file must work, and so must its way back."""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

ADMIN_DATABASE_URL = os.environ["ADMIN_DATABASE_URL"]
MIGRATIONS = Path("migrations")


def contents(database: str) -> set[str]:
    with psycopg.connect(make_conninfo(ADMIN_DATABASE_URL, dbname=database)) as connection:
        rows = connection.execute(
            "select tablename from pg_tables where schemaname = 'public'"
            " union all select proname from pg_proc where pronamespace = 'public'::regnamespace"
        ).fetchall()
    return {name for (name,) in rows} - {"schema_migrations"}  # dbmate's own list of finished files


def test_migrations_go_up_and_down(empty_database: str, dbmate: Callable[[str, str], None]) -> None:
    dbmate("migrate", empty_database)
    assert contents(empty_database) == {"tenants", "runs", "events", "blobs", "app_now"}

    for _ in MIGRATIONS.glob("*.sql"):
        dbmate("rollback", empty_database)
    assert contents(empty_database) == set()


def schema(database: str) -> list[str]:
    """Every table, rule and right of a database, as SQL."""
    in_postgres = ["docker", "compose", "exec", "-T", "postgres", "sh", "-c"]
    dump_schema = 'pg_dump --schema-only -U "$POSTGRES_USER" "$0"'
    dump = subprocess.run(  # noqa: S603 - the command is our own fixed text
        [*in_postgres, dump_schema, database], capture_output=True, text=True, check=True
    ).stdout
    random_lines = ("\\restrict", "\\unrestrict")  # pg_dump puts a new word in them each time
    return [line for line in dump.splitlines() if not line.startswith(random_lines)]


def test_each_way_back_restores_everything(empty_database: str) -> None:
    address = make_conninfo(ADMIN_DATABASE_URL, dbname=empty_database)
    with psycopg.connect(address, autocommit=True) as admin:

        def run(statements: str) -> None:
            with admin.transaction():
                admin.execute(statements.encode())

        for file in sorted(MIGRATIONS.glob("*.sql")):
            up, down = file.read_text().split("-- migrate:down")
            before = schema(empty_database)
            run(up)
            run(down)
            assert schema(empty_database) == before, file.name
            run(up)  # again, because the next file needs it
