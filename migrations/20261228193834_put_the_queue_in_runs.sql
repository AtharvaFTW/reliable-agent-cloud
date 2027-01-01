-- migrate:up
set local lock_timeout = '5s';

-- The queue is a part of runs, so a run can never exist outside it.
alter table runs
    -- From this time on, any worker may take the run. A claim and a heartbeat move it forward.
    add column ready_at timestamptz default app_now() check (ready_at < 'infinity'),
    add column worker text, -- who has the run now
    add constraint known_state check (
        (status in ('queued', 'waiting') and worker is null and ready_at is not null)
        or (status = 'running' and worker is not null and ready_at is not null)
        or (status in ('completed', 'failed', 'cancelled', 'dead_letter')
            and worker is null and ready_at is null)
    );

create index next_run on runs (ready_at) where ready_at is not null;

grant update (ready_at, worker) on runs to agentcloud_app;

-- Restrictive: a row must pass this policy and own_rows_only.
create policy finished_runs_stay_finished on runs as restrictive
    for update using (ready_at is not null) with check (true);

-- migrate:down
set local lock_timeout = '5s';

drop policy finished_runs_stay_finished on runs;
alter table runs drop constraint known_state, drop column ready_at, drop column worker;
