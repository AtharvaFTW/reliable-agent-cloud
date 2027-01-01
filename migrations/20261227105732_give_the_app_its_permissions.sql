-- migrate:up
set local lock_timeout = '5s';

grant select on tenants to agentcloud_app;
grant select, insert on runs to agentcloud_app;
grant update (status, next_seq, lease_epoch) on runs to agentcloud_app;

-- migrate:down
set local lock_timeout = '5s';

revoke all on runs, tenants from agentcloud_app;
