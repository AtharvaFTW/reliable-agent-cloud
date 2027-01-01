-- migrate:up
set local lock_timeout = '5s';

-- An intent says "I am about to do this", for example book a hotel. It comes before the call.
-- Postgres makes the key itself, so each retry of a step sends the same key.
alter table events
    add column idempotency_key text generated always as (
        case when type = 'intent_recorded' then run_id::text || '/' || step::text end
    ) stored,
    drop constraint known_event,
    add constraint known_event check (
        (type in ('run_created', 'run_ended')
            and step is null and attempt is null)
        or
        (type = 'intent_recorded'
            and step is not null and attempt is null)
        or
        (type in ('attempt_started', 'attempt_failed', 'step_result')
            and step is not null and attempt is not null)
    );

create unique index one_intent_per_step on events (run_id, step) where type = 'intent_recorded';

-- migrate:down
set local lock_timeout = '5s';

drop index one_intent_per_step;

alter table events
    drop column idempotency_key,
    drop constraint known_event,
    add constraint known_event check (
        (type in ('run_created', 'run_ended')
            and step is null and attempt is null)
        or
        (type in ('attempt_started', 'attempt_failed', 'step_result')
            and step is not null and attempt is not null)
    );
