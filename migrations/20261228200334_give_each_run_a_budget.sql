-- migrate:up
set local lock_timeout = '5s';

-- A call holds its tokens before it starts. After the call, the true number replaces them.
alter table runs
    add column token_limit bigint not null,
    add column tokens_taken bigint not null default 0, -- used, or held by a call that still runs
    add constraint within_the_budget check (tokens_taken between 0 and token_limit);

grant insert (token_limit) on runs to agentcloud_app;
grant update (tokens_taken) on runs to agentcloud_app;

-- migrate:down
set local lock_timeout = '5s';

alter table runs drop constraint within_the_budget, drop column tokens_taken, drop column token_limit;
