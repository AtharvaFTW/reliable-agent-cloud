"""Shared by the tests that need Postgres. Every test gets its own database."""

import os
import subprocess
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from threading import Barrier
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.errors import IntegrityError

APP = os.environ["DATABASE_URL"]
ADMIN = os.environ["ADMIN_DATABASE_URL"]


@contextmanager
def new_database(copy_of: str = "template1") -> Generator[str]:  # template1 is an empty database
    name = f"test_{uuid4().hex}"
    new, original = sql.Identifier(name), sql.Identifier(copy_of)
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL("create database {} template {}").format(new, original))
        try:
            yield name
        finally:
            admin.execute(sql.SQL("drop database {} with (force)").format(new))


def run_dbmate(command: str, database: str) -> None:
    subprocess.run(  # noqa: S603 - the command is our own fixed text
        ["docker", "compose", "run", "--rm", "dbmate", command],  # noqa: S607
        env=os.environ | {"MIGRATE_DB": database},
        check=True,
    )


@pytest.fixture
def dbmate() -> Callable[[str, str], None]:
    return run_dbmate


@pytest.fixture
def empty_database() -> Iterator[str]:
    with new_database() as name:
        yield name


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    """Runs the migrations one time. The tests get copies, because a copy is much faster."""
    with new_database() as name:
        run_dbmate("migrate", name)
        yield name


@pytest.fixture
def database(migrated_database: str) -> Iterator[str]:
    """A database with all our tables, for one test."""
    with new_database(copy_of=migrated_database) as name:
        yield name


@pytest.fixture
def admin(database: str) -> Iterator[Connection]:
    with psycopg.connect(make_conninfo(ADMIN, dbname=database), autocommit=True) as connection:
        yield connection


@pytest.fixture
def connect_app(database: str, maya: UUID) -> Callable[..., Connection]:
    """Opens a connection with the app's own login. Each worker needs one.

    It works for Maya, if a test does not say otherwise.
    """

    def connect(tenant_id: UUID | None = maya) -> Connection:
        # Set for the whole connection: each test has its own. Real code sets it per transaction.
        tenant = f"-c app.tenant_id={tenant_id}" if tenant_id else ""
        address = make_conninfo(APP, dbname=database, options=tenant)
        return psycopg.connect(address, autocommit=True)

    return connect


@pytest.fixture
def app(connect_app: Callable[[], Connection]) -> Iterator[Connection]:
    with connect_app() as connection:
        yield connection


@pytest.fixture
def race(connect_app: Callable[[], Connection]) -> Callable[..., list[str]]:
    """Each worker saves at the same moment. Says "saved", or the name of the rule that refused."""

    def run(*saves: Callable[..., None]) -> list[str]:
        start = Barrier(len(saves), timeout=10)

        def work(save: Callable[..., None]) -> str:
            with connect_app() as worker:
                start.wait()
                try:
                    save(worker=worker)
                except IntegrityError as refusal:
                    return str(refusal.diag.constraint_name)
                return "saved"

        with ThreadPoolExecutor(len(saves)) as pool:
            return sorted(pool.map(work, saves))

    return run


@pytest.fixture
def set_clock(admin: Connection) -> Callable[[datetime], None]:
    """Moves the clock of this test's database. Production never has a fake time."""

    def set_to(moment: datetime) -> None:
        fake = (
            "create or replace function app_now() returns timestamptz language sql stable return {}"
        )
        admin.execute(sql.SQL(fake).format(moment))

    return set_to


def add_tenant(admin: Connection, name: str) -> UUID:
    tenant_id = uuid4()
    admin.execute("insert into tenants (id, name) values (%s, %s)", [tenant_id, name])
    return tenant_id


def add_run(admin: Connection, tenant_id: UUID) -> UUID:
    run_id = uuid4()
    admin.execute(
        "insert into runs (id, tenant_id, harness_version, token_limit)"
        " values (%s, %s, 'v11', 10000)",
        [run_id, tenant_id],
    )
    return run_id


@pytest.fixture
def maya(admin: Connection) -> UUID:
    return add_tenant(admin, "maya")


@pytest.fixture
def omar(admin: Connection) -> UUID:
    return add_tenant(admin, "omar")


@pytest.fixture
def mayas_run(admin: Connection, maya: UUID) -> UUID:
    return add_run(admin, maya)


@pytest.fixture
def omars_run(admin: Connection, omar: UUID) -> UUID:
    return add_run(admin, omar)
