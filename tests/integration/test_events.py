"""The event log only grows. Postgres refuses everything that would break it."""

from collections.abc import Callable, Mapping
from functools import partial
from uuid import UUID

import pytest
from psycopg import Connection
from psycopg.errors import (
    CheckViolation,
    ForeignKeyViolation,
    GeneratedAlways,
    InsufficientPrivilege,
    UniqueViolation,
)
from psycopg.types.json import Jsonb

type Save = Callable[..., None]

# Number, type, step, attempt. The first attempt failed, and the second one worked.
STORY = [
    (1, "run_created", None, None),
    (2, "attempt_started", 1, 1),
    (3, "attempt_failed", 1, 1),
    (4, "attempt_started", 1, 2),
    (5, "step_result", 1, 2),
]


@pytest.fixture
def save(app: Connection, maya: UUID, mayas_run: UUID) -> Save:
    """Saves one event. It goes to Maya's run, if a test does not say otherwise."""

    def save_event(
        seq: int,
        event_type: str,
        step: int | None = None,
        attempt: int | None = None,
        *,
        data: Mapping[str, object] | None = None,
        tenant_id: UUID = maya,
        run_id: UUID = mayas_run,
        worker: Connection = app,
    ) -> None:
        worker.execute(
            "insert into events (tenant_id, run_id, seq, type, step, attempt, data)"
            " values (%s, %s, %s, %s, %s, %s, %s)",
            [tenant_id, run_id, seq, event_type, step, attempt, Jsonb(data or {})],
        )

    return save_event


@pytest.fixture(autouse=True)
def mayas_run_has_five_events(save: Save) -> None:
    for event in STORY:
        save(*event)


def test_each_run_has_its_own_numbers(
    save: Save, connect_app: Callable[[UUID], Connection], omar: UUID, omars_run: UUID
) -> None:
    with connect_app(omar) as omars_worker:
        for event in STORY:
            save(*event, tenant_id=omar, run_id=omars_run, worker=omars_worker)


def test_i1_app_cannot_update_an_event(app: Connection) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("update events set data = '{}'")


def test_i1_app_cannot_delete_an_event(app: Connection) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("delete from events")


def test_i1_app_cannot_truncate_events(app: Connection) -> None:
    with pytest.raises(InsufficientPrivilege):
        app.execute("truncate events")


def test_i1_two_writers_cannot_share_a_number(save: Save, race: Callable[..., list[str]]) -> None:
    worker_starts_step_2 = partial(save, 6, "attempt_started", step=2, attempt=1)
    api_ends_the_run = partial(save, 6, "run_ended")
    assert race(worker_starts_step_2, api_ends_the_run) == ["events_pkey", "saved"]


def test_i1_deleting_a_run_cannot_remove_its_events(admin: Connection) -> None:
    # As admin, because the app cannot delete a run at all. Here the foreign key must refuse.
    with pytest.raises(ForeignKeyViolation):
        admin.execute("delete from runs")


def test_i4_key_ignores_the_model_text(app: Connection, maya: UUID, mayas_run: UUID) -> None:
    # The worker dies before it saves. The next worker asks the model again, and gets other words.
    keys: list[str] = []
    for hash_of_the_words in ["a91f", "77c0"]:
        with app.transaction(force_rollback=True):
            intent = app.execute(
                "insert into events (tenant_id, run_id, seq, type, step, data)"
                " values (%s, %s, 6, 'intent_recorded', 2, %s) returning idempotency_key",
                [maya, mayas_run, Jsonb({"input": hash_of_the_words})],
            ).fetchone()
            assert intent
            keys.append(intent[0])
    assert keys == [f"{mayas_run}/2", f"{mayas_run}/2"]


def test_i4_app_cannot_choose_the_key(app: Connection, maya: UUID, mayas_run: UUID) -> None:
    with pytest.raises(GeneratedAlways):
        app.execute(
            "insert into events (tenant_id, run_id, seq, type, step, data, idempotency_key)"
            " values (%s, %s, 6, 'intent_recorded', 2, '{}', 'my-key')",
            [maya, mayas_run],
        )


def test_i4_step_has_one_intent(save: Save) -> None:
    save(6, "intent_recorded", step=2)
    with pytest.raises(UniqueViolation, match="one_intent_per_step"):
        save(7, "intent_recorded", step=2)


def test_i4_intent_without_a_step_is_refused(save: Save) -> None:
    with pytest.raises(CheckViolation, match="known_event"):
        save(6, "intent_recorded", step=None)


@pytest.mark.parametrize("attempt", [2, 3], ids=["same_attempt", "new_attempt"])
def test_i5_lost_save_reply_keeps_one_result(save: Save, attempt: int) -> None:
    with pytest.raises(UniqueViolation, match="one_result_per_step"):
        save(6, "step_result", step=1, attempt=attempt)


def test_i5_misspelled_result_is_refused(save: Save) -> None:
    with pytest.raises(CheckViolation, match="known_event"):
        save(6, "step_resullt", step=1, attempt=2)


def test_i5_result_without_a_step_is_refused(save: Save) -> None:
    with pytest.raises(CheckViolation, match="known_event"):
        save(6, "step_result", step=None, attempt=2)


def test_i8_cannot_link_to_another_tenants_run(
    save: Save, connect_app: Callable[[UUID], Connection], omar: UUID
) -> None:
    with connect_app(omar) as omars_worker, pytest.raises(ForeignKeyViolation):
        save(6, "run_ended", tenant_id=omar, worker=omars_worker)


def test_i9_start_without_an_attempt_is_refused(save: Save) -> None:
    with pytest.raises(CheckViolation, match="known_event"):
        save(6, "attempt_started", step=2, attempt=None)


def test_i9_lost_save_reply_keeps_one_started_record(save: Save) -> None:
    with pytest.raises(UniqueViolation, match="one_start_per_attempt"):
        save(6, "attempt_started", step=1, attempt=2)


@pytest.mark.parametrize(
    "data",
    [
        {"goal": "Book a hotel"},
        {"url": "https://api.hotels.example/book?key=sk-live-1234"},
        {"guest": "maya@example.com"},
        {"input": {"rooms": [{"note": "with a view"}]}},
        {"tool": "<script>alert(1)</script>"},
        {"tool": "\x1b[2Jbook_hotel"},
    ],
    ids=["sentence", "url_with_a_key", "email", "deep_inside", "html", "terminal_command"],
)
def test_i10_event_refuses_plain_text(save: Save, data: Mapping[str, object]) -> None:
    with pytest.raises(CheckViolation, match="only_codes_in_data"):
        save(6, "attempt_started", step=2, attempt=1, data=data)


def test_event_takes_codes_hashes_and_numbers(save: Save) -> None:
    long_conversation = ["77c0" * 16] * 1000
    data = {"model": "qwen3.5:4b", "messages": long_conversation, "tokens": 4000, "retry": False}
    save(6, "attempt_started", step=2, attempt=1, data=data)


def test_huge_event_is_refused(save: Save) -> None:
    with pytest.raises(CheckViolation, match="only_codes_in_data"):
        save(6, "attempt_started", step=2, attempt=1, data={"numbers": [1] * 400_000})


def test_i12_run_has_one_final_state(save: Save, race: Callable[..., list[str]]) -> None:
    worker_completes_it = partial(save, 6, "run_ended")
    api_cancels_it = partial(save, 7, "run_ended")
    assert race(worker_completes_it, api_cancels_it) == ["one_end_per_run", "saved"]
