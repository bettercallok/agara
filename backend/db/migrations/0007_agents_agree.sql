-- The two agents look again when none of the times suit, so a request can take several rounds.

alter table moments
  add column round integer not null default 1 check (round >= 1),
  -- Every time that was offered and turned down, so that none of them comes back.
  add column refused timestamptz[] not null default '{}';

-- Whose requests a person's own agent may agree to without asking them first.
create table agent_allowed (
  owner_id uuid not null references auth.users (id) on delete cascade,
  other_id uuid not null references auth.users (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (owner_id, other_id)
);

-- Only the server writes, so nobody can allow themselves into someone else's day.
alter table agent_allowed enable row level security;
revoke all on agent_allowed from anon, authenticated;
grant select on agent_allowed to authenticated;
create policy "only the owner" on agent_allowed for select to authenticated
  using (owner_id = (select auth.uid()));
