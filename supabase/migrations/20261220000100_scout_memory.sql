-- Add only Scout's shared event log. Run once in the intended Supabase project.
-- Do not replace or reuse any pre-existing table with this name.
begin;

create table public.scout_events (
    id uuid not null,
    workspace text not null check (length(btrim(workspace)) between 1 and 128),
    node text not null check (length(btrim(node)) between 1 and 128),
    ts double precision not null check (ts > 0 and ts < 'Infinity'::float8),
    kind text not null check (length(btrim(kind)) between 1 and 128),
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    primary key (workspace, id)
);

alter table public.scout_events enable row level security;
revoke all on public.scout_events from public, anon, authenticated, service_role;
grant select, insert on public.scout_events to service_role;

-- No client policies. Only trusted server processes need this table.
notify pgrst, 'reload schema';
commit;
