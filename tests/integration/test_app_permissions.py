"""What the app's own login may do. Postgres refuses everything else."""

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from psycopg import Connection, sql
from psycopg.errors import ForeignKeyViolation, InsufficientPrivilege


def test_app_can_add_a_run_and_change_its_status(app: Connection, maya: UUID) -> None:
    run_id = uuid4()
    app.execute(
        "insert into runs (id, tenant_id, harness_version, token_limit)"
        " values (%s, %s, 'v11', 10000)",
        [run_id, maya],
    )
    app.execute("update runs set status = 'running', worker = 'worker-a' where id = %s", [run_id])

    row = app.execute("select status from runs where id = %s", [run_id]).fetchone()
    assert row == ("running",)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("status", "completed"),
        ("next_seq", 50),
        ("lease_epoch", 5),
        ("created_at", "2001-01-01"),
        ("ready_at", "2001-01-01"),
        ("worker", "worker-a"),
        ("tokens_taken", 5),
    ],
)
def test_app_cannot_choose_how_a_run_starts(
    app: Connection, maya: UUID, column: str, value: object
) -> None:
    insert = sql.SQL(
        "insert into runs (id, tenant_id, harness_version, token_limit, {})"
        " values (%s, %s, 'v11', 10000, %s)"
    ).format(sql.Identifier(column))
    with pytest.raises(InsufficientPrivilege, match="permission denied"):
        app.execute(insert, [uuid4(), maya, value])


def test_run_needs_a_tenant_that_exists(connect_app: Callable[[UUID], Connection]) -> None:
    nobody = uuid4()
    with connect_app(nobody) as worker, pytest.raises(ForeignKeyViolation):
        worker.execute(
            "insert into runs (id, tenant_id, harness_version, token_limit)"
            " values (%s, %s, 'v11', 10000)",
            [uuid4(), nobody],
        )


def test_app_cannot_delete_a_run(app: Connection, mayas_run: UUID) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("delete from runs where id = %s", [mayas_run])


def test_i8_app_cannot_give_a_run_to_another_tenant(
    app: Connection, mayas_run: UUID, omar: UUID
) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("update runs set tenant_id = %s where id = %s", [omar, mayas_run])


def test_i13_app_cannot_change_the_version_of_a_run(app: Connection, mayas_run: UUID) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("update runs set harness_version = 'v12' where id = %s", [mayas_run])
