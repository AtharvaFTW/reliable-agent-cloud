"""The database owns the time. A test can move the clock, and the app cannot."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import LiteralString
from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.errors import InsufficientPrivilege

JANUARY_1 = datetime(2026, 1, 1, 12, tzinfo=UTC)
JANUARY_4 = datetime(2026, 1, 4, 12, tzinfo=UTC)


def time_in(database: Connection) -> datetime:
    row = database.execute("select app_now()").fetchone()
    assert row
    return row[0]


def test_clock_jumps_three_days(app: Connection, set_clock: Callable[[datetime], None]) -> None:
    assert time_in(app) > JANUARY_4  # the real time, before a test touches the clock

    set_clock(JANUARY_1)
    run_falls_asleep = time_in(app)
    set_clock(JANUARY_4)
    assert time_in(app) - run_falls_asleep == timedelta(days=3)


def test_clock_moves_during_a_transaction(app: Connection) -> None:
    with app.transaction():
        before = time_in(app)
        app.execute("select pg_sleep(0.01)")
        assert time_in(app) > before


def test_new_rows_get_their_time_from_the_clock(
    app: Connection, set_clock: Callable[[datetime], None], maya: UUID
) -> None:
    set_clock(JANUARY_4)
    run_id = uuid4()
    app.execute(
        "insert into runs (id, tenant_id, harness_version, token_limit)"
        " values (%s, %s, 'v11', 10000)",
        [run_id, maya],
    )
    app.execute(
        "insert into events (tenant_id, run_id, seq, type, data)"
        " values (%s, %s, 1, 'run_created', '{}')",
        [maya, run_id],
    )
    times = app.execute("select created_at from runs union all select created_at from events")
    assert times.fetchall() == [(JANUARY_4,), (JANUARY_4,)]


def test_i1_app_cannot_choose_the_time_of_an_event(
    app: Connection, maya: UUID, mayas_run: UUID
) -> None:
    with pytest.raises(InsufficientPrivilege, match="permission denied"):
        app.execute(
            "insert into events (tenant_id, run_id, seq, type, data, created_at)"
            " values (%s, %s, 1, 'run_created', '{}', %s)",
            [maya, mayas_run, JANUARY_1],
        )


@pytest.mark.parametrize(
    "change",
    [
        "create or replace function app_now() returns timestamptz"
        " language sql stable return '2030-01-01'::timestamptz",
        "drop function app_now()",
    ],
    ids=["replace", "drop"],
)
def test_i2_app_cannot_change_the_clock(app: Connection, change: LiteralString) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute(change)
