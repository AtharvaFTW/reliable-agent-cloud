-- migrate:up
set local lock_timeout = '5s';

-- All our SQL gets the time from this function, so that a test can swap it and move the clock.
create function app_now() returns timestamptz
    language sql stable
    return statement_timestamp(); -- now() stands still for a whole transaction

alter table runs add column created_at timestamptz not null default app_now();
alter table events add column created_at timestamptz not null default app_now();

-- The app cannot fill in created_at. Postgres does it.
revoke insert on runs, events from agentcloud_app;
grant insert (id, tenant_id, harness_version) on runs to agentcloud_app;
grant insert (tenant_id, run_id, seq, type, step, attempt, data) on events to agentcloud_app;

-- migrate:down
set local lock_timeout = '5s';

revoke insert (id, tenant_id, harness_version) on runs from agentcloud_app;
revoke insert (tenant_id, run_id, seq, type, step, attempt, data) on events from agentcloud_app;
grant insert on runs, events to agentcloud_app;

alter table events drop column created_at;
alter table runs drop column created_at;
drop function app_now();
