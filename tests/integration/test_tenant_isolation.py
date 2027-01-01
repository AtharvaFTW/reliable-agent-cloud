"""Tenants are separate, also when our own code makes a mistake. Postgres hides the other rows."""

from collections.abc import Callable, Iterator
from typing import LiteralString
from uuid import UUID

import pytest
from psycopg import Connection, sql
from psycopg.errors import InsufficientPrivilege, InvalidTextRepresentation, UndefinedObject

# Maya and Omar each have a run. Without Omar's run, there is nothing to hide.
pytestmark = pytest.mark.usefixtures("mayas_run", "omars_run")

# This is how Postgres writes current_setting('app.tenant_id')::uuid
THE_TENANT = "(current_setting('app.tenant_id'::text))::uuid"


@pytest.fixture
def new_connection(connect_app: Callable[[None], Connection]) -> Iterator[Connection]:
    """The app's login, before it says which tenant it works for."""
    with connect_app(None) as connection:
        yield connection


def test_i8_app_login_obeys_row_security(app: Connection, maya: UUID) -> None:
    # No WHERE, on purpose. The app works for Maya, so it must not touch Omar's run.
    assert app.execute("select tenant_id from runs").fetchall() == [(maya,)]
    assert app.execute("update runs set status = 'cancelled', ready_at = null").rowcount == 1


def test_i8_every_tenant_table_has_row_security(admin: Connection) -> None:
    open_tables = admin.execute(
        "select tablename from pg_tables"
        " where schemaname not in ('pg_catalog', 'information_schema') and not rowsecurity"
    ).fetchall()
    assert open_tables == [("schema_migrations",)]  # dbmate's own list. The app cannot read it


def test_i8_no_second_policy_opens_a_table(admin: Connection) -> None:
    # A restrictive policy can only hide more rows, so it is not in this list.
    policies = admin.execute(
        "select tablename, qual, with_check from pg_policies"
        " where permissive = 'PERMISSIVE' order by tablename"
    ).fetchall()
    assert policies == [  # None: the same policy also checks new rows
        ("blobs", f"(tenant_id = {THE_TENANT})", None),
        ("events", f"(tenant_id = {THE_TENANT})", None),
        ("runs", f"(tenant_id = {THE_TENANT})", None),
        ("tenants", f"(id = {THE_TENANT})", None),
    ]


def test_i8_no_view_or_function_skips_row_security(admin: Connection) -> None:
    # We have none. If we need a view later, make it with security_invoker and name it here.
    found = admin.execute(
        "select viewname from pg_views where schemaname not in ('pg_catalog', 'information_schema')"
        " union all select matviewname from pg_matviews"
        " union all select proname from pg_proc"
        " where prosecdef and pronamespace <> 'pg_catalog'::regnamespace"
    ).fetchall()
    assert found == []


def test_i8_reused_connection_forgets_the_tenant(new_connection: Connection, maya: UUID) -> None:
    with new_connection.transaction():
        new_connection.execute("select set_config('app.tenant_id', %s, true)", [str(maya)])
        assert new_connection.execute("select name from tenants").fetchall() == [("maya",)]

    with pytest.raises(InvalidTextRepresentation):  # the tenant is an empty text now
        new_connection.execute("select name from tenants")


@pytest.mark.parametrize(
    "insert",
    [
        "insert into runs (id, tenant_id, harness_version, token_limit)"
        " values (gen_random_uuid(), %(omar)s, 'v11', 10000)",
        "insert into events (tenant_id, run_id, seq, type, data)"
        " values (%(omar)s, %(omars_run)s, 1, 'run_created', '{}')",
        "insert into blobs (tenant_id, hash, content) values (%(omar)s, 'a91f', 'yes')",
    ],
    ids=["runs", "events", "blobs"],
)
def test_i8_cannot_write_as_another_tenant(
    app: Connection, omar: UUID, omars_run: UUID, insert: LiteralString
) -> None:
    with pytest.raises(InsufficientPrivilege, match="row-level security"):
        app.execute(insert, {"omar": omar, "omars_run": omars_run})


@pytest.mark.parametrize("table", ["tenants", "runs", "events", "blobs"])
def test_i8_no_tenant_is_an_error(new_connection: Connection, table: str) -> None:
    with pytest.raises(UndefinedObject, match=r"app\.tenant_id"):
        new_connection.execute(sql.SQL("select from {}").format(sql.Identifier(table)))
