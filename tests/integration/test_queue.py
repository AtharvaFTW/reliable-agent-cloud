"""The queue is a part of runs. An unfinished run always has a time when it comes back."""

from collections.abc import Callable
from typing import LiteralString
from uuid import UUID, uuid4

import pytest
from psycopg import Connection
from psycopg.errors import CheckViolation, TransactionTimeout


def test_i12_accepted_run_is_in_the_queue(app: Connection, maya: UUID) -> None:
    run_id = uuid4()
    app.execute(
        "insert into runs (id, tenant_id, harness_version, token_limit)"
        " values (%s, %s, 'v11', 10000)",
        [run_id, maya],
    )
    free_runs = app.execute("select id from runs where ready_at <= app_now()").fetchall()
    assert free_runs == [(run_id,)]


@pytest.mark.usefixtures("mayas_run")
@pytest.mark.parametrize(
    "change",
    [
        "update runs set status = 'waiting', ready_at = null",
        "update runs set status = 'waiting', ready_at = 'infinity'",
        "update runs set status = 'running', worker = 'worker-a', ready_at = null",
    ],
    ids=["no_time", "infinity", "running_with_no_time"],
)
def test_i12_waiting_run_always_comes_back(app: Connection, change: LiteralString) -> None:
    with pytest.raises(CheckViolation):
        app.execute(change)


@pytest.mark.usefixtures("mayas_run")
def test_i12_finished_run_leaves_the_queue(app: Connection) -> None:
    with pytest.raises(CheckViolation, match="known_state"):
        app.execute("update runs set status = 'completed'")


@pytest.mark.usefixtures("mayas_run")
def test_i12_finished_run_stays_finished(app: Connection) -> None:
    app.execute("update runs set status = 'completed', ready_at = null")
    app.execute("update runs set status = 'queued', ready_at = app_now()")
    assert app.execute("select status from runs").fetchall() == [("completed",)]


@pytest.mark.usefixtures("mayas_run")
def test_i12_frozen_worker_cannot_block_its_run(
    app: Connection, connect_app: Callable[[], Connection]
) -> None:
    assert app.execute("show transaction_timeout").fetchone() == ("10s",)

    with connect_app() as frozen_worker:
        frozen_worker.execute("set transaction_timeout = '500ms'")  # so the test is quick
        frozen_worker.execute("begin")
        frozen_worker.execute("update runs set next_seq = 100")  # now it holds the lock, and stops

        app.execute("set lock_timeout = '5s'")
        app.execute("update runs set next_seq = next_seq + 1")  # waits until the lock is gone

        with pytest.raises(TransactionTimeout):
            frozen_worker.execute("commit")
    assert app.execute("select next_seq from runs").fetchone() == (2,)


@pytest.mark.usefixtures("mayas_run")
@pytest.mark.parametrize(
    "change",
    [
        "update runs set status = 'running'",
        "update runs set status = 'waiting', worker = 'worker-a'",
        "update runs set status = 'completed', worker = 'worker-a', ready_at = null",
    ],
    ids=["running_without_a_worker", "waiting_with_a_worker", "finished_with_a_worker"],
)
def test_only_a_running_run_has_a_worker(app: Connection, change: LiteralString) -> None:
    with pytest.raises(CheckViolation, match="known_state"):
        app.execute(change)
