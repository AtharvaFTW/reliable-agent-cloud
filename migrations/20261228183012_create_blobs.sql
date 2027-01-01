-- migrate:up
set local lock_timeout = '5s';

-- All text from people, models and tools. An event holds only the hash, because it can never change.
-- To erase a text, an admin empties the row. The row stays, so a retry cannot save the text again.
create table blobs (
    tenant_id uuid not null references tenants (id),
    hash text not null, -- made in Python, with a secret key
    content text check (octet_length(content) <= 10000000), -- empty after an erase
    erased_at timestamptz, -- only an admin can set it
    primary key (tenant_id, hash),
    constraint empty_only_if_erased check ((content is null) = (erased_at is not null))
);

grant select, insert (tenant_id, hash, content) on blobs to agentcloud_app;

alter table blobs enable row level security;
create policy own_rows_only on blobs using (tenant_id = current_setting('app.tenant_id')::uuid);

-- migrate:down
set local lock_timeout = '5s';

drop table blobs;
