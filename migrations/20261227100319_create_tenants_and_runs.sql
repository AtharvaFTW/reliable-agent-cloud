-- migrate:up
set local lock_timeout = '5s';

create table tenants (
    id uuid primary key,
    name text not null
);

create table runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    status text not null default 'queued' check (status in (
        'queued', 'running', 'waiting', 'completed', 'failed', 'cancelled', 'dead_letter'
    )),
    harness_version text not null,
    next_seq bigint not null default 1, -- the number of the next event
    lease_epoch bigint not null default 0, -- goes up each time a worker claims the run
    unique (tenant_id, id) -- so other tables can point to a run and its tenant together
);

-- migrate:down
set local lock_timeout = '5s';

drop table runs;
drop table tenants;
