"""A run cannot use more tokens than its limit, also when ten calls start at the same moment."""

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.errors import (
    CheckViolation,
    InsufficientPrivilege,
    NotNullViolation,
    UniqueViolation,
)


def hold_4000(worker: Connection) -> None:
    worker.execute("update runs set tokens_taken = tokens_taken + 4000")


def tokens_taken(app: Connection) -> int:
    row = app.execute("select tokens_taken from runs").fetchone()
    assert row
    return row[0]


@pytest.mark.usefixtures("mayas_run")
def test_i6_parallel_calls_cannot_overspend(
    app: Connection, race: Callable[..., list[str]]
) -> None:
    ten_calls = [hold_4000] * 10  # the run may use 10,000 tokens
    assert race(*ten_calls) == ["saved"] * 2 + ["within_the_budget"] * 8
    assert tokens_taken(app) == 8000


@pytest.fixture
def end_call(app: Connection, maya: UUID, mayas_run: UUID) -> Callable[[str, int], None]:
    """Ends attempt 1 of step 1 and gives tokens back. Both are saved, or neither is."""

    def end(event_type: str, give_back: int) -> None:
        with app.transaction():
            number = app.execute(
                "update runs set tokens_taken = tokens_taken - %s, next_seq = next_seq + 1"
                " returning next_seq - 1",
                [give_back],
            ).fetchone()
            assert number
            app.execute(
                "insert into events (tenant_id, run_id, seq, type, step, attempt, data)"
                " values (%s, %s, %s, %s, 1, 1, '{}')",
                [maya, mayas_run, number[0], event_type],
            )

    return end


def test_i6_correction_happens_once(app: Connection, end_call: Callable[[str, int], None]) -> None:
    hold_4000(app)
    hold_4000(app)  # a second call still runs, so giving back twice stays above zero

    end_call("step_result", 2500)  # the first call used 1,500 tokens
    with pytest.raises(UniqueViolation, match="one_result_per_step"):
        end_call("step_result", 2500)  # the first reply got lost, so the worker saves again
    assert tokens_taken(app) == 5500


@pytest.mark.parametrize("second_save", ["attempt_failed", "step_result"])
def test_i6_failed_attempt_gives_back_once(
    app: Connection, end_call: Callable[[str, int], None], second_save: str
) -> None:
    hold_4000(app)
    hold_4000(app)

    end_call("attempt_failed", 4000)
    with pytest.raises(UniqueViolation, match="one_end_per_attempt"):
        end_call(second_save, 4000)
    assert tokens_taken(app) == 4000


@pytest.mark.usefixtures("mayas_run")
def test_i6_app_cannot_raise_the_limit(app: Connection) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("update runs set token_limit = 1000000")


def test_i6_run_without_a_limit_is_refused(app: Connection, maya: UUID) -> None:
    with pytest.raises(NotNullViolation, match="token_limit"):
        app.execute(
            "insert into runs (id, tenant_id, harness_version) values (%s, %s, 'v11')",
            [uuid4(), maya],
        )


@pytest.mark.usefixtures("mayas_run")
def test_i6_total_cannot_go_below_zero(app: Connection) -> None:
    with pytest.raises(CheckViolation, match="within_the_budget"):
        app.execute("update runs set tokens_taken = tokens_taken - 1")
