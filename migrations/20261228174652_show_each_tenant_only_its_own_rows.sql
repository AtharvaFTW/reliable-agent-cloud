-- migrate:up
set local lock_timeout = '5s';

-- Postgres adds these rules to every query of the app, also when the query forgets its WHERE.
-- A query without a tenant fails on purpose. An empty answer would hide our mistake.
alter table tenants enable row level security;
alter table runs enable row level security;
alter table events enable row level security;

create policy own_rows_only on tenants using (id = current_setting('app.tenant_id')::uuid);
create policy own_rows_only on runs using (tenant_id = current_setting('app.tenant_id')::uuid);
create policy own_rows_only on events using (tenant_id = current_setting('app.tenant_id')::uuid);

-- migrate:down
set local lock_timeout = '5s';

drop policy own_rows_only on events;
drop policy own_rows_only on runs;
drop policy own_rows_only on tenants;

alter table events disable row level security;
alter table runs disable row level security;
alter table tenants disable row level security;
