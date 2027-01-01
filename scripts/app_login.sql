-- Makes the login that our app uses. `make up` runs this every time, so it must be safe to repeat.
\getenv password APP_DB_PASSWORD

do $$ begin
    create role agentcloud_app login;
exception when duplicate_object then null; -- the login already exists
end $$;

alter role agentcloud_app password :'password'; -- betterleaks:allow (a variable, not a password)

-- A worker that freezes in the middle of a transaction would lock its run forever.
alter role agentcloud_app set transaction_timeout = '10s';
