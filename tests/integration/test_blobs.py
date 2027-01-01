"""All text lives in blobs. An admin can erase it there, and the event log stays the same."""

from collections.abc import Callable
from typing import LiteralString
from uuid import UUID

import pytest
from psycopg import Connection
from psycopg.errors import CheckViolation, InsufficientPrivilege, NotNullViolation

from agentcloud.core.text_hash import text_hash

GOAL = "Book a hotel. My password is sunflower42"
ANSWER = "I logged in with sunflower42 and booked it."


@pytest.fixture
def save(app: Connection, maya: UUID) -> Callable[[str], str]:
    """Saves a text the way a worker does, and returns its hash."""

    def save_text(text: str) -> str:
        fingerprint = text_hash(b"k" * 32, maya, text)
        app.execute(
            "insert into blobs (tenant_id, hash, content) values (%s, %s, %s)"
            " on conflict do nothing",
            [maya, fingerprint, text],
        )
        return fingerprint

    return save_text


def erase(admin: Connection, secret: str) -> None:
    """Searches all texts, because the model may have repeated the secret."""
    admin.execute(
        "update blobs set content = null, erased_at = now() where content like %s", [f"%{secret}%"]
    )


def test_same_text_is_stored_once(app: Connection, save: Callable[[str], str]) -> None:
    assert save("yes") == save("yes")
    assert app.execute("select content from blobs").fetchall() == [("yes",)]


def test_empty_text_needs_an_erase(app: Connection, maya: UUID) -> None:
    with pytest.raises(CheckViolation, match="empty_only_if_erased"):
        app.execute("insert into blobs (tenant_id, hash) values (%s, 'a91f')", [maya])


def test_biggest_text_is_10_mb(save: Callable[[str], str]) -> None:
    save("x" * 10_000_000)
    with pytest.raises(CheckViolation, match="blobs_content_check"):
        save("é" * 5_000_001)  # this letter needs two bytes


@pytest.mark.parametrize(
    "change",
    [
        "update blobs set content = 'Book a flight.'",
        "delete from blobs",
        "truncate blobs",
        "insert into blobs (tenant_id, hash, erased_at) values (gen_random_uuid(), 'a91f', now())",
    ],
    ids=["change", "delete", "truncate", "fake_an_erase"],
)
def test_i1_app_cannot_change_a_text(app: Connection, change: LiteralString) -> None:
    with pytest.raises(InsufficientPrivilege, match="permission denied"):
        app.execute(change)


def test_i10_leaked_text_can_be_erased(
    app: Connection, admin: Connection, save: Callable[[str], str], maya: UUID, mayas_run: UUID
) -> None:
    app.execute(
        "insert into events (tenant_id, run_id, seq, type, data)"
        " values (%s, %s, 1, 'run_created', jsonb_build_object('goal', %s::text))",
        [maya, mayas_run, save(GOAL)],
    )
    save(ANSWER)
    log = app.execute("select * from events").fetchall()

    erase(admin, "sunflower42")

    assert app.execute("select content from blobs").fetchall() == [(None,), (None,)]
    assert app.execute("select * from events").fetchall() == log
    erased_goal = app.execute(
        "select erased_at is not null from events join blobs on hash = data->>'goal'"
    ).fetchall()
    assert erased_goal == [(True,)]  # the event still finds its row


def test_i10_retry_does_not_bring_back_an_erased_text(
    app: Connection, admin: Connection, save: Callable[[str], str]
) -> None:
    save(GOAL)
    erase(admin, "sunflower42")
    save(GOAL)  # the reply to the first save got lost, so the worker saves again
    assert app.execute("select content from blobs").fetchall() == [(None,)]


def test_i10_database_error_hides_the_text(app: Connection, maya: UUID) -> None:
    # The tenant filter also hides the row in errors. Without it, Postgres prints the text.
    with pytest.raises(NotNullViolation) as refusal:
        app.execute("insert into blobs (tenant_id, content) values (%s, %s)", [maya, GOAL])
    assert "sunflower42" not in str(refusal.value)
