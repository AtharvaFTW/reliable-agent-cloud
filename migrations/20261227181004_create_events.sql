-- migrate:up
set local lock_timeout = '5s';

-- The log of every run. The app can add events and read them, and nothing else.
create table events (
    tenant_id uuid not null,
    run_id uuid not null,
    seq bigint not null, -- 1, 2, 3 and so on, for each run
    type text not null,
    step int,
    attempt int,
    data jsonb not null,
    primary key (run_id, seq),
    foreign key (tenant_id, run_id) references runs (tenant_id, id), -- no cascade: it deletes events
    constraint known_event check (
        (type in ('run_created', 'run_ended')
            and step is null and attempt is null)
        or
        (type in ('attempt_started', 'attempt_failed', 'step_result')
            and step is not null and attempt is not null)
    ),
    -- Nobody can erase an event, so it takes only short codes, hashes and numbers. Text goes to blobs.
    constraint only_codes_in_data check (
        length(data::text) <= 1000000
        and data::text ~ '^([^"]|"[A-Za-z0-9._:/-]{1,100}")*$'
    )
);

create unique index one_start_per_attempt on events (run_id, step, attempt) where type = 'attempt_started';
create unique index one_result_per_step on events (run_id, step) where type = 'step_result';
create unique index one_end_per_run on events (run_id) where type = 'run_ended';
create unique index one_end_per_attempt on events (run_id, step, attempt)
    where type in ('attempt_failed', 'step_result');

grant select, insert on events to agentcloud_app;

-- migrate:down
set local lock_timeout = '5s';

drop table events;
